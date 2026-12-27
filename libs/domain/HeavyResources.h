#pragma once

#include "BasicData.h"
#include <cstdint>
#include <optional>

namespace rm27::domain {

// Only the synchronized prerequisites. This never grants control of a seat.
enum class ResourceBlock {
    None, UnknownMatch, OutsideMatch, Paused, UnknownRobot, Disconnected, OffField,
    UnknownLife, Alive, Dead, NoDynamic, StaleDynamic, UnknownCombat, InCombat,
    NoRespawn, StaleRespawn, UnknownPending, NotPending,
    UnknownProgress, Incomplete, Complete, UnknownPermission, Denied, MissingCost, MissingBalance, Shortfall
};

inline ResourceBlock resourceBlock(const GameData *game, const RobotStaticData &robot)
{
    using Block = ResourceBlock;
    if (robot.connection_state == 0) return Block::Disconnected;
    if (robot.field_state == 1) return Block::OffField;
    if (robot.connection_state != 1 || robot.field_state != 0) return Block::UnknownRobot;
    if (!game || !game->current_stage || *game->current_stage > 5) return Block::UnknownMatch;
    if (*game->current_stage != 4) return Block::OutsideMatch;
    if (game->is_paused == true) return Block::Paused;
    if (!game->is_paused || !game->current_round.value_or(0)) return Block::UnknownMatch;
    return Block::None;
}

// Rules tables 5-7 and 5-9. P-006 approves only these two cmd 5
// parameters. The six seconds start at success, not at a local click.
struct RemoteAmmo {
    static constexpr unsigned smallRounds = 100;
    static constexpr unsigned largeRounds = 10;
    static constexpr unsigned price = 150;
    static constexpr unsigned delaySeconds = 6;
};

struct RemoteHeal {
    static constexpr unsigned delaySeconds = 6;
    static constexpr unsigned nominalPercent = 60;
    std::optional<std::int32_t> remainingSeconds;
    std::optional<std::uint32_t> baseHealth;

    // Table 5-7: 50 + ceil((420 - seconds remaining) * 20 / 60).
    std::optional<std::uint32_t> price() const
    {
        if (!remainingSeconds || *remainingSeconds < 0 || *remainingSeconds > 420) return std::nullopt;
        return 50u + ((420u - *remainingSeconds) * 20u + 59u) / 60u;
    }

    // §5.3.1 and table 5-19. This ratio uses current base health only.
    // At settlement the cap and the logistics coefficient may have changed.
    std::optional<double> percent() const
    {
        if (!baseHealth || *baseHealth > 10000) return std::nullopt;
        const auto loss = 10000u - *baseHealth;
        return nominalPercent * (20000u - loss) / 20000.0;
    }
};

struct HeavyResources {
    ResourceBlock common = ResourceBlock::UnknownMatch;
    std::optional<std::uint32_t> life;
    std::optional<RobotRespawnData> respawn;
    bool staleRespawn = false;
    std::optional<std::uint32_t> balance;
    std::optional<RobotDynamicData> dynamic;
    bool staleDynamic = false;
    RemoteHeal heal;

    ResourceBlock remoteSupplyBlock() const
    {
        using Block = ResourceBlock;
        if (life == 2) return Block::Dead;
        if (life != 1) return Block::UnknownLife;
        if (common != Block::None) return common;
        if (!dynamic) return staleDynamic ? Block::StaleDynamic : Block::NoDynamic;
        if (!dynamic->is_out_of_combat) return Block::UnknownCombat;
        return *dynamic->is_out_of_combat ? Block::None : Block::InCombat;
    }

    ResourceBlock remoteAmmoBlock() const
    {
        using Block = ResourceBlock;
        const auto block = remoteSupplyBlock();
        if (block != Block::None) return block;
        if (!dynamic->can_remote_ammo) return Block::UnknownPermission;
        if (!*dynamic->can_remote_ammo) return Block::Denied;
        return paymentBlock(RemoteAmmo::price);
    }

    ResourceBlock remoteHealBlock() const
    {
        using Block = ResourceBlock;
        const auto block = remoteSupplyBlock();
        if (block != Block::None) return block;
        if (!dynamic->can_remote_heal) return Block::UnknownPermission;
        if (!*dynamic->can_remote_heal) return Block::Denied;
        return paymentBlock(heal.price());
    }

    ResourceBlock respawnBlock() const
    {
        using Block = ResourceBlock;
        if (life == 1) return Block::Alive;
        if (life != 2) return Block::UnknownLife;
        if (common != Block::None) return common;
        if (!respawn) return staleRespawn ? Block::StaleRespawn : Block::NoRespawn;
        if (!respawn->is_pending_respawn) return Block::UnknownPending;
        if (!*respawn->is_pending_respawn) return Block::NotPending;
        if (!respawn->total_respawn_progress.value_or(0) || !respawn->current_respawn_progress)
            return Block::UnknownProgress;
        return Block::None;
    }

    // Rules §5.3.2. Never advance progress from a local timer or infer
    // permission from a full bar. A new static life state confirms revival.
    ResourceBlock freeRespawnBlock() const
    {
        using Block = ResourceBlock;
        const auto block = respawnBlock();
        if (block != Block::None) return block;
        if (*respawn->current_respawn_progress < *respawn->total_respawn_progress) return Block::Incomplete;
        if (!respawn->can_free_respawn) return Block::UnknownPermission;
        return *respawn->can_free_respawn ? Block::None : Block::Denied;
    }

    ResourceBlock paymentBlock(std::optional<std::uint32_t> cost) const
    {
        if (!cost) return ResourceBlock::MissingCost;
        if (!balance) return ResourceBlock::MissingBalance;
        return *balance < *cost ? ResourceBlock::Shortfall : ResourceBlock::None;
    }

    // §2.2.9 fields 5 and 6 are authoritative. The fee is not derived
    // from the level or a locally extrapolated game clock.
    ResourceBlock paidRespawnBlock() const
    {
        using Block = ResourceBlock;
        const auto block = respawnBlock();
        if (block != Block::None) return block;
        if (*respawn->current_respawn_progress >= *respawn->total_respawn_progress) return Block::Complete;
        if (!respawn->can_pay_for_respawn) return Block::UnknownPermission;
        if (!*respawn->can_pay_for_respawn) return Block::Denied;
        return paymentBlock(respawn->gold_cost_for_respawn);
    }

    std::optional<std::uint32_t> shortfall(std::uint32_t cost) const
    {
        if (!balance) return std::nullopt;
        return cost > *balance ? cost - *balance : 0u;
    }
};

// Rules tables 5-7 and 5-8. The cap is for the entire team, including
// earlier purchases. Neither a robot's ammo nor its shots tell us the rest.
struct AmmoExchange {
    std::uint32_t unit;
    std::uint32_t teamCap;
    std::uint32_t unitPrice;

    std::optional<std::uint32_t> price(std::uint32_t rounds) const
    {
        if (!rounds || rounds > teamCap || rounds % unit) return std::nullopt;
        return rounds / unit * unitPrice;
    }
};

inline std::optional<AmmoExchange> ordinaryAmmo(int calibre)
{
    switch (calibre) {
    case 17: return AmmoExchange{10, 1000, 10};
    case 42: return AmmoExchange{1, 100, 10};
    default: return std::nullopt;
    }
}

} // namespace rm27::domain
