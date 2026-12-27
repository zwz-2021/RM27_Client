#pragma once

#include "Ammunition.h"
#include "BasicData.h"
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

    // §2.2.4 and P-002. Both arrays begin with allied 1, 3, 4 and 7.
    // Neither field reports a permission or a transaction result.
    struct Stock {
        std::optional<std::uint32_t> health;
        std::optional<std::int32_t> cumulativeAmmo;

        static Stock fromReport(const GlobalUnitData &units)
        {
            constexpr auto sentry = 3u;
            static_assert(healthSlots[sentry] == 7 && bulletSlots[sentry] == 7);
            Stock result;
            if (units.robot_health.size() == healthSlots.size())
                result.health = units.robot_health[sentry];
            if (units.robot_bullets.size() == bulletSlots.size())
                result.cumulativeAmmo = units.robot_bullets[sentry];
            return result;
        }
    };
    std::optional<Stock> stock;
    bool stockStale = false;
    std::optional<unsigned> supplyIfUnclaimed;

    struct Totals {
        std::uint32_t base;
        std::uint32_t automatic;
        std::uint32_t semiAutomatic;
    };

    static constexpr Totals totals(std::uint32_t base)
    {
        return {base, base + automaticFee, base + semiAutomaticFee};
    }

    std::optional<Totals> healTotals() const
    {
        const auto cost = heal.price();
        if (!cost) return std::nullopt;
        return totals(*cost);
    }

    // §2.2.31 carries no round count. Quote one minimum 17 mm unit only.
    struct AmmoQuote {
        std::uint32_t rounds;
        Totals cost;
    };

    static std::optional<AmmoQuote> minimumAmmo(std::uint32_t command)
    {
        if (command == 3) return AmmoQuote{RemoteAmmo::smallRounds, totals(RemoteAmmo::price)};
        if (command != 1) return std::nullopt;
        const auto rule = ordinaryAmmo(17);
        if (!rule) return std::nullopt;
        return AmmoQuote{rule->unit, totals(rule->unitPrice)};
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

    enum class Comparison { Unknown, DifferentPosture, DifferentPower, Matches };
    std::optional<SentryStatusSync> postureReport;

    // §2.2.28 and §2.2.31. This compares a proposed target with a reading.
    // Neither a match nor a change establishes a command result or cooldown.
    Comparison comparePosture(std::uint32_t id) const
    {
        if (!switchesPosture(id) || !postureReport) return Comparison::Unknown;
        const auto &report = *postureReport;
        if (!report.posture()) return Comparison::Unknown;
        const bool powered = id >= 10;
        const auto target = powered ? id - 9 : id - 6;
        if (report.posture_id != target) return Comparison::DifferentPosture;
        if (!report.is_powered || !report.is_weakened || (*report.is_powered && *report.is_weakened))
            return Comparison::Unknown;
        return *report.is_powered == powered ? Comparison::Matches : Comparison::DifferentPower;
    }
};

} // namespace rm27::domain
