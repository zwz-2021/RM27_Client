#pragma once

#include "BasicData.h"
#include <array>
#include <cstdint>
#include <optional>

namespace rm27::domain {

// Communication §2.2.31. The same set drives the request guard and the local comparison.
inline constexpr std::array<std::uint32_t, 11> sentryCommands{1, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12};

constexpr bool validSentryCommand(std::int64_t id)
{
    for (const auto command : sentryCommands)
        if (id == command) return true;
    return false;
}

// Rules §5.7.2. Neither a missing mode nor a result identifies the effective mode.
// This is only the extra fee, before any cost of the requested operation.
struct SentryIntervention {
    static constexpr unsigned automaticFee = 50;
    static constexpr unsigned semiAutomaticFee = 0;
    static constexpr unsigned postureCooldownSeconds = 5;
    std::optional<std::uint32_t> balance;

    constexpr std::optional<unsigned> automaticShortfall() const
    {
        if (!balance) return std::nullopt;
        return *balance < automaticFee ? automaticFee - *balance : 0u;
    }

    static constexpr bool switchesPosture(std::uint32_t id) { return id >= 7 && id <= 12; }
};

} // namespace rm27::domain
