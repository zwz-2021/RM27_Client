#pragma once

#include "Ammunition.h"
#include "BasicData.h"
#include "RemoteHeal.h"

#include <cstdint>
#include <optional>

namespace rm27::domain {

// 同步条件的第一个阻断原因。None 只表示本组前提满足，实际操作仍须独立授权。
enum class ResourceBlock {
    None, UnknownMatch, OutsideMatch, Paused, UnknownRobot, Disconnected, OffField,
    UnknownLife, Alive, Dead, NoDynamic, StaleDynamic, UnknownCombat, InCombat,
    NoRespawn, StaleRespawn, UnknownPending, NotPending,
    UnknownProgress, Incomplete, Complete, UnknownPermission, Denied, MissingCost, MissingBalance, Shortfall
};

// game 指向当前有效报文，缺失或已过期时传空指针。调用期间只借用输入。
ResourceBlock resourceBlock(const GameData *game, const RobotStaticData &robot);

// 仅用本局重装等级和倒计时核算理论金币。付费请求使用裁判系统实收报价。
std::optional<std::uint32_t> heavyRespawnPrice(const GameData *game, std::optional<std::uint32_t> level);

// 会话按同一时刻复制权威读数，失效的动态与复活信息只保留原因。
// 所有查询均不发包、不扣款，不跨断线、换局或重生复用。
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

    std::optional<RemoteHeal::Estimate> healEstimate() const;
    // 普通兑换在增益点核对，远程操作还需要脱战和对应许可。
    ResourceBlock activeRobotBlock() const;
    ResourceBlock remoteSupplyBlock() const;
    ResourceBlock remoteAmmoBlock() const;
    ResourceBlock remoteHealBlock() const;

    ResourceBlock respawnBlock() const;
    std::optional<std::uint32_t> remainingProgress() const;
    ResourceBlock freeRespawnBlock() const;
    ResourceBlock paidRespawnBlock() const;

    // cost 与返回的差额均为金币。未知余额返回空，足额时差额为 0。
    ResourceBlock paymentBlock(std::optional<std::uint32_t> cost) const;
    std::optional<std::uint32_t> shortfall(std::uint32_t cost) const;
};

} // namespace rm27::domain
