#pragma once

#include "Ammunition.h"
#include "BasicData.h"
#include "RemoteHeal.h"
#include "SentryControlMode.h"
#include "SentryTiming.h"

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

// 由指挥手核对当局实际方式和官方侧条件，只参与本地判断，不增加线上字段。
struct SentryOrder {
    using Mode = SentryControlMode;
    std::uint32_t commandId = 0;
    Mode verifiedMode = Mode::Unverified;
    bool externalConditionsChecked = false;
    // 1、3 未指定数量，6 缺本机可用的哨兵计价。填现场核对的操作原价，不含干预附加费。
    std::optional<std::uint32_t> verifiedBaseCoins;
    SentryTiming timing;
};

enum class SentryBlock {
    None, UnknownCommand, NotVerified, MissingHealth, StillAlive, NoHealth,
    MissingPosture, AlreadyMatches, MissingCost, MissingBalance, InsufficientCoins,
    InvalidTiming, SwitchingTooSoon, PoweredLimitReached, ModeMismatch
};

// §5.7.2 干预附加费与操作本身的金币费用分开。实收方式不明时同时报价，不从结果倒推方式。
struct SentryIntervention {
    static constexpr unsigned automaticFee = 50;
    static constexpr unsigned semiAutomaticFee = 0;
    static constexpr unsigned postureCooldownSeconds = SentryTiming::cooldownSeconds;
    std::optional<std::uint32_t> balance;
    RemoteHeal heal;
    SentryControlMode syncedMode = SentryControlMode::Unverified;

    // 只计算每次干预的附加费。明确的半自动是零，方式不明不提供单一估价。
    static constexpr std::optional<unsigned> surcharge(SentryControlMode mode)
    {
        switch (mode) {
        case SentryControlMode::Automatic: return automaticFee;
        case SentryControlMode::SemiAutomatic: return semiAutomaticFee;
        case SentryControlMode::Unverified: break;
        }
        return std::nullopt;
    }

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

    static constexpr bool requestsRespawn(std::uint32_t id)
    {
        return id == sentryCommand::respawn || id == sentryCommand::paidRespawn;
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

    static constexpr bool requestsPoweredPosture(std::uint32_t id)
    {
        return switchesPosture(id) && id >= sentryCommand::poweredAttack;
    }

    // 核实的限制可以阻止请求。缺项仍需指挥手确认，不能从本机上次请求推算官方冷却。
    static constexpr SentryBlock timingBlock(std::uint32_t id, const SentryTiming &times)
    {
        if (!times.valid()) {
            return SentryBlock::InvalidTiming;
        }
        if (times.cooldownRemainingMs().value_or(0) > 0) {
            return SentryBlock::SwitchingTooSoon;
        }
        if (requestsPoweredPosture(id) && times.poweredRemainingMs() == 0u) {
            return SentryBlock::PoweredLimitReached;
        }
        return SentryBlock::None;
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
        const bool powered = requestsPoweredPosture(id);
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

    SentryBlock check(const SentryOrder &order) const
    {
        using Block = SentryBlock;
        using Mode = SentryOrder::Mode;
        const auto id = order.commandId;
        if (!validSentryCommand(id)) {
            return Block::UnknownCommand;
        }
        const auto fee = surcharge(order.verifiedMode);
        if (!order.externalConditionsChecked || !fee) {
            return Block::NotVerified;
        }
        if (syncedMode != Mode::Unverified && order.verifiedMode != syncedMode) {
            return Block::ModeMismatch;
        }
        if (!stock || !stock->health) {
            return Block::MissingHealth;
        }

        // 血量只能排除明显冲突。零血量不能单独证明已部署、可复活或进度已满。
        const bool reviving = requestsRespawn(id);
        if (reviving && *stock->health > 0) {
            return Block::StillAlive;
        }
        if (!reviving && *stock->health == 0) {
            return Block::NoHealth;
        }
        if (switchesPosture(id)) {
            const auto timing = timingBlock(id, order.timing);
            if (timing != Block::None) {
                return timing;
            }
            if (!postureReport || !postureReport->strength() || !postureReport->posture()) {
                return Block::MissingPosture;
            }
            if (comparePosture(id) == Comparison::Matches) {
                return Block::AlreadyMatches;
            }
        }

        const auto base = interventionBaseCost(order);
        if (!base) {
            return Block::MissingCost;
        }
        const auto total = static_cast<std::uint64_t>(*base) + *fee;
        if (total && !balance) {
            return Block::MissingBalance;
        }
        return total > balance.value_or(0) ? Block::InsufficientCoins : Block::None;
    }

    // 只读操作原价（整金币），供报价和提交共用。未知返回空，尚未包含干预附加费。
    std::optional<std::uint32_t> interventionBaseCost(const SentryOrder &order) const
    {
        const auto id = order.commandId;
        if (id == sentryCommand::remoteHeal) {
            return heal.price();
        }
        if (const auto quote = minimumAmmo(id)) {
            if (order.verifiedBaseCoins.value_or(0) < quote->cost.base) {
                return std::nullopt;
            }
            return order.verifiedBaseCoins;
        }
        if (id == sentryCommand::paidRespawn) {
            return order.verifiedBaseCoins;
        }
        return 0u;
    }
};

} // namespace rm27::domain
