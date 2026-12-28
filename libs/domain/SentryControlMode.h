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

} // namespace rm27::domain
