#include "protocol/BasicCodec.h"

#include <QTextStream>
#include <cstdint>
#include <optional>
#include <stdexcept>

namespace {
namespace protocol = rm27::protocol;
using Command = rm27::domain::RobotPerformanceSelectionCommand;
const auto topic = QStringLiteral("RobotPerformanceSelectionCommand");

void check(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

QByteArray encode(const Command &command)
{
    const auto result = protocol::encodePerformanceCommand(command);
    check(result.topic == topic && result.error.isEmpty(), "wrong request topic or encoding failure");
    return result.payload;
}

std::optional<Command> decode(const QByteArray &bytes)
{
    const auto result = protocol::decodePerformanceCommand(bytes);
    check(result.command.has_value() == result.error.isEmpty(), "partial command or missing error");
    return result.command;
}

void verify(const QByteArray &bytes, const Command &expected, const char *canonical)
{
    const auto actual = decode(bytes);
    check(actual && actual->shooter == expected.shooter && actual->chassis == expected.chassis
          && actual->sentry_control == expected.sentry_control, "wrong selection or field presence");
    check(encode(*actual).toHex() == canonical, "wrong canonical request");
}

void selfTest()
{
    // Table 2-1 and P-009. The same bytes are legal on the sync topic, but this is an uplink.
    const auto &contract = protocol::performanceCommandContract;
    check(topic == QLatin1String(contract.name) && contract.frequencyHz == 10 && contract.maximumQos == 1,
          "expected a triggered request capped at 10 Hz and QoS 1");
    const auto automatic = QByteArray::fromHex("1800");
    const auto downlink = protocol::decode(topic, automatic);
    check(!protocol::contractFor(topic) && !downlink.message && !downlink.error.isEmpty(),
          "performance request accepted as a downlink");

    // §2.2.23. Exercise each presence mask, including an explicit zero for every field.
    struct Sample { const char *hex; Command value; };
    const Sample samples[] = {
        {"", {}}, {"1800", {{}, {}, 0}}, {"1801", {{}, {}, 1}},
        {"0800", {0, {}, {}}}, {"1000", {{}, 0, {}}}, {"08011002", {1, 2, {}}},
        {"08021800", {2, {}, 0}}, {"10011801", {{}, 1, 1}}, {"080110021800", {1, 2, 0}},
        {"080010001800", {0, 0, 0}}, {"08800110031802", {128, 3, 2}},
        {"08ffffffff0f10ffffffff0f18ffffffff0f", {4294967295u, 4294967295u, 4294967295u}},
    };
    for (const auto &sample : samples)
        verify(QByteArray::fromHex(sample.hex), sample.value, sample.hex);

    // Last occurrence wins. Tags inside unknown groups or opaque bytes are not selections.
    verify(QByteArray::fromHex("180108021001 1880001082000800"), {0, 2, 0}, "080010021800");
    verify(QByteArray::fromHex("1800 22020801 2310022b18012c24 2001"), {{}, {}, 0}, "1800");
    verify(QByteArray::fromHex("21ffffffffffffffff 2d01020304"), {}, "");

    // A later valid selection must not hide an invalid occurrence.
    for (const auto *hex : {
             "00", "08", "08011080", "100218", "18001880", "988080801000",
             "0a000801", "15010203041002", "1901020304050607081800", "1b1c1801",
             "0880808080100801", "1080808080101002", "1880808080101800", "1801188080808010",
             "1880808080808080808002", "18002080808080808080808002",
             "18002202ff", "1800230801", "1800232c", "1800232b242c", "180024",
             "18002100000000", "18002d000000", "180026", "180027"}) {
        check(!decode(QByteArray::fromHex(hex)), hex);
    }

    // The length of field 4 is adjusted so both frames are structurally complete.
    const QByteArray padding(1024 * 1024 - 6, '\0');
    verify(automatic + QByteArray::fromHex("22faff3f") + padding, {{}, {}, 0}, "1800");
    check(!decode(automatic + QByteArray::fromHex("22fbff3f") + padding + '\0'), "1 MiB plus one");
    const auto grouped = [&](int depth) {
        return QByteArray(depth, '\x23') + automatic + QByteArray(depth, '\x24');
    };
    verify(grouped(100), {}, "");
    check(!decode(grouped(101)), "101 nested groups");
    verify(QByteArray::fromHex("1801"), {{}, {}, 1}, "1801");
}

QByteArray field(std::optional<std::uint32_t> value)
{
    return value ? QByteArray::number(*value) : QByteArray("-");
}

QByteArray convert(const QByteArray &hex, bool roundtrip)
{
    const auto bytes = QByteArray::fromHex(hex);
    check(hex == "-" || bytes.toHex() == hex.toLower(), "expected hexadecimal byte pairs or -");
    const auto value = decode(bytes);
    if (!value) return "invalid";
    if (!roundtrip)
        return field(value->shooter) + ',' + field(value->chassis) + ',' + field(value->sentry_control);
    const auto encoded = encode(*value);
    return encoded.isEmpty() ? QByteArray("-") : encoded.toHex();
}
} // namespace

int main(int argc, char **argv)
{
    try {
        QTextStream out(stdout);
        const QByteArray mode = argc > 1 ? argv[1] : "";
        if (argc == 1) selfTest();
        else if (mode == "--emit" && argc == 2) out << encode({{}, {}, 0}).toHex() << '\n';
        else if ((mode == "--decode" || mode == "--roundtrip") && argc >= 3) {
            for (int i = 2; i < argc; ++i)
                out << convert(argv[i], mode == "--roundtrip") << '\n';
        } else {
            throw std::runtime_error("expected --emit or --decode/--roundtrip HEX...");
        }
        return 0;
    } catch (const std::exception &error) {
        QTextStream(stderr) << error.what() << '\n';
        return 1;
    }
}
