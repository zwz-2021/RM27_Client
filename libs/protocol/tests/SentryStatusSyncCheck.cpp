#include "protocol/BasicCodec.h"

#include <QCoreApplication>
#include <QStringList>
#include <QTextStream>
#include <cstdint>
#include <optional>
#include <stdexcept>
#include <variant>

namespace {
namespace protocol = rm27::protocol;
using Sync = rm27::domain::SentryStatusSync;
using Posture = rm27::domain::SentryPosture;
const auto topic = QStringLiteral("SentryStatusSync");

void check(bool condition, const char *description)
{
    if (!condition) throw std::runtime_error(description);
}

QByteArray encodeSync(const Sync &value)
{
    const auto result = protocol::encode(value);
    check(result.error.isEmpty() && result.topic == topic, "wrong sentry status topic or encode failure");
    return result.payload;
}

std::optional<Sync> decodeSync(const QByteArray &payload)
{
    const auto result = protocol::decode(topic, payload);
    check(result.message.has_value() == result.error.isEmpty(), "inconsistent decode result");
    if (!result.message) return std::nullopt;
    const auto *value = std::get_if<Sync>(&*result.message);
    check(value != nullptr, "wrong sentry status type");
    return *value;
}

void selfTest()
{
    // RM27 Table 2-1 and §2.2.28. Each field is independently optional.
    const auto *contract = protocol::contractFor(topic);
    check(contract && topic == QLatin1String(contract->name)
              && contract->frequencyHz == 1 && contract->maximumQos == 1, "1 Hz downlink, maximum QoS 1");
    const auto wrongTopic = QStringLiteral("sentrystatussync");
    const auto wrong = protocol::decode(wrongTopic, QByteArray::fromHex("0801"));
    check(!protocol::contractFor(wrongTopic) && !wrong.message && !wrong.error.isEmpty(), "topic case");

    const auto verify = [](const char *hex, const Sync &expected, std::optional<Posture> posture = {},
                           const char *canonical = nullptr) {
        const auto value = decodeSync(QByteArray::fromHex(hex));
        check(value && value->posture_id == expected.posture_id && value->posture() == posture
                  && value->is_weakened == expected.is_weakened && value->is_powered == expected.is_powered,
              *hex ? hex : "empty sentry status");
        check(encodeSync(*value) == QByteArray::fromHex(canonical ? canonical : hex), "sentry status bytes");
    };
    verify("", {});
    verify("0800", {0, {}, {}});
    verify("1000", {{}, false, {}});
    verify("1800", {{}, {}, false});
    verify("1001", {{}, true, {}});
    verify("1801", {{}, {}, true});
    verify("10011801", {{}, true, true});
    verify("080010001800", {0, false, false});
    verify("080110011800", {1, true, false}, Posture::Attack);
    verify("080210001801", {2, false, true}, Posture::Defense);
    verify("08031801", {3, {}, true}, Posture::Movement);
    verify("08041000", {4, false, {}});
    verify("088102", {257, {}, {}});
    verify("08ffffffff0f10011801", {4294967295u, true, true});
    // Skip nested tags inside unknown bytes and groups. Only the last top-level value wins.
    verify("2206080110021802 2308031002180224", {}, {}, "");
    verify("080110011800 2001 180110000803", {3, false, true}, Posture::Movement, "080310001801");
    verify("188000108100880000", {0, true, false}, {}, "080010011800");

    // These field 4 extensions are both well framed. Only the second exceeds the local cap.
    constexpr int limit = 1024 * 1024;
    const auto atLimit = QByteArray::fromHex("22fcff3f") + QByteArray(limit - 4, '\0');
    const auto overLimit = QByteArray::fromHex("22fdff3f") + QByteArray(limit - 3, '\0');
    const auto empty = decodeSync(atLimit);
    check(empty && !empty->posture_id && !empty->is_weakened && !empty->is_powered, "1 MiB unknown field");
    check(!decodeSync(overLimit), "complete packet over 1 MiB");

    // Malformed earlier occurrences must not be hidden by a later valid value.
    for (const auto *hex : {
             "08", "080110", "080210011880", "080018000880",
             "0a000801", "12001001", "1a001800", "0d010000000801", "15000000001000",
             "1900000000000000001801", "0b0c0801", "13141000", "1b1c1800",
             "1002", "1802", "10021000", "18021801", "10011002", "18001802",
             "0880808080100801", "0801088080808010", "1081808080101001", "1880808080101800",
             "0881808080808080808002", "1081808080808080808002", "1881808080808080808002",
             "080100", "10012080", "18002202ff", "0801232c", "100024", "1800230801",
             "08012d000000", "10012100000000", "18002081808080808080808002"}) {
        check(!decodeSync(QByteArray::fromHex(hex)), hex);
    }
}

template<class T>
QString field(std::optional<T> value)
{
    return value ? QString::number(static_cast<std::uint32_t>(*value)) : QStringLiteral("-");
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
        const bool decode = args[1] == QStringLiteral("--decode");
        check(args.size() >= 3 && (decode || args[1] == QStringLiteral("--roundtrip")),
              "expected --decode or --roundtrip HEX... (use - for empty)");
        for (qsizetype i = 2; i < args.size(); ++i) {
            const auto hex = args[i] == QStringLiteral("-") ? QByteArray{} : args[i].toLatin1();
            const auto bytes = QByteArray::fromHex(hex);
            check(bytes.toHex() == hex.toLower(), "expected complete hexadecimal byte pairs");
            const auto value = decodeSync(bytes);
            if (!value) {
                out << "invalid\n";
            } else if (decode) {
                out << field(value->posture_id) << ',' << field(value->is_weakened) << ','
                    << field(value->is_powered) << '\n';
            } else {
                const auto encoded = encodeSync(*value).toHex();
                out << (encoded.isEmpty() ? QByteArray("-") : encoded) << '\n';
            }
        }
        return 0;
    } catch (const std::exception &error) {
        QTextStream(stderr) << error.what() << '\n';
        return 1;
    }
}
