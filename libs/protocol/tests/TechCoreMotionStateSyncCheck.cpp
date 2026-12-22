#include "protocol/BasicCodec.h"

#include <QTextStream>
#include <array>
#include <cstdint>
#include <optional>
#include <stdexcept>
#include <variant>

namespace {
namespace protocol = rm27::protocol;
using Sync = rm27::domain::TechCoreMotionStateSync;
using UInt = std::optional<std::uint32_t>;
const auto topic = QStringLiteral("TechCoreMotionStateSync");

// RM27 §2.2.22, PDF p. 70. The member pointers also check all eight optional types.
constexpr std::array<UInt Sync::*, 8> fields{
    &Sync::maximum_difficulty_level, &Sync::basic_state, &Sync::putin_state, &Sync::move_state,
    &Sync::rotate_state, &Sync::enemy_core_status, &Sync::remain_time_all, &Sync::remain_time_step
};
constexpr Sync sample{4, 3, 1, 0, 1, 2, 60, 15};

void check(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

std::optional<Sync> decodeSync(const QByteArray &bytes)
{
    const auto result = protocol::decode(topic, bytes);
    check(result.message.has_value() == result.error.isEmpty(), "partial status or missing error");
    if (!result.message) return std::nullopt;
    const auto *value = std::get_if<Sync>(&*result.message);
    check(value != nullptr, "wrong downlink type");
    return *value;
}

QByteArray encodeSync(const Sync &value)
{
    const auto result = protocol::encode(value);
    check(result.error.isEmpty() && result.topic == topic, "wrong topic or encode failure");
    return result.payload;
}

void verify(const QByteArray &bytes, const Sync &expected, const QByteArray &canonical)
{
    const auto value = decodeSync(bytes);
    check(value.has_value(), "rejected valid tech core status");
    for (auto field : fields)
        check((*value).*field == expected.*field, "wrong field value or presence");
    check(encodeSync(*value) == canonical, "wrong canonical status bytes");
}

void selfTest()
{
    // Table 2-1, PDF p. 50. Only the exact server-to-terminal topic is valid.
    const auto *contract = protocol::contractFor(topic);
    check(contract && topic == QLatin1String(contract->name)
              && contract->frequencyHz == 1 && contract->maximumQos == 1, "1 Hz downlink, maximum QoS 1");
    for (const auto &wrong : {topic.toLower(), topic + QStringLiteral("/1"), QStringLiteral("AssemblyCommand")}) {
        const auto result = protocol::decode(wrong, QByteArray::fromHex("0804"));
        check(!protocol::contractFor(wrong) && !result.message && !result.error.isEmpty(), "unexpected downlink");
    }

    // Include the empty report, each zero individually and every combination of explicit zeros.
    constexpr std::array<const char *, 8> zeros{"0800", "1000", "1800", "2000", "2800", "3000", "3800", "4000"};
    for (unsigned mask = 0; mask < 256; ++mask) {
        Sync expected{};
        QByteArray bytes;
        for (std::size_t i = 0; i < fields.size(); ++i) {
            if (!(mask & (1u << i))) continue;
            expected.*fields[i] = 0;
            bytes += QByteArray::fromHex(zeros[i]);
        }
        verify(bytes, expected, bytes);
    }
    const auto known = QByteArray::fromHex("080410031801200028013002383c400f");
    verify(known, sample, known);
    const auto initial = QByteArray::fromHex("080110011800200028003000");
    verify(initial, {1, 1, 0, 0, 0, 0, {}, {}}, initial);
    const auto moving = QByteArray::fromHex("08031002180020012800300138004001");
    verify(moving, {3, 2, 0, 1, 0, 1, 0, 1}, moving);
    // Preserve raw codes and both seconds fields independently of any display conditions.
    const auto unknown = QByteArray::fromHex("080510041802200328043003388001408080808008");
    verify(unknown, {5, 4, 2, 3, 4, 3, 128, 0x80000000u}, unknown);
    for (std::size_t i = 0; i < fields.size(); ++i) {
        Sync expected{};
        expected.*fields[i] = 0xffffffffu;
        const auto tag = QByteArray::fromHex(zeros[i]).left(1);
        const auto maximum = tag + QByteArray::fromHex("ffffffff0f");
        verify(maximum, expected, maximum);
        const auto overflow = tag + QByteArray::fromHex("8080808010");
        const auto wrongType = QByteArray(1, char(tag.at(0) + 2)) + '\0';
        for (const auto &bad : {overflow, wrongType}) {
            check(!decodeSync(bad + known), "a valid duplicate hid an invalid field");
            check(!decodeSync(known + bad), "a bad suffix yielded a partial status");
        }
        check(!decodeSync(known + tag + '\x80'), "truncated integer");
    }

    // Last valid top-level value wins, including zero. Nested fields in extensions stay opaque.
    verify(QByteArray::fromHex("40051001388100c00080009000830038003002"), {{}, 3, {}, {}, {}, 2, 0, 0},
           QByteArray::fromHex("1003300238004000"));
    const auto extensions = QByteArray::fromHex("48ffffffffffffffffff01 490001020304050607 4a0408044001 "
                                               "4b080110044c 4d01020304 f8ffffff0f01");
    verify(known + extensions, sample, known);
    for (const auto *bad : {"00", "08", "888080801000", "4880", "48ffffffffffffffffff02", "4900",
                            "4a02ff", "4b0801", "4b54", "4c", "4d010203", "4e", "4f"}) {
        check(!decodeSync(known + QByteArray::fromHex(bad)), bad);
    }

    const auto groups = [](int depth) {
        return QByteArray(depth, '\x4b') + QByteArray::fromHex("0801") + QByteArray(depth, '\x4c');
    };
    verify(groups(100), {}, {});
    check(!decodeSync(groups(101)), "101 nested groups");
    // Both length-delimited extensions are complete. Only the second exceeds the local byte budget.
    const QByteArray padding(1024 * 1024 - 6, '\0');
    verify(QByteArray::fromHex("40004afaff3f") + padding, {{}, {}, {}, {}, {}, {}, {}, 0},
           QByteArray::fromHex("4000"));
    check(!decodeSync(QByteArray::fromHex("40004afbff3f") + padding + '\0'), "1 MiB plus one");
    verify(known, sample, known);
}

QByteArray convert(const QByteArray &hex, bool roundtrip)
{
    const auto bytes = QByteArray::fromHex(hex);
    if (hex.isEmpty() || (hex != "-" && bytes.toHex() != hex.toLower())) return "invalid";
    const auto value = decodeSync(bytes);
    if (!value) return "invalid";
    if (roundtrip) {
        const auto encoded = encodeSync(*value);
        return encoded.isEmpty() ? QByteArray("-") : encoded.toHex();
    }
    QByteArray line;
    for (auto field : fields) {
        if (!line.isEmpty()) line += ',';
        const auto &number = (*value).*field;
        line += number ? QByteArray::number(*number) : QByteArray("-");
    }
    return line;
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
            out << encodeSync(sample).toHex() << '\n';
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
