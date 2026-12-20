#include "protocol/BasicCodec.h"

#include <QCoreApplication>
#include <QStringList>
#include <QTextStream>
#include <cstdint>
#include <optional>
#include <stdexcept>

using namespace rm27::protocol;

namespace {
void check(bool condition, const char *description)
{
    if (!condition) throw std::runtime_error(description);
}

void selfTest()
{
    // RM27 Table 2-1 and §2.2.26. The 10 Hz ceiling applies to triggered uplinks.
    const auto topic = QStringLiteral("RuneActivateCommand");
    const auto &contract = runeActivateCommandContract;
    check(QString::fromLatin1(contract.name) == topic && contract.frequencyHz == 10 && contract.maximumQos == 1,
          "uplink topic and limits");
    const auto request = encodeRuneActivateCommand();
    check(request.error.isEmpty() && request.topic == topic && request.payload == QByteArray::fromHex("0801"),
          "field 1, varint 1, no envelope");
    const auto received = decode(topic, request.payload);
    check(!contractFor(topic) && !received.message && !received.error.isEmpty(), "uplink in receive path");

    // Raw values are independent of permission, activation and its outcome.
    struct Sample { const char *hex; std::optional<std::uint32_t> expected; };
    const Sample valid[] = {
        {"", std::nullopt}, {"0800", 0}, {"0801", 1}, {"0802", 2},
        {"088001", 128}, {"08ffffffff0f", 4294967295u},
        {"08010800", 0}, {"08000801", 1}, {"080110000802", 2},
        {"12020801 13080114", std::nullopt}, // Opaque bytes and an unknown group.
        {"10ffffffffffffffffff01 0801 1d00000000 210000000000000000", 1},
    };
    for (const auto &sample : valid) {
        const auto result = decodeRuneActivateCommand(QByteArray::fromHex(sample.hex));
        check(result.error.isEmpty() && result.activate == sample.expected,
              *sample.hex ? sample.hex : "missing activate");
    }

    for (const auto *hex : {
             "00", "80", "08", "0880", "08010880", "080100",
             "090000000000000000", "0a0101", "0b0c", "0d01000000", "0e", "0f",
             "088080808010", "088180808010", "0881808080808080808002", // 2^32, 2^32+1, 2^64+1.
             "888080801001", "0a000801", "0881808080100801", "0801088180808010",
             "08011080", "08011202ff", "0801128080808010", "0801130801", "0801131c", "080114",
             "08011080808080808080808002", "08011d000000", "08011100000000"}) {
        const auto bad = decodeRuneActivateCommand(QByteArray::fromHex(hex));
        check(!bad.error.isEmpty() && !bad.activate, hex);
    }

    // Both messages are well-formed. Only the second exceeds the local memory guard.
    const QByteArray padding(1024 * 1024 - 6, '\0');
    const auto limit = decodeRuneActivateCommand(QByteArray::fromHex("080112faff3f") + padding);
    check(limit.error.isEmpty() && limit.activate == 1, "1 MiB inclusive");
    const auto over = decodeRuneActivateCommand(QByteArray::fromHex("080112fbff3f") + padding + '\0');
    check(!over.error.isEmpty() && !over.activate, "1 MiB plus one must fail without a partial value");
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
        } else if (args.size() == 2 && args[1] == QStringLiteral("--emit")) {
            const auto request = encodeRuneActivateCommand();
            check(request.error.isEmpty(), "failed to encode RuneActivateCommand");
            out << request.payload.toHex() << '\n';
        } else if (args.size() >= 3 && args[1] == QStringLiteral("--decode")) {
            for (qsizetype i = 2; i < args.size(); ++i) {
                const auto hex = args[i] == QStringLiteral("-") ? QByteArray{} : args[i].toLatin1();
                const auto bytes = QByteArray::fromHex(hex);
                check(bytes.toHex() == hex.toLower(), "expected complete hexadecimal byte pairs");
                const auto value = decodeRuneActivateCommand(bytes);
                if (!value.error.isEmpty()) out << "invalid\n";
                else if (!value.activate) out << "missing\n";
                else out << *value.activate << '\n';
            }
        } else {
            throw std::runtime_error("expected --emit or --decode HEX... (use - for empty)");
        }
        return 0;
    } catch (const std::exception &error) {
        QTextStream(stderr) << error.what() << '\n';
        return 1;
    }
}
