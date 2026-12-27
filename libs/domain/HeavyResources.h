#pragma once

#include "BasicData.h"
#include "Ammunition.h"
#include "RemoteHeal.h"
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

// Table 5-7 rounds the elapsed fraction up to whole minutes before the
// 80-coin multiplier. Never substitute this check for the reported quote.
inline std::optional<std::uint32_t> heavyRespawnPrice(const GameData *game,
                                                     std::optional<std::uint32_t> level)
{
    if (!game || game->current_stage != 4 || !game->stage_countdown_sec) return std::nullopt;
    const auto remaining = *game->stage_countdown_sec;
    if (remaining < 0 || remaining > 420) return std::nullopt;
    // §5.5.1 and table 5-12. Only the actual heavy robot's level is admissible.
    if (level != 1 && level != 5 && level != 7 && level != 10) return std::nullopt;
    const auto minutes = (420u - remaining + 59u) / 60u;
    return minutes * 80u + *level * 20u;
}

struct HeavyResources {
    ResourceBlock common = ResourceBlock::UnknownMatch;
    std::optional<std::uint32_t> life;
    std::optional<RobotRespawnData> respawn;
    bool staleRespawn = false;
    std::optional<bool> baseRespawnBoost;
    std::optional<std::uint32_t> expectedRespawnPrice;
    std::optional<std::uint32_t> balance;
    std::optional<RobotDynamicData> dynamic;
    bool staleDynamic = false;
    RemoteHeal heal;
    std::optional<std::uint32_t> maxHealth;

    std::optional<RemoteHeal::Estimate> healEstimate() const
    {
        if (!dynamic || !dynamic->current_health || !maxHealth) return std::nullopt;
        return heal.estimate(*dynamic->current_health, *maxHealth);
    }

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

    // The server already supplies the total. Do not apply the logistics
    // coefficient again, or assume that a station is active from coordinates.
    std::optional<std::uint32_t> remainingProgress() const
    {
        if (respawnBlock() != ResourceBlock::None) return std::nullopt;
        const auto total = *respawn->total_respawn_progress;
        const auto current = *respawn->current_respawn_progress;
        return current < total ? total - current : 0u;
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

} // namespace rm27::domain
