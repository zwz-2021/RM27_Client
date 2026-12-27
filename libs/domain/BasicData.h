#pragma once

#include "EventData.h"
#include "FieldBounds.h"
#include "MatchData.h"
#include "RobotIdentity.h"
#include "RobotStaticData.h"

#include <array>
#include <cstdint>
#include <optional>
#include <string>
#include <variant>
#include <vector>

namespace rm27::domain {

struct RobotDynamicData {
    std::optional<std::uint32_t> current_health;
    std::optional<float> current_heat, last_projectile_fire_rate;
    std::optional<std::uint32_t> reserved, current_buffer_energy, current_experience;
    std::optional<std::uint32_t> experience_for_upgrade, total_projectiles_fired, remaining_ammo;
    std::optional<bool> is_out_of_combat;
    std::optional<std::uint32_t> out_of_combat_countdown;
    std::optional<bool> can_remote_heal, can_remote_ammo;
};

// Communication 2.2.12: armor is one aggregate module state, not four plates.
struct RobotModuleData {
    std::optional<std::uint32_t> power_manager, rfid, light_strip, small_shooter;
    std::optional<std::uint32_t> big_shooter, uwb, armor, video_transmission;
    std::optional<std::uint32_t> capacitor, main_controller, modular_42mm;
};

// Section 2.2.8: one cumulative snapshot for the current life.
struct RobotInjuryData {
    std::optional<std::uint32_t> total_damage, collision_damage;
    std::optional<std::uint32_t> small_projectile_damage, large_projectile_damage, dart_splash_damage;
    std::optional<std::uint32_t> module_offline_damage, offline_damage, penalty_damage;
    std::optional<std::uint32_t> server_kill_damage, killer_id;
};

struct RobotRespawnData {
    std::optional<bool> is_pending_respawn;
    std::optional<std::uint32_t> total_respawn_progress, current_respawn_progress;
    std::optional<bool> can_free_respawn;
    std::optional<std::uint32_t> gold_cost_for_respawn;
    std::optional<bool> can_pay_for_respawn;
};

// §2.2.22. Presence alone does not establish whether fields 6–8 apply.
// Preserve all step codes and the two independent durations in seconds.
struct TechCoreMotionStateSync {
    std::optional<std::uint32_t> maximum_difficulty_level, basic_state;
    std::optional<std::uint32_t> putin_state, move_state, rotate_state;
    std::optional<std::uint32_t> enemy_core_status, remain_time_all, remain_time_step;
};

// §2.2.24. Keep the three optional codes separate from RobotStaticStatus.
struct RobotPerformanceSelectionSync {
    std::optional<std::uint32_t> shooter, chassis, sentry_control;
};

// §2.2.27 contains no size, team or activation opportunities. Preserve
// presence and the raw values separately from the triggered result event.
struct RuneStatusSync {
    std::optional<std::uint32_t> rune_status, activated_arms;
    std::optional<float> average_rings;
};

// §2.2.13. World coordinates (m) and heading (degrees, north = 0).
struct RobotPosition {
    std::optional<float> x, y, z, yaw;
    std::optional<std::uint32_t> robot_id;

    bool hasFiniteValues() const;
    bool outsideField() const;
};

struct Buff {
    std::optional<std::uint32_t> robot_id;
    std::optional<std::uint32_t> buff_type;
    std::optional<std::int32_t> buff_level;
    std::optional<std::uint32_t> buff_max_time;
    std::optional<std::uint32_t> buff_left_time;
};

struct PenaltyInfo {
    std::optional<std::uint32_t> penalty_type;
    std::optional<std::uint32_t> penalty_effect_sec;
    std::optional<std::uint32_t> total_penalty_num;
};

struct CustomByteBlock {
    static constexpr int maxDataBytes = 300;
    std::optional<std::string> data;
};

// §2.2.28. Keep an unknown ID distinct from an omitted one.
enum class SentryPosture : std::uint32_t { Attack = 1, Defense = 2, Movement = 3 };

struct SentryStatusSync {
    std::optional<std::uint32_t> posture_id;
    std::optional<bool> is_weakened, is_powered;

    std::optional<SentryPosture> posture() const
    {
        switch (posture_id.value_or(0)) {
        case 1: return SentryPosture::Attack;
        case 2: return SentryPosture::Defense;
        case 3: return SentryPosture::Movement;
        default: return std::nullopt;
        }
    }
};

// §2.2.32. A result carries a command kind, not a unique request ID.
struct SentryCtrlResult {
    std::optional<std::uint32_t> command_id, result_code;
};

// §2.2.30. Preserve raw target and gate codes, including unknown values.
struct DartSelectTargetStatusSync {
    std::optional<std::uint32_t> target_id, open;
};

using BasicMessage = std::variant<GameData, GlobalUnitData, LogisticsData,
                                  RobotStaticData, RobotDynamicData, RobotModuleData,
                                  RobotInjuryData, RobotRespawnData, GlobalSpecialMechanismData, EventData,
                                  RuneStatusSync, RobotPerformanceSelectionSync,
                                  RobotPosition, Buff, PenaltyInfo, CustomByteBlock, SentryStatusSync, SentryCtrlResult, DartSelectTargetStatusSync,
                                  TechCoreMotionStateSync>;

} // namespace rm27::domain
