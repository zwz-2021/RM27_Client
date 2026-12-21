#include "protocol/BasicCodec.h"

#include <QTextStream>
#include <cstdint>
#include <optional>
#include <stdexcept>
#include <type_traits>
#include <variant>

namespace {
namespace protocol = rm27::protocol;
using Command = rm27::domain::DartCommand;
using Status = rm27::domain::DartSelectTargetStatusSync;
using UInt = std::optional<std::uint32_t>;
using Flag = std::optional<bool>;
const auto commandTopic = QStringLiteral("DartCommand");
const auto statusTopic = QStringLiteral("DartSelectTargetStatusSync");

static_assert(std::is_same_v<decltype(Command::target_id), UInt> && std::is_same_v<decltype(Status::target_id), UInt>);
static_assert(std::is_same_v<decltype(Command::open), Flag> && std::is_same_v<decltype(Status::open), UInt>);
static_assert(std::is_same_v<decltype(Command::launch_confirm), Flag>);

void check(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

std::optional<Command> command(const QByteArray &bytes)
{
    const auto result = protocol::decodeDartCommand(bytes);
    check(result.command.has_value() == result.error.isEmpty(), "partial request or missing error");
    return result.command;
}

std::optional<Status> status(const QByteArray &bytes)
{
    const auto result = protocol::decode(statusTopic, bytes);
    check(result.message.has_value() == result.error.isEmpty(), "partial status or missing error");
    if (!result.message) return std::nullopt;
    const auto *value = std::get_if<Status>(&*result.message);
    check(value != nullptr, "wrong downlink type");
    return *value;
}

QByteArray encode(const Command &value)
{
    const auto result = protocol::encodeDartCommand(value);
    check(result.topic == commandTopic && result.error.isEmpty(), "request encoding or topic");
    return result.payload;
}

QByteArray encode(const Status &value)
{
    const auto result = protocol::encode(value);
    check(result.topic == statusTopic && result.error.isEmpty(), "status encoding or topic");
    return result.payload;
}

void verifyCommand(const QByteArray &bytes, const Command &expected, const char *hex)
{
    const auto got = command(bytes);
    check(got && got->target_id == expected.target_id && got->open == expected.open
          && got->launch_confirm == expected.launch_confirm, "wrong request fields or presence");
    check(encode(*got).toHex() == hex, "wrong canonical request");
}

void verifyStatus(const QByteArray &bytes, const Status &expected, const char *hex)
{
    const auto got = status(bytes);
    check(got && got->target_id == expected.target_id && got->open == expected.open, "wrong status or presence");
    check(encode(*got).toHex() == hex, "wrong canonical status");
}

void rejectBoth(const QByteArray &bytes, const char *reason)
{
    check(!command(bytes) && !status(bytes), reason);
}

void selfTest()
{
    // Table 2-1 and P-009. Only the 1 Hz status is a downlink.
    const auto &request = protocol::dartCommandContract;
    const auto *report = protocol::contractFor(statusTopic);
    check(commandTopic == QLatin1String(request.name) && request.frequencyHz == 10 && request.maximumQos == 1,
          "triggered request ceiling");
    check(report && statusTopic == QLatin1String(report->name) && report->frequencyHz == 1 && report->maximumQos == 1,
          "periodic status contract");
    for (const auto &topic : {commandTopic, statusTopic.toLower(), statusTopic + QStringLiteral("/6")}) {
        const auto decoded = protocol::decode(topic, QByteArray::fromHex("0801"));
        check(!protocol::contractFor(topic) && !decoded.message && !decoded.error.isEmpty(), "unexpected downlink");
    }

    // §§2.2.29–30. Literal bytes cover each presence mask, all five targets and the three gate states.
    struct Request { const char *hex; Command fields; };
    const Request requests[] = {
        {"", {}}, {"0801", {1, {}, {}}}, {"1000", {{}, false, {}}}, {"1001", {{}, true, {}}},
        {"1800", {{}, {}, false}}, {"1801", {{}, {}, true}}, {"08021001", {2, true, {}}},
        {"08031800", {3, {}, false}}, {"10011801", {{}, true, true}}, {"080410011800", {4, true, false}},
        {"080510001801", {5, false, true}}, {"080010001800", {0, false, false}},
        {"0806", {6, {}, {}}}, {"08ffffffff0f", {4294967295u, {}, {}}},
    };
    for (const auto &sample : requests)
        verifyCommand(QByteArray::fromHex(sample.hex), sample.fields, sample.hex);
    struct Report { const char *hex; Status fields; };
    const Report reports[] = {
        {"", {}}, {"0801", {1, {}}}, {"1000", {{}, 0}}, {"1001", {{}, 1}}, {"1002", {{}, 2}},
        {"08021000", {2, 0}}, {"08031001", {3, 1}}, {"08041002", {4, 2}}, {"08051002", {5, 2}},
        {"08001000", {0, 0}}, {"08061003", {6, 3}}, {"08ffffffff0f10ffffffff0f", {4294967295u, 4294967295u}},
    };
    for (const auto &sample : reports)
        verifyStatus(QByteArray::fromHex(sample.hex), sample.fields, sample.hex);

    // Field 2 is boolean only in requests. Field 3 is an unknown extension in a status.
    for (const auto *hex : {"1002", "1003", "10ffffffff0f", "1802", "18ffffffff0f", "1a00", "1b1c"})
        check(!command(QByteArray::fromHex(hex)) && status(QByteArray::fromHex(hex)), hex);
    verifyStatus(QByteArray::fromHex("1801080510021a021000"), {5, 2}, "08051002");
    verifyCommand(QByteArray::fromHex("180108051000188000108100088200"), {2, true, false}, "080210011800");
    verifyStatus(QByteArray::fromHex("100208051080000800"), {0, 0}, "08001000");
    const auto extensions = QByteArray::fromHex("0801 220410021801 2310022b18022c24 20ffffffffffffffffff01");
    verifyCommand(extensions, {1, {}, {}}, "0801");
    verifyStatus(extensions, {1, {}}, "0801");

    // Even an invalid occurrence followed by a good one must reject the whole frame.
    for (const auto *hex : {"10021001", "18021800", "1880808080101801", "1a001800", "1d000000001801"})
        check(!command(QByteArray::fromHex(hex)), hex);
    for (const auto *hex : {
             "00", "08", "08011080", "080118", "888080801000", "0a000801", "12001000", "15010203041001",
             "0880808080100801", "1080808080101001", "1001108080808010", "08012080808080808080808002",
             "10002202ff", "1000230801", "1000232c", "1000232b242c", "100024", "1000210000", "10002d00",
             "100026", "100027"}) {
        rejectBoth(QByteArray::fromHex(hex), hex);
    }

    const auto grouped = [](int depth) {
        return QByteArray(depth, '\x23') + QByteArray::fromHex("1002") + QByteArray(depth, '\x24');
    };
    verifyCommand(grouped(100), {}, "");
    verifyStatus(grouped(100), {}, "");
    rejectBoth(grouped(101), "101 nested groups");
    // Both frames have a complete field 4. Only the second exceeds the local byte limit.
    const QByteArray padding(1024 * 1024 - 6, '\0');
    const auto limit = QByteArray::fromHex("100022faff3f") + padding;
    verifyCommand(limit, {{}, false, {}}, "1000");
    verifyStatus(limit, {{}, 0}, "1000");
    rejectBoth(QByteArray::fromHex("100022fbff3f") + padding + '\0', "1 MiB plus one");
    verifyCommand(QByteArray::fromHex("1801"), {{}, {}, true}, "1801");
    verifyStatus(QByteArray::fromHex("1002"), {{}, 2}, "1002");
}

template<class T>
QByteArray field(std::optional<T> value)
{
    return value ? QByteArray::number(static_cast<std::uint32_t>(*value)) : QByteArray("-");
}

QByteArray convert(const QByteArray &hex, bool uplink, bool roundtrip)
{
    const auto bytes = QByteArray::fromHex(hex);
    check(hex == "-" || bytes.toHex() == hex.toLower(), "expected hexadecimal byte pairs or -");
    QByteArray encoded;
    if (uplink) {
        const auto value = command(bytes);
        if (!value) return "invalid";
        if (!roundtrip) return field(value->target_id) + ',' + field(value->open) + ',' + field(value->launch_confirm);
        encoded = encode(*value);
    } else {
        const auto value = status(bytes);
        if (!value) return "invalid";
        if (!roundtrip) return field(value->target_id) + ',' + field(value->open);
        encoded = encode(*value);
    }
    return encoded.isEmpty() ? QByteArray("-") : encoded.toHex();
}
} // namespace

int main(int argc, char **argv)
{
    try {
        QTextStream out(stdout);
        const QByteArray mode = argc > 1 ? argv[1] : "";
        if (argc == 1) selfTest();
        else if (mode == "--emit" && argc == 2) {
            out << encode(Command{5, false, true}).toHex() << '\n' << encode(Status{5, 2}).toHex() << '\n';
        } else if (argc >= 3 && (mode == "--decode-command" || mode == "--decode-status"
                                || mode == "--roundtrip-command" || mode == "--roundtrip-status")) {
            for (int i = 2; i < argc; ++i)
                out << convert(argv[i], mode.endsWith("-command"), mode.startsWith("--roundtrip")) << '\n';
        } else {
            throw std::runtime_error("expected --emit or --decode/--roundtrip with -command/-status and HEX...");
        }
        return 0;
    } catch (const std::exception &error) {
        QTextStream(stderr) << error.what() << '\n';
        return 1;
    }
}
