#include "BasicData.h"
#include "FieldBounds.h"

#include <charconv>
#include <cmath>
#include <string_view>
#include <utility>

namespace rm27::domain {

bool RobotPosition::hasFiniteValues() const
{
    for (auto v : {x, y, z, yaw})
        if (v && !std::isfinite(*v)) return false;
    return true;
}

bool RobotPosition::outsideField() const
{
    return (x && (*x < 0 || *x > fieldWidthMetres))
        || (y && (*y < 0 || *y > fieldHeightMetres));
}

static std::optional<RobotIdentity> eventRobot(std::string_view text)
{
    std::uint32_t id;
    const auto end = text.data() + text.size();
    const auto parsed = std::from_chars(text.data(), end, id);
    if (parsed.ec != std::errc{} || parsed.ptr != end) return std::nullopt;
    const auto robot = identifyRobot(id);
    if (!robot || robot->role == RobotRole::Reserved) return std::nullopt;
    return robot;
}

std::optional<Elimination> EventData::elimination() const
{
    if (event_id != 1 || !param) return std::nullopt;
    const std::string_view text(*param);
    const auto comma = text.find(',');
    if (comma == text.npos) return std::nullopt;
    const auto victim = eventRobot(text.substr(0, comma));
    const auto winner = eventRobot(text.substr(comma + 1));
    if (!victim || !winner) return std::nullopt;
    return Elimination{*victim, *winner};
}

// Event 3 carries decimal text. Compare its original digits to avoid rounding
// a value just outside the scoring range back into [1, 10].
static std::optional<std::string> parseAverageRings(std::string_view text)
{
    if (!text.empty() && text.front() == '+') text.remove_prefix(1);
    const auto exponentMark = text.find_first_of("eE");
    std::int64_t exponent = 0;
    if (exponentMark != text.npos) {
        auto power = text.substr(exponentMark + 1);
        if (!power.empty() && power.front() == '+') {
            power.remove_prefix(1);
            if (!power.empty() && power.front() == '-') return std::nullopt;
        }
        const auto end = power.data() + power.size();
        const auto parsed = std::from_chars(power.data(), end, exponent);
        if (parsed.ec != std::errc{} || parsed.ptr != end) return std::nullopt;
    }

    std::string digits(text.substr(0, exponentMark));
    const auto point = digits.find('.');
    const auto integerDigits = point == digits.npos ? digits.size() : point;
    if (point != digits.npos) digits.erase(point, 1);
    if (digits.find_first_not_of("0123456789") != digits.npos) return std::nullopt;
    const auto first = digits.find_first_not_of('0');
    if (first == digits.npos) return std::nullopt;
    const auto last = digits.find_last_not_of('0');

    // [1, 10) has one digit before the decimal point after normalization.
    const auto oneDigitExponent = std::int64_t(first) - std::int64_t(integerDigits) + 1;
    if (exponent == oneDigitExponent + 1 && first == last && digits[first] == '1') return "10";
    if (exponent != oneDigitExponent) return std::nullopt;
    auto average = digits.substr(first, last - first + 1);
    if (average.size() > 1) average.insert(1, ".");
    return average;
}

std::optional<LargeRuneResult> EventData::largeRuneResult() const
{
    if (event_id != 3 || !param) return std::nullopt;

    const char *begin = param->data();
    const char *end = begin + param->size();
    unsigned arms = 0;
    const auto parsed = std::from_chars(begin, end, arms);
    if (parsed.ec != std::errc{} || parsed.ptr == end || *parsed.ptr != ',' || arms < 5 || arms > 10)
        return std::nullopt;
    const char *ringText = parsed.ptr + 1;
    auto average = parseAverageRings({ringText, std::size_t(end - ringText)});
    if (!average) return std::nullopt;
    return LargeRuneResult{arms, std::move(*average)};
}

} // namespace rm27::domain
