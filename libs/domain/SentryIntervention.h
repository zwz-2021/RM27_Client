#pragma once

#include "Ammunition.h"
#include "BasicData.h"
#include "RemoteHeal.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>

namespace rm27::domain {

// §2.2.31 没有编号 2。请求与界面共用此表，收到的未知结果码另行保留。
namespace sentryCommand {
inline constexpr std::uint32_t ordinaryAmmo = 1;
inline constexpr std::uint32_t remoteAmmo = 3;
inline constexpr std::uint32_t remoteHeal = 4;
inline constexpr std::uint32_t respawn = 5;
inline constexpr std::uint32_t paidRespawn = 6;
inline constexpr std::uint32_t attack = 7;
inline constexpr std::uint32_t defense = 8;
inline constexpr std::uint32_t movement = 9;
inline constexpr std::uint32_t poweredAttack = 10;
inline constexpr std::uint32_t poweredDefense = 11;
inline constexpr std::uint32_t poweredMovement = 12;
} // namespace sentryCommand

inline constexpr std::array<std::uint32_t, 11> sentryCommands{
    sentryCommand::ordinaryAmmo, sentryCommand::remoteAmmo, sentryCommand::remoteHeal,
    sentryCommand::respawn, sentryCommand::paidRespawn,
    sentryCommand::attack, sentryCommand::defense, sentryCommand::movement,
    sentryCommand::poweredAttack, sentryCommand::poweredDefense, sentryCommand::poweredMovement
};

constexpr bool validSentryCommand(std::int64_t id)
{
    for (const auto command : sentryCommands) {
        if (id == command) {
            return true;
        }
    }
    return false;
}

// §5.7.2 干预附加费与操作本身的金币费用分开。实收方式不明时同时报价，不从结果倒推方式。
struct SentryIntervention {
    static constexpr unsigned automaticFee = 50;
    static constexpr unsigned semiAutomaticFee = 0;
    static constexpr unsigned postureCooldownSeconds = 5;
    std::optional<std::uint32_t> balance;
    RemoteHeal heal;

    // §2.2.4 和 P-002 两个数组的第 4 项均为己方哨兵。长度不符时单独放弃相应读数。
    struct Stock {
        std::optional<std::uint32_t> health;
        std::optional<std::int32_t> cumulativeAmmo;

        static Stock fromReport(const GlobalUnitData &units)
        {
            constexpr std::size_t sentryIndex = 3;
            static_assert(healthSlots[sentryIndex] == 7 && bulletSlots[sentryIndex] == 7);
            Stock result;
            if (units.robot_health.size() == healthSlots.size()) {
                result.health = units.robot_health[sentryIndex];
            }
            if (units.robot_bullets.size() == bulletSlots.size()) {
                result.cumulativeAmmo = units.robot_bullets[sentryIndex];
            }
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
        if (!cost) {
            return std::nullopt;
        }
        return totals(*cost);
    }

    // §2.2.31 不带发数，只能估算 17 mm 补弹的最小一档。
    struct AmmoQuote {
        std::uint32_t rounds;
        Totals cost;
    };

    static std::optional<AmmoQuote> minimumAmmo(std::uint32_t command)
    {
        if (command == sentryCommand::remoteAmmo) {
            return AmmoQuote{RemoteAmmo::smallRounds, totals(RemoteAmmo::price)};
        }
        if (command != sentryCommand::ordinaryAmmo) {
            return std::nullopt;
        }
        constexpr int sentryCalibreMm = 17;
        const auto rule = ordinaryAmmo(sentryCalibreMm);
        if (!rule) {
            return std::nullopt;
        }
        return AmmoQuote{rule->unit, totals(rule->unitPrice)};
    }

    constexpr std::optional<unsigned> shortfall(std::uint32_t amount) const
    {
        if (!balance) {
            return std::nullopt;
        }
        return *balance < amount ? amount - *balance : 0u;
    }

    constexpr std::optional<unsigned> automaticShortfall() const
    {
        return shortfall(automaticFee);
    }

    static constexpr bool switchesPosture(std::uint32_t id)
    {
        return id >= sentryCommand::attack && id <= sentryCommand::poweredMovement;
    }

    enum class Comparison { Unknown, DifferentPosture, DifferentPower, Matches };
    std::optional<SentryStatusSync> postureReport;

    // §2.2.28 与 §2.2.31 两组姿态指令均按进攻、防御、移动排列。
    // 先比姿态，再看强化。同步相符不能证明指令成功或冷却已结束。
    Comparison comparePosture(std::uint32_t id) const
    {
        if (!switchesPosture(id) || !postureReport || !postureReport->posture()) {
            return Comparison::Unknown;
        }
        const bool powered = id >= sentryCommand::poweredAttack;
        const auto firstId = powered ? sentryCommand::poweredAttack : sentryCommand::attack;
        const auto targetId = id - firstId + static_cast<std::uint32_t>(SentryPosture::Attack);
        if (postureReport->posture_id != targetId) {
            return Comparison::DifferentPosture;
        }
        const auto strength = postureReport->strength();
        if (!strength) {
            return Comparison::Unknown;
        }
        const bool currentlyPowered = *strength == SentryStrength::Powered;
        return currentlyPowered == powered ? Comparison::Matches : Comparison::DifferentPower;
    }
};

} // namespace rm27::domain
