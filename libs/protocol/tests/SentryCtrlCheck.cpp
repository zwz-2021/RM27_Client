#include "protocol/BasicCodec.h"

#include <QCoreApplication>
#include <QStringList>
#include <QTextStream>
#include <cstdint>
#include <limits>
#include <optional>
#include <stdexcept>
#include <type_traits>
#include <utility>
#include <variant>

namespace {
namespace protocol = rm27::protocol;
using Result = rm27::domain::SentryCtrlResult;
using Field = std::optional<std::uint32_t>;
const auto commandTopic = QStringLiteral("SentryCtrlCommand");
const auto resultTopic = QStringLiteral("SentryCtrlResult");

// Implicit conversion must not turn true or a fractional input into an operation.
template<class T, class = void>
inline constexpr bool canRequest = false;
template<class T>
inline constexpr bool canRequest<T, std::void_t<decltype(protocol::encodeSentryCtrlCommand(std::declval<T>()))>> = true;
static_assert(canRequest<std::int64_t> && canRequest<std::uint32_t>);
static_assert(!canRequest<bool> && !canRequest<float> && !canRequest<double>);

void check(bool condition, const char *description)
{
    if (!condition) throw std::runtime_error(description);
}

std::optional<Result> decodeResult(const QByteArray &payload)
{
    const auto decoded = protocol::decode(resultTopic, payload);
    check(decoded.error.isEmpty() == decoded.message.has_value(), "inconsistent result decode");
    if (!decoded.message) return std::nullopt;
    const auto *value = std::get_if<Result>(&*decoded.message);
    check(value != nullptr, "wrong result type");
    return *value;
}

QByteArray encodeResult(const Result &value)
{
    const auto encoded = protocol::encode(value);
    check(encoded.error.isEmpty() && encoded.topic == resultTopic, "wrong result topic or encoding failure");
    return encoded.payload;
}

void checkCommand(const QByteArray &bytes, Field expected)
{
    const auto command = protocol::decodeSentryCtrlCommand(bytes);
    check(command.error.isEmpty() && command.command_id == expected, "wrong command ID or presence");
}

void checkResult(const QByteArray &bytes, Field command, Field code, const char *canonical)
{
    const auto value = decodeResult(bytes);
    check(value && value->command_id == command && value->result_code == code, "wrong result fields or presence");
    check(encodeResult(*value) == QByteArray::fromHex(canonical), "result encoding");
}

void rejectBoth(const QByteArray &bytes, const char *description)
{
    const auto bad = protocol::decodeSentryCtrlCommand(bytes);
    check(!bad.error.isEmpty() && !bad.command_id && !decodeResult(bytes), description);
}

void selfTest()
{
    // RM27 Table 2-1. The command has a 10 Hz ceiling. Neither topic is periodic.
    const auto &request = protocol::sentryCtrlCommandContract;
    check(commandTopic == QLatin1String(request.name) && request.frequencyHz == 10 && request.maximumQos == 1,
          "triggered command contract");
    const auto *reply = protocol::contractFor(resultTopic);
    check(reply && resultTopic == QLatin1String(reply->name) && reply->frequencyHz == 0 && reply->maximumQos == 1,
          "triggered result contract");
    for (const auto &topic : {commandTopic, resultTopic.toLower(), resultTopic + QStringLiteral("/6")}) {
        const auto wrong = protocol::decode(topic, QByteArray::fromHex("0807"));
        check(!protocol::contractFor(topic) && !wrong.message && !wrong.error.isEmpty(), "unexpected downlink");
    }

    // §2.2.31. Only listed operations can be requested. Decoding preserves all raw IDs.
    struct Request { std::int64_t id; const char *hex; };
    const Request defined[] = {
        {1, "0801"}, {3, "0803"}, {4, "0804"}, {5, "0805"}, {6, "0806"},
        {7, "0807"}, {8, "0808"}, {9, "0809"}, {10, "080a"}, {11, "080b"}, {12, "080c"},
    };
    for (const auto &sample : defined) {
        const auto encoded = protocol::encodeSentryCtrlCommand(sample.id);
        const auto bytes = QByteArray::fromHex(sample.hex);
        check(encoded.error.isEmpty() && encoded.topic == commandTopic && encoded.payload == bytes, sample.hex);
        checkCommand(bytes, static_cast<std::uint32_t>(sample.id));
        checkResult(bytes, static_cast<std::uint32_t>(sample.id), {}, sample.hex);
    }
    const std::int64_t invalid[] = {std::numeric_limits<std::int64_t>::min(), -4294967295LL, -1, 0, 2, 13,
                                    255, 4294967295LL, 4294967297LL, std::numeric_limits<std::int64_t>::max()};
    for (auto id : invalid) {
        const auto encoded = protocol::encodeSentryCtrlCommand(id);
        check(!encoded.error.isEmpty() && encoded.topic.isEmpty() && encoded.payload.isEmpty(), "invalid request");
    }
    checkCommand({}, {});
    checkCommand(QByteArray::fromHex("0800"), 0);
    checkCommand(QByteArray::fromHex("0802"), 2);
    checkCommand(QByteArray::fromHex("080d"), 13);
    checkCommand(QByteArray::fromHex("08ffffffff0f"), 4294967295u);
    checkCommand(QByteArray::fromHex("08070800"), 0);
    checkCommand(QByteArray::fromHex("08000802"), 2);
    checkCommand(QByteArray::fromHex("1000"), {});

    // §2.2.32. An explicit zero is the success code. A missing code stays absent.
    checkResult({}, {}, {}, "");
    checkResult(QByteArray::fromHex("0800"), 0, {}, "0800");
    checkResult(QByteArray::fromHex("1000"), {}, 0, "1000");
    checkResult(QByteArray::fromHex("1001"), {}, 1, "1001");
    checkResult(QByteArray::fromHex("08001000"), 0, 0, "08001000");
    checkResult(QByteArray::fromHex("08021001"), 2, 1, "08021001");
    checkResult(QByteArray::fromHex("08071000"), 7, 0, "08071000");
    checkResult(QByteArray::fromHex("108001080c"), 12, 128, "080c108001");
    checkResult(QByteArray::fromHex("08ffffffff0f10ffffffff0f"), 4294967295u, 4294967295u, "08ffffffff0f10ffffffff0f");
    checkResult(QByteArray::fromHex("1001080c08021000"), 2, 0, "08021000");
    checkResult(QByteArray::fromHex("10800088008700"), 7, 0, "08071000");

    // Field 2 is an extension on a command, but a checked uint32 on a result.
    for (const auto *hex : {"080712020800", "080713080914", "08071500000000",
                            "0807108080808010", "080710ffffffffffffffffff01"}) {
        const auto bytes = QByteArray::fromHex(hex);
        checkCommand(bytes, 7);
        check(!decodeResult(bytes) && !decodeResult(bytes + QByteArray::fromHex("1000")), hex);
    }
    const auto extensions = QByteArray::fromHex("08011000 1a0408021003 1b080410051c 2001 08071009");
    checkCommand(extensions, 7);
    checkResult(extensions, 7, 9, "08071009");

    // Validate every occurrence, including overwritten values and malformed extensions.
    for (const auto *hex : {
             "00", "80", "08", "0880", "080710", "08071080", "080700", "888080801007",
             "098877665544332211", "0a000807", "0b0c0807", "0d010000000807", "0e", "0f",
             "088080808010", "0887808080100807", "0807088780808010", "0887808080808080808002",
             "08071080808080808080808002", "08071880", "08071a02ff", "08071a8080808010",
             "08071b0801", "08071b24", "08071c", "08071d000000", "08072100000000",
             "08071881808080808080808002"}) {
        rejectBoth(QByteArray::fromHex(hex), hex);
    }

    // Both frames have a complete field 3. Only the second exceeds the local 1 MiB cap.
    const QByteArray padding(1024 * 1024 - 8, '\0');
    const auto limit = QByteArray::fromHex("080c10001af8ff3f") + padding;
    checkCommand(limit, 12);
    checkResult(limit, 12, 0, "080c1000");
    rejectBoth(QByteArray::fromHex("080c10001af9ff3f") + padding + '\0', "1 MiB plus one");
    const auto nested = [](int depth) {
        return QByteArray(depth, '\x1b') + QByteArray::fromHex("08011000")
            + QByteArray(depth, '\x1c') + QByteArray::fromHex("08091001");
    };
    checkCommand(nested(100), 9);
    checkResult(nested(100), 9, 1, "08091001");
    rejectBoth(nested(101), "101 nested groups");
    checkCommand(QByteArray::fromHex("0803"), 3);
    checkResult(QByteArray::fromHex("08031000"), 3, 0, "08031000");
}

QString field(Field value)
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
            return 0;
        }
        const auto mode = args[1];
        check(args.size() >= 3 && (mode == QStringLiteral("--command") || mode == QStringLiteral("--encode-command")
              || mode == QStringLiteral("--result") || mode == QStringLiteral("--roundtrip-result")),
              "expected --encode-command DECIMAL... or --command/--result/--roundtrip-result HEX... (- for empty)");
        for (qsizetype i = 2; i < args.size(); ++i) {
            if (mode == QStringLiteral("--encode-command")) {
                bool ok = false;
                const auto id = args[i].toLongLong(&ok, 10);
                const auto encoded = protocol::encodeSentryCtrlCommand(id);
                out << (ok && encoded.error.isEmpty() ? encoded.payload.toHex() : QByteArray("invalid")) << '\n';
                continue;
            }
            const auto hex = args[i] == QStringLiteral("-") ? QByteArray{} : args[i].toLatin1();
            const auto bytes = QByteArray::fromHex(hex);
            if (bytes.toHex() != hex.toLower()) {
                out << "invalid\n";
            } else if (mode == QStringLiteral("--command")) {
                const auto decoded = protocol::decodeSentryCtrlCommand(bytes);
                out << (decoded.error.isEmpty() ? field(decoded.command_id) : QStringLiteral("invalid")) << '\n';
            } else if (const auto decoded = decodeResult(bytes)) {
                if (mode == QStringLiteral("--result")) {
                    out << field(decoded->command_id) << ',' << field(decoded->result_code) << '\n';
                } else {
                    const auto canonical = encodeResult(*decoded).toHex();
                    out << (canonical.isEmpty() ? QByteArray("-") : canonical) << '\n';
                }
            } else {
                out << "invalid\n";
            }
        }
        return 0;
    } catch (const std::exception &error) {
        QTextStream(stderr) << error.what() << '\n';
        return 1;
    }
}
