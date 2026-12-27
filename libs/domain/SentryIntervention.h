#pragma once

#include "RemoteHeal.h"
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
// Quote both possibilities when the underlying operation has a known cost.
struct SentryIntervention {
    static constexpr unsigned automaticFee = 50;
    static constexpr unsigned semiAutomaticFee = 0;
    static constexpr unsigned postureCooldownSeconds = 5;
    std::optional<std::uint32_t> balance;
    RemoteHeal heal;

    struct HealTotals {
        std::uint32_t base;
        std::uint32_t automatic;
        std::uint32_t semiAutomatic;
    };

    std::optional<HealTotals> healTotals() const
    {
        const auto cost = heal.price();
        if (!cost) return std::nullopt;
        return HealTotals{*cost, *cost + automaticFee, *cost + semiAutomaticFee};
    }

    constexpr std::optional<unsigned> shortfall(std::uint32_t amount) const
    {
        if (!balance) return std::nullopt;
        return *balance < amount ? amount - *balance : 0u;
    }

    constexpr std::optional<unsigned> automaticShortfall() const
    {
        return shortfall(automaticFee);
    }

    static constexpr bool switchesPosture(std::uint32_t id) { return id >= 7 && id <= 12; }
};

} // namespace rm27::domain
