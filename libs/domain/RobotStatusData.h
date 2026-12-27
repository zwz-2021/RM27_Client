#pragma once

#include "RobotStaticData.h"

#include <cstdint>
#include <optional>

namespace rm27::domain {

// §2.2.11 当前热量和上次射速均保留原始小数。缺失、显式零和 false 含义不同。
struct RobotDynamicData {
    std::optional<std::uint32_t> current_health;
    std::optional<float> current_heat;
    std::optional<float> last_projectile_fire_rate; // 单位未定，不作换算
    std::optional<std::uint32_t> reserved;
    std::optional<std::uint32_t> current_buffer_energy; // J
    std::optional<std::uint32_t> current_experience;
    std::optional<std::uint32_t> experience_for_upgrade;
    std::optional<std::uint32_t> total_projectiles_fired;
    std::optional<std::uint32_t> remaining_ammo; // 单机剩余允许量，与全队弹量数组分开
    std::optional<bool> is_out_of_combat;
    std::optional<std::uint32_t> out_of_combat_countdown; // 秒
    std::optional<bool> can_remote_heal;
    std::optional<bool> can_remote_ammo;
};

// §2.2.12 装甲只上报一个汇总状态。模块安装情况和操作权限分开解释。
struct RobotModuleData {
    std::optional<std::uint32_t> power_manager;
    std::optional<std::uint32_t> rfid;
    std::optional<std::uint32_t> light_strip;
    std::optional<std::uint32_t> small_shooter;
    std::optional<std::uint32_t> big_shooter;
    std::optional<std::uint32_t> uwb;
    std::optional<std::uint32_t> armor;
    std::optional<std::uint32_t> video_transmission;
    std::optional<std::uint32_t> capacitor;
    std::optional<std::uint32_t> main_controller;
    std::optional<std::uint32_t> modular_42mm;
};

// §2.2.8 每条是本次存活期间的累计快照，不能再与上一条相加。
struct RobotInjuryData {
    std::optional<std::uint32_t> total_damage;
    std::optional<std::uint32_t> collision_damage;
    std::optional<std::uint32_t> small_projectile_damage;
    std::optional<std::uint32_t> large_projectile_damage;
    std::optional<std::uint32_t> dart_splash_damage;
    std::optional<std::uint32_t> module_offline_damage;
    std::optional<std::uint32_t> offline_damage;
    std::optional<std::uint32_t> penalty_damage;
    std::optional<std::uint32_t> server_kill_damage;
    std::optional<std::uint32_t> killer_id;
};

// §2.2.9 总进度、当前进度和资格独立上报。进度到达上限仍须等待实收存活状态。
struct RobotRespawnData {
    std::optional<bool> is_pending_respawn;
    std::optional<std::uint32_t> total_respawn_progress;
    std::optional<std::uint32_t> current_respawn_progress;
    std::optional<bool> can_free_respawn;
    std::optional<std::uint32_t> gold_cost_for_respawn; // 金币
    std::optional<bool> can_pay_for_respawn;
};

} // namespace rm27::domain
