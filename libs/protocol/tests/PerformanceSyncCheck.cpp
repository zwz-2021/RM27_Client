#include "protocol/BasicCodec.h"

#include <QCoreApplication>
#include <QStringList>
#include <QTextStream>
#include <cstdint>
#include <optional>
#include <stdexcept>
#include <variant>

namespace {
using Sync = rm27::domain::RobotPerformanceSelectionSync;
namespace protocol = rm27::protocol;
const auto topic = QStringLiteral("RobotPerformanceSelectionSync");

void check(bool condition, const char *description)
{
    if (!condition) throw std::runtime_error(description);
}

QByteArray encodeSync(const Sync &value)
{
    const auto result = protocol::encode(value);
    check(result.error.isEmpty() && result.topic == topic, "expected the performance sync downlink");
    return result.payload;
}

std::optional<Sync> decodeSync(const QByteArray &bytes)
{
    const auto result = protocol::decode(topic, bytes);
    check(result.message.has_value() == result.error.isEmpty(), "inconsistent decode result");
    if (!result.message) return std::nullopt;
    const auto *value = std::get_if<Sync>(&*result.message);
    check(value != nullptr, "wrong message type");
    return *value;
}

void selfTest()
{
    // RM27 Table 2-1 and §2.2.24. The command has the same field layout but a different direction.
    const auto *contract = protocol::contractFor(topic);
    check(contract && contract->frequencyHz == 1 && contract->maximumQos == 1, "1 Hz, maximum QoS 1");
    const auto command = QStringLiteral("RobotPerformanceSelectionCommand");
    const auto uplink = protocol::decode(command, QByteArray::fromHex("080110021800"));
    check(!protocol::contractFor(command) && !uplink.message && !uplink.error.isEmpty(), "uplink as downlink");

    const auto verify = [](const char *hex, const Sync &expected, const char *canonical = nullptr) {
        const auto value = decodeSync(QByteArray::fromHex(hex));
        check(value && value->shooter == expected.shooter && value->chassis == expected.chassis
              && value->sentry_control == expected.sentry_control, *hex ? hex : "all fields missing");
        check(encodeSync(*value) == QByteArray::fromHex(canonical ? canonical : hex), "canonical sync bytes");
    };
    verify("", {});
    verify("0800", {0, {}, {}});
    verify("1000", {{}, 0, {}});
    verify("1800", {{}, {}, 0});
    verify("08001000", {0, 0, {}});
    verify("08001800", {0, {}, 0});
    verify("10001800", {{}, 0, 0});
    verify("080010001800", {0, 0, 0});
    verify("080110021800", {1, 2, 0});
    verify("080210011801", {2, 1, 1});
    verify("08031080011802", {3, 128, 2});
    verify("08ffffffff0f10ffffffff0f18ffffffff0f", {4294967295u, 4294967295u, 4294967295u});
    // Nested tags in extensions cannot supply or replace a top-level field.
    verify("2202080123100224", {}, "");
    verify("180110000802 2001 22021800 23080124 100108001802", {0, 1, 2}, "080010011802");
    verify("188000108200880001", {1, 2, 0}, "080110021800");

    // Check every occurrence. A valid repeat must not mask a malformed earlier one.
    for (const auto *hex : {
             "08", "080110", "080110021880", "080018000880", "18011080",
             "0a01010801", "12001002", "1a001800", "0d010000000801", "15000000001002",
             "1900000000000000001801", "0b0c0801", "13141001", "1b1c1801",
             "0880808080100801", "1081808080101002", "1881808080101800",
             "0801088080808010", "1002108080808010", "1800188080808010",
             "0881808080808080808002", "1081808080808080808002", "1881808080808080808002",
             "080100", "10022080", "18002202ff", "0801232c", "100224", "1800230801",
             "08012d000000", "10022100000000", "18002081808080808080808002"}) {
        check(!decodeSync(QByteArray::fromHex(hex)), hex);
    }
}

QString field(std::optional<std::uint32_t> value)
{
    return value ? QString::number(*value) : QStringLiteral("-");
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
            out << encodeSync({1, 2, 0}).toHex() << '\n';
        } else if (args.size() >= 3 && (args[1] == QStringLiteral("--decode")
                                        || args[1] == QStringLiteral("--roundtrip"))) {
            for (qsizetype i = 2; i < args.size(); ++i) {
                const auto hex = args[i] == QStringLiteral("-") ? QByteArray{} : args[i].toLatin1();
                const auto bytes = QByteArray::fromHex(hex);
                check(bytes.toHex() == hex.toLower(), "expected complete hexadecimal byte pairs");
                const auto value = decodeSync(bytes);
                if (!value) {
                    out << "invalid\n";
                } else if (args[1] == QStringLiteral("--decode")) {
                    out << field(value->shooter) << ',' << field(value->chassis) << ','
                        << field(value->sentry_control) << '\n';
                } else {
                    const auto encoded = encodeSync(*value).toHex();
                    out << (encoded.isEmpty() ? QByteArray("-") : encoded) << '\n';
                }
            }
        } else {
            throw std::runtime_error("expected --emit, --decode or --roundtrip HEX... (use - for empty)");
        }
        return 0;
    } catch (const std::exception &error) {
        QTextStream(stderr) << error.what() << '\n';
        return 1;
    }
}
