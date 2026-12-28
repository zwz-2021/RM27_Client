#pragma once

#include "MatchClock.h"

#include <cstdint>
#include <optional>

namespace rm27::domain {

// §5.7.2。前两项是目标姿态各自的本局累计，第三项是距最近一次实际切换的时长。
// 只用现场核实的值。强化是否计入普通累计待官方确认，两列不能相加或互相补缺。
struct SentryTiming {
    static constexpr unsigned cooldownSeconds = 5;
    static constexpr unsigned weakenedAfterMs = 180'000;
    static constexpr unsigned poweredLimitMs = 15'000;

    std::optional<std::uint32_t> postureMs;
    std::optional<std::uint32_t> poweredMs;
    std::optional<std::uint32_t> sinceSwitchMs;

    constexpr bool valid() const
    {
        constexpr std::uint32_t matchMs = matchDurationSeconds * 1000;
        return postureMs.value_or(0) <= matchMs && poweredMs.value_or(0) <= matchMs
            && sinceSwitchMs.value_or(0) <= matchMs;
    }

    constexpr std::optional<bool> overWeakeningThreshold() const
    {
        if (!postureMs) {
            return std::nullopt;
        }
        return *postureMs > weakenedAfterMs;
    }

    constexpr std::optional<std::uint32_t> poweredRemainingMs() const
    {
        if (!poweredMs) {
            return std::nullopt;
        }
        return *poweredMs < poweredLimitMs ? poweredLimitMs - *poweredMs : 0;
    }

    constexpr std::optional<std::uint32_t> cooldownRemainingMs() const
    {
        constexpr std::uint32_t limitMs = cooldownSeconds * 1000;
        if (!sinceSwitchMs) {
            return std::nullopt;
        }
        return *sinceSwitchMs < limitMs ? limitMs - *sinceSwitchMs : 0;
    }
};

} // namespace rm27::domain
