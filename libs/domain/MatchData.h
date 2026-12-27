#pragma once

#include "RobotIdentity.h"

#include <array>
#include <cstddef>
#include <cstdint>
#include <optional>
#include <vector>

namespace rm27::domain {

// 原始可选字段沿用公开接口。阶段秒数有符号，缺失与零分别保留。
struct GameData {
    std::optional<std::uint32_t> current_round, total_rounds, red_score, blue_score, current_stage;
    std::optional<std::int32_t> stage_countdown_sec, stage_elapsed_sec;
    std::optional<bool> is_paused;
    std::optional<std::uint32_t> game_result, end_reason;
};

// 基地按己方、对方解释，前哨字段始终按固定红蓝阵营解释。
struct GlobalUnitData {
    std::optional<std::uint32_t> base_health, base_status, base_shield;
    std::optional<std::uint32_t> outpost_R_health, outpost_R_status;
    std::optional<std::uint32_t> enemy_base_health, enemy_base_status, enemy_base_shield;
    std::optional<std::uint32_t> outpost_B_health, outpost_B_status;
    std::vector<std::uint32_t> robot_health;
    std::vector<std::int32_t> robot_bullets;
    std::optional<std::uint32_t> total_damage_ally, total_damage_enemy, total_CP_ally, total_CP_enemy;
};

struct LogisticsData {
    std::optional<std::uint32_t> remaining_economy;
    std::optional<std::uint64_t> total_economy_obtained; // 累计金币保持 64 位整数
    std::optional<std::uint32_t> tech_level, encryption_level;
};

// §2.2.6 按同一下标配对。阵地机制的正负秒数表示不同推进方。
struct MechanismTimer {
    std::uint32_t id;
    std::int32_t seconds;
};

struct GlobalSpecialMechanismData {
    std::vector<MechanismTimer> timers;
};

// P-002 己方剩余累计发弹量只有四个槽。实收负数和零原样保留。
inline constexpr std::array<int, 4> bulletSlots{1, 3, 4, 7};

inline constexpr std::array<int, bulletSlots.size()> bulletRobotIds(bool bluePerspective)
{
    auto ids = bulletSlots;
    if (bluePerspective) {
        for (auto &id : ids) {
            id += blueRobotIdOffset;
        }
    }
    return ids;
}

// §2.2.4 血量先己方后对方，队内按同一名单排列，切换蓝方只交换两半。
inline constexpr std::array<int, 2 * bulletSlots.size()> healthRobotIds(bool bluePerspective)
{
    const auto allies = bulletRobotIds(bluePerspective);
    const auto opponents = bulletRobotIds(!bluePerspective);
    std::array<int, 2 * bulletSlots.size()> ids{};
    for (std::size_t index = 0; index < allies.size(); ++index) {
        ids[index] = allies[index];
        ids[allies.size() + index] = opponents[index];
    }
    return ids;
}

inline constexpr auto healthSlots = healthRobotIds(false);

} // namespace rm27::domain
