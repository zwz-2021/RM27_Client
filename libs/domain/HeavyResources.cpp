#include "HeavyResources.h"

#include "AssemblyLevels.h"
#include "MatchClock.h"

namespace rm27::domain {
namespace {

using Block = ResourceBlock;
constexpr std::uint32_t alive = 1;
constexpr std::uint32_t dead = 2;

ResourceBlock permissionBlock(std::optional<bool> permission)
{
    if (!permission) {
        return Block::UnknownPermission;
    }
    return *permission ? Block::None : Block::Denied;
}

ResourceBlock remotePaymentBlock(const HeavyResources &resources, std::optional<bool> permission,
                                 std::optional<std::uint32_t> cost)
{
    const auto prerequisite = resources.remoteSupplyBlock();
    if (prerequisite != Block::None) {
        return prerequisite;
    }
    const auto authorization = permissionBlock(permission);
    return authorization == Block::None ? resources.paymentBlock(cost) : authorization;
}

} // namespace

ResourceBlock resourceBlock(const GameData *game, const RobotStaticData &robot)
{
    if (robot.connection_state == 0) {
        return Block::Disconnected;
    }
    if (robot.field_state == 1) {
        return Block::OffField;
    }
    if (robot.connection_state != 1 || robot.field_state != 0) {
        return Block::UnknownRobot;
    }
    if (!game || !game->current_stage || *game->current_stage > finalStage) {
        return Block::UnknownMatch;
    }
    if (*game->current_stage != competitionStage) {
        return Block::OutsideMatch;
    }
    if (game->is_paused == true) {
        return Block::Paused;
    }
    if (!game->is_paused || !game->current_round.value_or(0)) {
        return Block::UnknownMatch;
    }
    return Block::None;
}

std::optional<std::uint32_t> heavyRespawnPrice(const GameData *game, std::optional<std::uint32_t> level)
{
    if (!game || game->current_stage != competitionStage) {
        return std::nullopt;
    }
    // §5.5.1 表 5-12 只接受重装实际等级。绝不能拿其他席位的等级估价。
    if (!level || !validHeavyLevel(*level)) {
        return std::nullopt;
    }
    const auto elapsed = pricingElapsedSeconds(game->stage_countdown_sec);
    if (!elapsed) {
        return std::nullopt;
    }

    // 表 5-7 立即复活先将分钟数向上取整，回血则是对金额取整。
    constexpr unsigned coinsPerMinute = 80;
    constexpr unsigned coinsPerLevel = 20;
    const auto minutes = (*elapsed + secondsPerMinute - 1) / secondsPerMinute;
    return minutes * coinsPerMinute + *level * coinsPerLevel;
}

std::optional<RemoteHeal::Estimate> HeavyResources::healEstimate() const
{
    if (!dynamic || !dynamic->current_health || !maxHealth) {
        return std::nullopt;
    }
    return heal.estimate(*dynamic->current_health, *maxHealth);
}

ResourceBlock HeavyResources::activeRobotBlock() const
{
    if (life == dead) {
        return Block::Dead;
    }
    if (life != alive) {
        return Block::UnknownLife;
    }
    return common;
}

ResourceBlock HeavyResources::remoteSupplyBlock() const
{
    if (const auto block = activeRobotBlock(); block != Block::None) {
        return block;
    }
    if (!dynamic) {
        return staleDynamic ? Block::StaleDynamic : Block::NoDynamic;
    }
    if (!dynamic->is_out_of_combat) {
        return Block::UnknownCombat;
    }
    return *dynamic->is_out_of_combat ? Block::None : Block::InCombat;
}

ResourceBlock HeavyResources::remoteAmmoBlock() const
{
    const auto permission = dynamic ? dynamic->can_remote_ammo : std::nullopt;
    return remotePaymentBlock(*this, permission, RemoteAmmo::price);
}

ResourceBlock HeavyResources::remoteHealBlock() const
{
    const auto permission = dynamic ? dynamic->can_remote_heal : std::nullopt;
    return remotePaymentBlock(*this, permission, heal.price());
}

ResourceBlock HeavyResources::respawnBlock() const
{
    if (life == alive) {
        return Block::Alive;
    }
    if (life != dead) {
        return Block::UnknownLife;
    }
    if (common != Block::None) {
        return common;
    }
    if (!respawn) {
        return staleRespawn ? Block::StaleRespawn : Block::NoRespawn;
    }
    if (!respawn->is_pending_respawn) {
        return Block::UnknownPending;
    }
    if (!*respawn->is_pending_respawn) {
        return Block::NotPending;
    }
    if (!respawn->total_respawn_progress.value_or(0) || !respawn->current_respawn_progress) {
        return Block::UnknownProgress;
    }
    return Block::None;
}

std::optional<std::uint32_t> HeavyResources::remainingProgress() const
{
    if (respawnBlock() != Block::None) {
        return std::nullopt;
    }
    // 总量已由服务器计算，不再乘后勤系数，也不根据本机时间推进。
    const auto total = *respawn->total_respawn_progress;
    const auto current = *respawn->current_respawn_progress;
    return current < total ? total - current : 0u;
}

ResourceBlock HeavyResources::freeRespawnBlock() const
{
    const auto block = respawnBlock();
    if (block != Block::None) {
        return block;
    }
    if (*respawn->current_respawn_progress < *respawn->total_respawn_progress) {
        return Block::Incomplete;
    }
    // 读条完成仍需第 4 字段明确许可。复活结果以新存活状态为准。
    return permissionBlock(respawn->can_free_respawn);
}

ResourceBlock HeavyResources::paidRespawnBlock() const
{
    const auto block = respawnBlock();
    if (block != Block::None) {
        return block;
    }
    if (*respawn->current_respawn_progress >= *respawn->total_respawn_progress) {
        return Block::Complete;
    }
    // §2.2.9 第 5、6 字段给出真实费用与资格，理论价格仅供核对。
    const auto permission = permissionBlock(respawn->can_pay_for_respawn);
    return permission == Block::None ? paymentBlock(respawn->gold_cost_for_respawn) : permission;
}

ResourceBlock HeavyResources::paymentBlock(std::optional<std::uint32_t> cost) const
{
    if (!cost) {
        return Block::MissingCost;
    }
    const auto missingCoins = shortfall(*cost);
    if (!missingCoins) {
        return Block::MissingBalance;
    }
    return *missingCoins == 0 ? Block::None : Block::Shortfall;
}

std::optional<std::uint32_t> HeavyResources::shortfall(std::uint32_t cost) const
{
    if (!balance) {
        return std::nullopt;
    }
    return cost > *balance ? cost - *balance : 0u;
}

} // namespace rm27::domain
