#include "EventData.h"

#include <charconv>
#include <string_view>
#include <utility>

namespace rm27::domain {
namespace {

constexpr unsigned minActivatedArms = 5;
constexpr unsigned maxActivatedArms = 10;

template<class Integer>
std::optional<Integer> parseInteger(std::string_view text)
{
    Integer value{};
    const auto end = text.data() + text.size();
    const auto parsed = std::from_chars(text.data(), end, value);
    if (parsed.ec != std::errc{} || parsed.ptr != end) {
        return std::nullopt;
    }
    return value;
}

std::optional<RobotIdentity> eventRobot(std::string_view text)
{
    const auto id = parseInteger<std::uint32_t>(text);
    const auto robot = id ? identifyRobot(*id) : std::nullopt;
    if (!robot || robot->role == RobotRole::Reserved) {
        return std::nullopt;
    }
    return robot;
}

std::optional<std::int64_t> parseExponent(std::string_view power)
{
    if (!power.empty() && power.front() == '+') {
        power.remove_prefix(1);
        if (!power.empty() && power.front() == '-') {
            return std::nullopt;
        }
    }
    return parseInteger<std::int64_t>(power);
}

// 规则表 5-22/23 限定平均 1～10 环。按十进制原文判断，避免越界小数被浮点舍入到边界。
std::optional<std::string> parseAverageRings(std::string_view text)
{
    if (!text.empty() && text.front() == '+') {
        text.remove_prefix(1);
    }
    const auto mark = text.find_first_of("eE");
    std::int64_t exponent = 0;
    if (mark != text.npos) {
        const auto power = parseExponent(text.substr(mark + 1));
        if (!power) {
            return std::nullopt;
        }
        exponent = *power;
    }

    std::string digits(text.substr(0, mark));
    const auto point = digits.find('.');
    const auto integerDigits = point == digits.npos ? digits.size() : point;
    if (point != digits.npos) {
        digits.erase(point, 1);
    }
    const auto first = digits.find_first_not_of('0');
    if (first == digits.npos || digits.find_first_not_of("0123456789") != digits.npos) {
        return std::nullopt;
    }
    const auto last = digits.find_last_not_of('0');

    // 去除首尾零后，[1, 10) 只有一位整数，唯一允许的两位整数是 10。
    const auto oneDigitExponent = static_cast<std::int64_t>(first) - static_cast<std::int64_t>(integerDigits) + 1;
    if (exponent == oneDigitExponent + 1 && first == last && digits[first] == '1') {
        return "10";
    }
    if (exponent != oneDigitExponent) {
        return std::nullopt;
    }
    auto average = digits.substr(first, last - first + 1);
    if (average.size() > 1) {
        average.insert(1, ".");
    }
    return average;
}

} // namespace

std::optional<EventKind> EventData::kind() const
{
    if (!event_id || *event_id < static_cast<int>(EventKind::Elimination)
        || *event_id > static_cast<int>(EventKind::ModularLauncherInstalled)) {
        return std::nullopt;
    }
    return static_cast<EventKind>(*event_id);
}

std::optional<Elimination> EventData::elimination() const
{
    if (kind() != EventKind::Elimination || !param) {
        return std::nullopt;
    }
    const std::string_view text(*param);
    const auto comma = text.find(',');
    if (comma == text.npos) {
        return std::nullopt;
    }
    // 先被淘汰方，再淘汰方，都是绝对编号。
    const auto victim = eventRobot(text.substr(0, comma));
    const auto winner = eventRobot(text.substr(comma + 1));
    if (!victim || !winner) {
        return std::nullopt;
    }
    return Elimination{*victim, *winner};
}

std::optional<Team> EventData::destroyedOutpostTeam() const
{
    if (kind() == EventKind::OutpostDestroyed) {
        if (param == "11") {
            return Team::Red;
        }
        if (param == "111") {
            return Team::Blue;
        }
    }
    return std::nullopt;
}

std::optional<LargeRuneResult> EventData::largeRuneResult() const
{
    if (kind() != EventKind::LargeRuneResult || !param) {
        return std::nullopt;
    }
    const std::string_view text(*param);
    const auto comma = text.find(',');
    if (comma == text.npos) {
        return std::nullopt;
    }
    const auto arms = parseInteger<unsigned>(text.substr(0, comma));
    if (!arms || *arms < minActivatedArms || *arms > maxActivatedArms) {
        return std::nullopt;
    }
    auto average = parseAverageRings(text.substr(comma + 1));
    if (!average) {
        return std::nullopt;
    }
    return LargeRuneResult{*arms, std::move(*average)};
}

std::optional<RuneSize> EventData::activatedRune() const
{
    if (kind() == EventKind::RuneActivated) {
        if (param == "1") {
            return RuneSize::Small;
        }
        if (param == "2") {
            return RuneSize::Large;
        }
    }
    return std::nullopt;
}

bool EventData::isOutpostChange() const
{
    return kind() == EventKind::RedOutpostControl || kind() == EventKind::BlueOutpostControl;
}

bool EventData::isBaseChange() const
{
    return kind() == EventKind::RedBaseControl || kind() == EventKind::BlueBaseControl;
}

std::optional<PositionControl> EventData::positionControl() const
{
    if (!param || param->size() != 1) {
        return std::nullopt;
    }
    const char code = param->front();
    if (isOutpostChange()) {
        // 两侧前哨共用同一套红蓝绝对编号。
        switch (code) {
        case '1': return PositionControl::RedTemporary;
        case '2': return PositionControl::RedFull;
        case '3': return PositionControl::BlueTemporary;
        case '4': return PositionControl::BlueFull;
        }
    }
    if (isBaseChange()) {
        // 基地的 1 表示原属方完全控制，2 表示另一方临时控制。
        const bool redBase = kind() == EventKind::RedBaseControl;
        if (code == '1') {
            return redBase ? PositionControl::RedFull : PositionControl::BlueFull;
        }
        if (code == '2') {
            return redBase ? PositionControl::BlueTemporary : PositionControl::RedTemporary;
        }
    }
    return std::nullopt;
}

std::optional<DartHit> EventData::dartHit() const
{
    if (kind() != EventKind::DartHit || !param || param->size() != 3) {
        return std::nullopt;
    }
    const auto &code = *param;
    if ((code[0] != '1' && code[0] != '2') || code[1] != ',' || code[2] < '1' || code[2] > '5') {
        return std::nullopt;
    }
    return DartHit{code[0] == '1' ? Team::Red : Team::Blue, static_cast<DartHitTarget>(code[2] - '0')};
}

bool EventData::isNotification(EventKind expected) const
{
    return kind() == expected && (!param || param->empty());
}

bool EventData::isOpponentDartGateOpened() const
{
    return isNotification(EventKind::OpponentDartGateOpened);
}

bool EventData::isOwnBaseAttacked() const
{
    return isNotification(EventKind::OwnBaseAttacked);
}

bool EventData::isOpponentOutpostStop() const
{
    return isNotification(EventKind::OpponentOutpostStop);
}

bool EventData::isOpponentBaseArmorOpen() const
{
    return isNotification(EventKind::OpponentBaseArmorOpen);
}

bool EventData::isHeavyBufferEntry() const
{
    return isNotification(EventKind::HeavyBufferEntry);
}

std::optional<AssemblyResult> EventData::assemblyResult() const
{
    if (kind() != EventKind::AssemblyResult || !param || param->size() != 1) {
        return std::nullopt;
    }
    const char code = param->front();
    if (code < '0' || code > '8') {
        return std::nullopt;
    }
    return static_cast<AssemblyResult>(code - '0');
}

bool EventData::isModularLauncherInstalled() const
{
    return isNotification(EventKind::ModularLauncherInstalled);
}

} // namespace rm27::domain
