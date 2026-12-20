#include "protocol/BasicCodec.h"

#include <QCoreApplication>
#include <QStringList>
#include <QTextStream>
#include <optional>
#include <stdexcept>

using namespace rm27::protocol;

namespace {
void check(bool condition, const char *description)
{
    if (!condition) throw std::runtime_error(description);
}

void expectData(const QByteArray &wire, const std::optional<QByteArray> &expected)
{
    const auto result = decodeCustomControl(wire);
    check(result.error.isEmpty() && result.data == expected, "unexpected CustomControl data or presence");
}

void expectInvalid(const QByteArray &wire)
{
    const auto result = decodeCustomControl(wire);
    check(!result.error.isEmpty() && !result.data, "bad CustomControl accepted or partially decoded");
}

void selfTest()
{
    // RM27 table 2-1 and §2.2.2. The desktop sends the Protobuf body, without a robot-side 0x0311 header.
    const auto topic = QStringLiteral("CustomControl");
    const auto &contract = customControlContract;
    check(QString::fromLatin1(contract.name) == topic && contract.frequencyHz == 75 && contract.maximumQos == 1,
          "uplink topic or limits");
    const auto downlink = decode(topic, QByteArray::fromHex("0a0100"));
    check(!contractFor(topic) && !downlink.message && !downlink.error.isEmpty(), "uplink in receive path");

    // Hand-written tag 1, wire type 2. The 60-byte limit applies to data alone.
    const auto empty = QByteArray::fromHex("0a00");
    const auto binary = QByteArray::fromHex("00ff800a00");
    const auto full = binary.repeated(12);
    const auto limit = QByteArray::fromHex("0a3c") + full;
    const auto over = QByteArray::fromHex("0a3d") + full + '\0';
    struct Sample { std::optional<QByteArray> data; QByteArray wire; };
    const Sample samples[] = {
        {std::nullopt, {}}, {QByteArray{}, empty},
        {QByteArray(1, '\0'), QByteArray::fromHex("0a0100")},
        {binary, QByteArray::fromHex("0a0500ff800a00")},
        {full.left(59), QByteArray::fromHex("0a3b") + full.left(59)},
        {full, limit},
    };
    for (const auto &sample : samples) {
        const auto encoded = encodeCustomControl(sample.data);
        check(encoded.error.isEmpty() && encoded.topic == topic && encoded.payload == sample.wire,
              "unexpected CustomControl encoding");
        expectData(sample.wire, sample.data);
    }
    const auto rejected = encodeCustomControl(full + '\0');
    check(!rejected.error.isEmpty() && rejected.payload.isEmpty(), "61 bytes encoded or truncated");

    // Embedded tags in unknown bytes or groups do not describe top-level data.
    expectData(QByteArray::fromHex("12020a00 13080114"), std::nullopt);
    expectData(QByteArray::fromHex("108001 1d00000000") + limit + QByteArray::fromHex("210000000000000000"), full);
    expectData(limit + empty, QByteArray{});
    expectData(empty + limit, full);
    expectData(limit + limit, full);
    expectData(limit + QByteArray::fromHex("1000 0a0100"), QByteArray(1, '\0'));

    // No later valid value can repair an invalid occurrence.
    for (const auto &bad : {over, QByteArray::fromHex("0800"), QByteArray::fromHex("090000000000000000"),
                            QByteArray::fromHex("0b0c"), QByteArray::fromHex("0d00000000")}) {
        expectInvalid(bad);
        expectInvalid(bad + empty);
        expectInvalid(limit + bad);
    }
    for (const auto *hex : {"00", "80", "0a", "0a80", "0a0200", "0a8080808010", "8a8080801000",
                            "0c", "0e", "0f", "1080", "1202ff", "130a00", "131c", "14", "1d000000"}) {
        expectInvalid(empty + QByteArray::fromHex(hex));
    }

    // A large unknown extension exercises the independent local memory guard.
    const QByteArray padding(1024 * 1024 - 6, '\0');
    expectData(QByteArray::fromHex("0a0012faff3f") + padding, QByteArray{});
    expectInvalid(QByteArray::fromHex("0a0012fbff3f") + padding + '\0');
    expectData(limit, full);
}

QByteArray parseHex(const QString &text)
{
    const auto hex = text.toLatin1();
    const auto bytes = QByteArray::fromHex(hex);
    check(!hex.isEmpty() && bytes.toHex() == hex.toLower(), "expected complete hexadecimal byte pairs");
    return bytes;
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    const auto args = app.arguments();
    QTextStream out(stdout);
    try {
        if (args.size() == 1) {
            selfTest();
        } else if (args.size() >= 3 && args[1] == QStringLiteral("--decode")) {
            for (qsizetype i = 2; i < args.size(); ++i) {
                const auto wire = args[i] == QStringLiteral("-") ? QByteArray{} : parseHex(args[i]);
                const auto value = decodeCustomControl(wire);
                if (!value.error.isEmpty()) out << "invalid\n";
                else if (!value.data) out << "missing\n";
                else if (value.data->isEmpty()) out << "empty\n";
                else out << value.data->toHex() << '\n';
            }
        } else if (args.size() >= 3 && args[1] == QStringLiteral("--encode")) {
            for (qsizetype i = 2; i < args.size(); ++i) {
                std::optional<QByteArray> data;
                if (args[i] == QStringLiteral("empty")) data = QByteArray{};
                else if (args[i] != QStringLiteral("missing")) data = parseHex(args[i]);
                const auto encoded = encodeCustomControl(data);
                if (!encoded.error.isEmpty()) out << "invalid\n";
                else if (encoded.payload.isEmpty()) out << "-\n";
                else out << encoded.payload.toHex() << '\n';
            }
        } else {
            throw std::runtime_error("expected --decode HEX... (- for no bytes) or --encode ITEM... (missing, empty, hex)");
        }
        return 0;
    } catch (const std::exception &error) {
        QTextStream(stderr) << error.what() << '\n';
        return 1;
    }
}
