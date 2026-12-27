#pragma once

#include "FieldBounds.h"

#include <array>
#include <cstdint>
#include <optional>
#include <string>
#include <variant>
#include <vector>

namespace rm27::domain {

enum class Team { Red, Blue };
enum class RobotRole { Heavy, Reserved, Infantry, Aerial, Sentry, Dart, Radar, Base, Outpost };
struct RobotIdentity {
    std::uint32_t id;
    Team team;
    RobotRole role;
};

// Appendix 2 robot IDs available for the local MQTT receiver configuration.
inline constexpr std::array<int, 16> mqttRobotIds{
    1, 3, 4, 5, 6, 7, 8, 9, 101, 103, 104, 105, 106, 107, 108, 109};

// P-003, user instruction 2026-11-01: migrate RM26's static-message convention.
// These numbers belong to RobotStaticStatus.robot_type, not RobotStatus.type.
inline std::optional<RobotRole> robotRoleFromStaticType(std::uint32_t type)
{
    switch (type) {
    case 1: return RobotRole::Heavy;
    case 2: return RobotRole::Reserved;
    case 3: case 4: case 5: return RobotRole::Infantry;
    case 6: return RobotRole::Aerial;
    case 7: return RobotRole::Sentry;
    case 8: return RobotRole::Dart;
    case 9: return RobotRole::Radar;
    default: return std::nullopt;
    }
}

// Appendix 2 IDs are independent of the type fallback above. In particular,
// IDs 10/11 name base/outpost, but no static type 10/11 convention was found.
inline std::optional<RobotIdentity> identifyRobot(std::uint32_t id)
{
    const bool blue = id >= 101 && id <= 111;
    if (!(id >= 1 && id <= 11) && !blue) return std::nullopt;
    const auto number = blue ? id - 100 : id;
    RobotRole role;
    switch (number) {
    case 1: role = RobotRole::Heavy; break;
    case 2: role = RobotRole::Reserved; break;
    case 3: case 4: case 5: role = RobotRole::Infantry; break;
    case 6: role = RobotRole::Aerial; break;
    case 7: role = RobotRole::Sentry; break;
    case 8: role = RobotRole::Dart; break;
    case 9: role = RobotRole::Radar; break;
    case 10: role = RobotRole::Base; break;
    case 11: role = RobotRole::Outpost; break;
    default: return std::nullopt;
    }
    return RobotIdentity{id, blue ? Team::Blue : Team::Red, role};
}

// Missing optional values remain unknown; zero is a valid received value.
struct GameData {
    std::optional<std::uint32_t> current_round, total_rounds, red_score, blue_score, current_stage;
    std::optional<std::int32_t> stage_countdown_sec, stage_elapsed_sec;
    std::optional<bool> is_paused;
    std::optional<std::uint32_t> game_result, end_reason;
};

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
    std::optional<std::uint64_t> total_economy_obtained;
    std::optional<std::uint32_t> tech_level, encryption_level;
};

struct RobotStaticData {
    std::optional<std::uint32_t> connection_state, field_state, alive_state, robot_id;
    // Keep the raw optional number, including zero and unknown future values.
    std::optional<std::uint32_t> robot_type;
    std::optional<std::uint32_t> performance_system_shooter, performance_system_chassis, level;
    std::optional<std::uint32_t> max_health, max_heat;
    std::optional<float> heat_cooldown_rate;
    std::optional<std::uint32_t> max_power, max_buffer_energy, max_chassis_energy;

    std::optional<RobotRole> role() const
    {
        // Same precedence as the reference client: known ID first, type second.
        // A type fallback does not invent a robot ID or team.
        if (robot_id) {
            if (const auto identity = identifyRobot(*robot_id)) return identity->role;
        }
        return robot_type ? robotRoleFromStaticType(*robot_type) : std::nullopt;
    }
};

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

struct MechanismTimer {
    std::uint32_t id;
    std::int32_t seconds;
};

struct GlobalSpecialMechanismData {
    std::vector<MechanismTimer> timers;
};

enum class PositionControl { RedTemporary, RedFull, BlueTemporary, BlueFull };
enum class RuneSize { Small, Large };
enum class AssemblyResult {
    Success, PulledOut, Timeout, AwayFromAssemblyArea, HeavyRobotDefeated,
    LevelFourCooperationTimeout, VoluntaryExit, EnergyUnitMissing, BufferExpired
};

struct LargeRuneResult {
    unsigned activatedArms;
    std::string averageRings;
};

struct Elimination {
    RobotIdentity victim;
    RobotIdentity winner;
};

// Event 9 uses the same five target codes as the selection report.
enum class DartHitTarget { Outpost = 1, BaseFixed, BaseRandomFixed, BaseRandomMoving, BaseEndMoving };

struct DartHit {
    Team team;
    DartHitTarget target;
};

struct EventData {
    std::optional<std::int32_t> event_id;
    std::optional<std::string> param;

    std::optional<Elimination> elimination() const;

    std::optional<AssemblyResult> assemblyResult() const
    {
        if (event_id != 15 || !param || param->size() != 1) return std::nullopt;
        const char code = param->front();
        if (code < '0' || code > '8') return std::nullopt;
        return static_cast<AssemblyResult>(code - '0');
    }

    std::optional<Team> destroyedOutpostTeam() const
    {
        if (event_id == 2) {
            if (param == "11") return Team::Red;
            if (param == "111") return Team::Blue;
        }
        return std::nullopt;
    }

    std::optional<DartHit> dartHit() const
    {
        if (event_id != 9 || !param || param->size() != 3) return std::nullopt;
        const auto &fields = *param;
        if ((fields[0] != '1' && fields[0] != '2') || fields[1] != ','
            || fields[2] < '1' || fields[2] > '5') return std::nullopt;
        return DartHit{fields[0] == '1' ? Team::Red : Team::Blue,
                       static_cast<DartHitTarget>(fields[2] - '0')};
    }

    bool isOpponentDartGateOpened() const
    {
        return event_id == 10 && (!param || param->empty());
    }

    bool isOwnBaseAttacked() const
    {
        return event_id == 11 && (!param || param->empty());
    }

    bool isOpponentOutpostStop() const
    {
        return event_id == 12 && (!param || param->empty());
    }

    bool isHeavyBufferEntry() const
    {
        return event_id == 14 && (!param || param->empty());
    }

    bool isOpponentBaseArmorOpen() const
    {
        return event_id == 13 && (!param || param->empty());
    }

    bool isModularLauncherInstalled() const
    {
        return event_id == 16 && (!param || param->empty());
    }

    std::optional<LargeRuneResult> largeRuneResult() const;

    std::optional<RuneSize> activatedRune() const
    {
        if (event_id == 4) {
            if (param == "1") return RuneSize::Small;
            if (param == "2") return RuneSize::Large;
        }
        return std::nullopt;
    }

    bool isOutpostChange() const { return event_id == 5 || event_id == 6; }
    bool isBaseChange() const { return event_id == 7 || event_id == 8; }
    std::optional<PositionControl> positionControl() const
    {
        if (!param || param->size() != 1) return std::nullopt;
        if (isOutpostChange()) {
            switch (param->front()) {
            case '1': return PositionControl::RedTemporary;
            case '2': return PositionControl::RedFull;
            case '3': return PositionControl::BlueTemporary;
            case '4': return PositionControl::BlueFull;
            }
        } else if (isBaseChange()) {
            switch (param->front()) {
            case '1': return event_id == 7 ? PositionControl::RedFull : PositionControl::BlueFull;
            case '2': return event_id == 7 ? PositionControl::BlueTemporary : PositionControl::RedTemporary;
            }
        }
        return std::nullopt;
    }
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

// Relative slots; blue IDs = red IDs + 100. Health includes both teams.
inline constexpr std::array<int, 8> healthSlots{1, 3, 4, 7, 101, 103, 104, 107};
// P-002 uses the allied half of the RM27 health roster.
inline constexpr std::array<int, 4> bulletSlots{healthSlots[0], healthSlots[1], healthSlots[2], healthSlots[3]};

inline std::array<int, 8> healthRobotIds(bool bluePerspective)
{
    return bluePerspective ? std::array<int, 8>{101, 103, 104, 107, 1, 3, 4, 7} : healthSlots;
}

inline auto bulletRobotIds(bool bluePerspective)
{
    auto ids = bulletSlots;
    if (bluePerspective) {
        for (auto &id : ids) id += 100;
    }
    return ids;
}

} // namespace rm27::domain
