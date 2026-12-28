#pragma once

#include <cstdint>
#include <optional>

namespace rm27::domain {

// §2.2.23～24。保留干预核对中的未知状态。自动是明确选择的 0，不是未选择时的占位。
enum class SentryControlMode { Unverified, Automatic, SemiAutomatic };

inline constexpr std::uint32_t automaticControlCode = 0;
inline constexpr std::uint32_t semiAutomaticControlCode = 1;

constexpr std::optional<std::uint32_t> sentryControlCode(SentryControlMode mode)
{
    switch (mode) {
    case SentryControlMode::Automatic: return automaticControlCode;
    case SentryControlMode::SemiAutomatic: return semiAutomaticControlCode;
    case SentryControlMode::Unverified: break;
    }
    return std::nullopt;
}

// §2.2.24 每条同步独立解读。Received 时 code 为空表示缺项，未知码保留原数值。
struct SentryModeReport {
    enum class State { Unavailable, Denied, Waiting, Expired, Received };
    State state = State::Unavailable;
    std::optional<std::uint32_t> code;
    bool sameRound = false;
    bool includesPerformance = false;

    SentryControlMode mode() const
    {
        if (code == automaticControlCode) {
            return SentryControlMode::Automatic;
        }
        if (code == semiAutomaticControlCode) {
            return SentryControlMode::SemiAutomatic;
        }
        return SentryControlMode::Unverified;
    }

    // 混有地面性能的报文仍可查看，但协议未标明接收对象，不用来核对本席操作。
    SentryControlMode comparableMode() const
    {
        return state == State::Received && sameRound && !includesPerformance
            ? mode() : SentryControlMode::Unverified;
    }
};

} // namespace rm27::domain
