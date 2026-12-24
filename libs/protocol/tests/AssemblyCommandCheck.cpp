#include "protocol/BasicCodec.h"

#include <QTextStream>
#include <cstdint>
#include <optional>
#include <stdexcept>
#include <type_traits>

namespace {
namespace protocol = rm27::protocol;
using Command = rm27::domain::AssemblyCommand;
using UInt = std::optional<std::uint32_t>;
static_assert(std::is_same_v<decltype(Command::operation), UInt>);
static_assert(std::is_same_v<decltype(Command::difficulty), UInt>);
const auto topic = QStringLiteral("AssemblyCommand");
constexpr Command sample{0, 4};

void check(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

QByteArray encode(const Command &value)
{
    const auto result = protocol::encodeAssemblyCommand(value);
    check(result.topic == topic && result.error.isEmpty(), "wrong request topic or encoding failure");
    return result.payload;
}

std::optional<Command> decode(const QByteArray &bytes, const QString &name = topic)
{
    const auto result = protocol::decodeAssemblyCommand(name, bytes);
    check(result.command.has_value() == result.error.isEmpty(), "partial command or missing error");
    return result.command;
}

void verify(const QByteArray &bytes, const Command &expected, const char *canonical)
{
    const auto actual = decode(bytes);
    check(actual && actual->operation == expected.operation && actual->difficulty == expected.difficulty,
          "wrong operation, difficulty or field presence");
    check(encode(*actual).toHex() == canonical, "wrong canonical request");
}

void selfTest()
{
    // Table 2-1, PDF p. 50. Other topics can have an identical pair of varints.
    const auto &contract = protocol::assemblyCommandContract;
    check(topic == QLatin1String(contract.name) && contract.frequencyHz == 10 && contract.maximumQos == 1,
          "expected a triggered uplink capped at 10 Hz and QoS 1");
    const auto known = QByteArray::fromHex("08001004");
    const auto downlink = protocol::decode(topic, known);
    check(!protocol::contractFor(topic) && !downlink.message && !downlink.error.isEmpty(),
          "assembly request accepted as a downlink");
    for (const auto &wrong : {QString{}, topic.toLower(), topic + QStringLiteral("/1"), topic + QChar(u'\0'),
                              QStringLiteral("TechCoreMotionStateSync"), QStringLiteral("CommonCommand")}) {
        check(!decode(known, wrong) && !decode({}, wrong), "accepted the wrong topic");
    }

    // §2.2.21, PDF p. 69. Check raw numbers only, including explicit zero and all absence masks.
    struct Sample { const char *hex; Command value; };
    const Sample samples[] = {
        {"", {}}, {"0800", {0, {}}}, {"1000", {{}, 0}}, {"08001000", {0, 0}},
        {"08001004", sample}, {"08011001", {1, 1}}, {"08021002", {2, 2}}, {"1003", {{}, 3}},
        {"08031005", {3, 5}}, {"088001108080808008", {128, 0x80000000u}},
        {"08ffffffff0f10ffffffff0f", {0xffffffffu, 0xffffffffu}},
    };
    for (const auto &entry : samples) verify(QByteArray::fromHex(entry.hex), entry.value, entry.hex);

    // Keep the last top-level occurrence of each field. Nested and opaque data cannot overwrite it.
    verify(QByteArray::fromHex("10010802 108400088000"), sample, "08001004");
    verify(QByteArray::fromHex("080110021000"), {1, 0}, "08011000");
    const auto extensions = QByteArray::fromHex("18ffffffffffffffffff01 190001020304050607 1a0408021000 "
                                               "1b080110021c 1d01020304 f8ffffff0f01");
    verify(extensions, {}, "");
    verify(known + extensions, sample, "08001004");

    // A valid occurrence must not hide a malformed one before or after it.
    for (const auto *hex : {"088080808010", "108080808010", "0880808080808080808002", "1080808080808080808002",
                            "090001020304050607", "110001020304050607", "0a00", "1200", "0b0c", "1314",
                            "0d01020304", "1501020304"}) {
        const auto bad = QByteArray::fromHex(hex);
        check(!decode(bad + known) && !decode(known + bad), hex);
    }
    for (const auto *hex : {"00", "08", "10", "0880", "1080", "888080801000", "1880", "18ffffffffffffffffff02",
                            "1900", "1a02ff", "1b0801", "1b24", "1c", "1d010203", "1e", "1f"}) {
        check(!decode(known + QByteArray::fromHex(hex)), hex);
    }

    // Local limits. Both length-delimited extensions are complete.
    const QByteArray padding(1024 * 1024 - 6, '\0');
    verify(QByteArray::fromHex("08001afaff3f") + padding, {0, {}}, "0800");
    check(!decode(QByteArray::fromHex("08001afbff3f") + padding + '\0'), "1 MiB plus one");
    const auto grouped = [&](int depth) {
        return QByteArray(depth, '\x1b') + known + QByteArray(depth, '\x1c');
    };
    verify(grouped(100), {}, "");
    check(!decode(grouped(101)), "101 nested groups");
    verify(known, sample, "08001004");
}

QByteArray field(UInt value)
{
    return value ? QByteArray::number(*value) : QByteArray("-");
}

QByteArray convert(const QByteArray &hex, bool roundtrip)
{
    const auto bytes = QByteArray::fromHex(hex);
    if (hex.isEmpty() || (hex != "-" && bytes.toHex() != hex.toLower())) return "invalid";
    const auto value = decode(bytes);
    if (!value) return "invalid";
    if (!roundtrip) return field(value->operation) + ',' + field(value->difficulty);
    const auto encoded = encode(*value);
    return encoded.isEmpty() ? QByteArray("-") : encoded.toHex();
}
} // namespace

int main(int argc, char **argv)
{
    try {
        if (argc == 1) {
            selfTest();
            return 0;
        }
        const QByteArray mode = argv[1];
        check(argc == 2 && (mode == "--emit" || mode == "--decode" || mode == "--roundtrip"),
              "expected --emit or --decode/--roundtrip with one hex sample per line (- for empty)");
        QTextStream out(stdout);
        if (mode == "--emit") {
            out << encode(sample).toHex() << '\n';
        } else {
            QTextStream in(stdin);
            QString line;
            while (in.readLineInto(&line)) out << convert(line.toLatin1(), mode == "--roundtrip") << Qt::endl;
        }
        return 0;
    } catch (const std::exception &error) {
        QTextStream(stderr) << error.what() << '\n';
        return 1;
    }
}
