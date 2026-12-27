#include "BasicCodec.h"
#include "domain/SentryIntervention.h"
#include "rm27_base.pb.h"

#include <google/protobuf/descriptor.h>
#include <google/protobuf/io/coded_stream.h>
#include <google/protobuf/unknown_field_set.h>
#include <google/protobuf/wire_format_lite.h>
#include <QByteArrayView>
#include <QJsonDocument>
#include <QJsonObject>
#include <algorithm>
#include <initializer_list>
#include <array>
#include <cmath>
#include <limits>
#include <type_traits>
#include <vector>

namespace rm27::protocol {
namespace {
constexpr auto maxLocalPayloadBytes = 1024 * 1024; // Memory guard, not an official packet size.

constexpr std::array<TopicContract, 20> contracts{{
    {"GameStatus", 5, 1}, {"GlobalUnitStatus", 1, 1},
    {"GlobalLogisticsStatus", 1, 1}, {"RobotStaticStatus", 1, 1},
    {"RobotDynamicStatus", 10, 1}, {"RobotModuleStatus", 1, 1}, {"RobotInjuryStat", 1, 1},
    {"RobotRespawnStatus", 1, 1}, {"GlobalSpecialMechanism", 1, 1}, {"Event", 0, 1},
    {"RobotPosition", 1, 1},
    {"Buff", 1, 1}, // On acquisition and then at 1 Hz.
    {"PenaltyInfo", 0, 1},
    {"CustomByteBlock", 50, 1},
    {"RuneStatusSync", 1, 1},
    {"TechCoreMotionStateSync", 1, 1},
    {"RobotPerformanceSelectionSync", 1, 1}, {"SentryStatusSync", 1, 1}, {"SentryCtrlResult", 0, 1},
    {"DartSelectTargetStatusSync", 1, 1}
}};

domain::GameData fromWire(const wire::GameStatus &source)
{
    domain::GameData result;
    if (source.has_current_round()) result.current_round = source.current_round();
    if (source.has_total_rounds()) result.total_rounds = source.total_rounds();
    if (source.has_red_score()) result.red_score = source.red_score();
    if (source.has_blue_score()) result.blue_score = source.blue_score();
    if (source.has_current_stage()) result.current_stage = source.current_stage();
    if (source.has_stage_countdown_sec()) result.stage_countdown_sec = source.stage_countdown_sec();
    if (source.has_stage_elapsed_sec()) result.stage_elapsed_sec = source.stage_elapsed_sec();
    if (source.has_is_paused()) result.is_paused = source.is_paused();
    if (source.has_game_result()) result.game_result = source.game_result();
    if (source.has_end_reason()) result.end_reason = source.end_reason();
    return result;
}

wire::GameStatus toWire(const domain::GameData &source)
{
    wire::GameStatus result;
    if (source.current_round) result.set_current_round(*source.current_round);
    if (source.total_rounds) result.set_total_rounds(*source.total_rounds);
    if (source.red_score) result.set_red_score(*source.red_score);
    if (source.blue_score) result.set_blue_score(*source.blue_score);
    if (source.current_stage) result.set_current_stage(*source.current_stage);
    if (source.stage_countdown_sec) result.set_stage_countdown_sec(*source.stage_countdown_sec);
    if (source.stage_elapsed_sec) result.set_stage_elapsed_sec(*source.stage_elapsed_sec);
    if (source.is_paused) result.set_is_paused(*source.is_paused);
    if (source.game_result) result.set_game_result(*source.game_result);
    if (source.end_reason) result.set_end_reason(*source.end_reason);
    return result;
}

domain::GlobalUnitData fromWire(const wire::GlobalUnitStatus &source)
{
    domain::GlobalUnitData result;
    if (source.has_base_health()) result.base_health = source.base_health();
    if (source.has_base_status()) result.base_status = source.base_status();
    if (source.has_base_shield()) result.base_shield = source.base_shield();
    if (source.has_outpost_r_health()) result.outpost_R_health = source.outpost_r_health();
    if (source.has_outpost_r_status()) result.outpost_R_status = source.outpost_r_status();
    if (source.has_enemy_base_health()) result.enemy_base_health = source.enemy_base_health();
    if (source.has_enemy_base_status()) result.enemy_base_status = source.enemy_base_status();
    if (source.has_enemy_base_shield()) result.enemy_base_shield = source.enemy_base_shield();
    if (source.has_outpost_b_health()) result.outpost_B_health = source.outpost_b_health();
    if (source.has_outpost_b_status()) result.outpost_B_status = source.outpost_b_status();
    if (source.has_total_damage_ally()) result.total_damage_ally = source.total_damage_ally();
    if (source.has_total_damage_enemy()) result.total_damage_enemy = source.total_damage_enemy();
    if (source.has_total_cp_ally()) result.total_CP_ally = source.total_cp_ally();
    if (source.has_total_cp_enemy()) result.total_CP_enemy = source.total_cp_enemy();
    result.robot_health.assign(source.robot_health().begin(), source.robot_health().end());
    result.robot_bullets.assign(source.robot_bullets().begin(), source.robot_bullets().end());
    return result;
}

wire::GlobalUnitStatus toWire(const domain::GlobalUnitData &source)
{
    wire::GlobalUnitStatus result;
    if (source.base_health) result.set_base_health(*source.base_health);
    if (source.base_status) result.set_base_status(*source.base_status);
    if (source.base_shield) result.set_base_shield(*source.base_shield);
    if (source.outpost_R_health) result.set_outpost_r_health(*source.outpost_R_health);
    if (source.outpost_R_status) result.set_outpost_r_status(*source.outpost_R_status);
    if (source.enemy_base_health) result.set_enemy_base_health(*source.enemy_base_health);
    if (source.enemy_base_status) result.set_enemy_base_status(*source.enemy_base_status);
    if (source.enemy_base_shield) result.set_enemy_base_shield(*source.enemy_base_shield);
    if (source.outpost_B_health) result.set_outpost_b_health(*source.outpost_B_health);
    if (source.outpost_B_status) result.set_outpost_b_status(*source.outpost_B_status);
    if (source.total_damage_ally) result.set_total_damage_ally(*source.total_damage_ally);
    if (source.total_damage_enemy) result.set_total_damage_enemy(*source.total_damage_enemy);
    if (source.total_CP_ally) result.set_total_cp_ally(*source.total_CP_ally);
    if (source.total_CP_enemy) result.set_total_cp_enemy(*source.total_CP_enemy);
    for (auto value : source.robot_health) result.add_robot_health(value);
    for (auto value : source.robot_bullets) result.add_robot_bullets(value);
    return result;
}

domain::LogisticsData fromWire(const wire::GlobalLogisticsStatus &source)
{
    domain::LogisticsData result;
    if (source.has_remaining_economy()) result.remaining_economy = source.remaining_economy();
    if (source.has_total_economy_obtained()) result.total_economy_obtained = source.total_economy_obtained();
    if (source.has_tech_level()) result.tech_level = source.tech_level();
    if (source.has_encryption_level()) result.encryption_level = source.encryption_level();
    return result;
}

wire::GlobalLogisticsStatus toWire(const domain::LogisticsData &source)
{
    wire::GlobalLogisticsStatus result;
    if (source.remaining_economy) result.set_remaining_economy(*source.remaining_economy);
    if (source.total_economy_obtained) result.set_total_economy_obtained(*source.total_economy_obtained);
    if (source.tech_level) result.set_tech_level(*source.tech_level);
    if (source.encryption_level) result.set_encryption_level(*source.encryption_level);
    return result;
}

domain::GlobalSpecialMechanismData fromWire(const wire::GlobalSpecialMechanism &source)
{
    domain::GlobalSpecialMechanismData result;
    result.timers.reserve(source.mechanism_id_size());
    for (int i = 0; i < source.mechanism_id_size(); ++i)
        result.timers.push_back({source.mechanism_id(i), source.mechanism_time_sec(i)});
    return result;
}

wire::GlobalSpecialMechanism toWire(const domain::GlobalSpecialMechanismData &source)
{
    wire::GlobalSpecialMechanism result;
    for (const auto &timer : source.timers) {
        result.add_mechanism_id(timer.id);
        result.add_mechanism_time_sec(timer.seconds);
    }
    return result;
}

domain::EventData fromWire(const wire::Event &source)
{
    domain::EventData result;
    if (source.has_event_id()) result.event_id = source.event_id();
    if (source.has_param()) result.param = source.param();
    return result;
}

wire::Event toWire(const domain::EventData &source)
{
    wire::Event result;
    if (source.event_id) result.set_event_id(*source.event_id);
    if (source.param) result.set_param(*source.param);
    return result;
}

domain::RobotStaticData fromWire(const wire::RobotStaticStatus &source)
{
    domain::RobotStaticData result;
    if (source.has_connection_state()) result.connection_state = source.connection_state();
    if (source.has_field_state()) result.field_state = source.field_state();
    if (source.has_alive_state()) result.alive_state = source.alive_state();
    if (source.has_robot_id()) result.robot_id = source.robot_id();
    if (source.has_robot_type()) result.robot_type = source.robot_type();
    if (source.has_performance_system_shooter()) result.performance_system_shooter = source.performance_system_shooter();
    if (source.has_performance_system_chassis()) result.performance_system_chassis = source.performance_system_chassis();
    if (source.has_level()) result.level = source.level();
    if (source.has_max_health()) result.max_health = source.max_health();
    if (source.has_max_heat()) result.max_heat = source.max_heat();
    if (source.has_heat_cooldown_rate()) result.heat_cooldown_rate = source.heat_cooldown_rate();
    if (source.has_max_power()) result.max_power = source.max_power();
    if (source.has_max_buffer_energy()) result.max_buffer_energy = source.max_buffer_energy();
    if (source.has_max_chassis_energy()) result.max_chassis_energy = source.max_chassis_energy();
    return result;
}

wire::RobotStaticStatus toWire(const domain::RobotStaticData &source)
{
    wire::RobotStaticStatus result;
    if (source.connection_state) result.set_connection_state(*source.connection_state);
    if (source.field_state) result.set_field_state(*source.field_state);
    if (source.alive_state) result.set_alive_state(*source.alive_state);
    if (source.robot_id) result.set_robot_id(*source.robot_id);
    if (source.robot_type) result.set_robot_type(*source.robot_type);
    if (source.performance_system_shooter) result.set_performance_system_shooter(*source.performance_system_shooter);
    if (source.performance_system_chassis) result.set_performance_system_chassis(*source.performance_system_chassis);
    if (source.level) result.set_level(*source.level);
    if (source.max_health) result.set_max_health(*source.max_health);
    if (source.max_heat) result.set_max_heat(*source.max_heat);
    if (source.heat_cooldown_rate) result.set_heat_cooldown_rate(*source.heat_cooldown_rate);
    if (source.max_power) result.set_max_power(*source.max_power);
    if (source.max_buffer_energy) result.set_max_buffer_energy(*source.max_buffer_energy);
    if (source.max_chassis_energy) result.set_max_chassis_energy(*source.max_chassis_energy);
    return result;
}

domain::RobotDynamicData fromWire(const wire::RobotDynamicStatus &source)
{
    domain::RobotDynamicData result;
    if (source.has_current_health()) result.current_health = source.current_health();
    if (source.has_current_heat()) result.current_heat = source.current_heat();
    if (source.has_last_projectile_fire_rate()) result.last_projectile_fire_rate = source.last_projectile_fire_rate();
    if (source.has_reserved()) result.reserved = source.reserved();
    if (source.has_current_buffer_energy()) result.current_buffer_energy = source.current_buffer_energy();
    if (source.has_current_experience()) result.current_experience = source.current_experience();
    if (source.has_experience_for_upgrade()) result.experience_for_upgrade = source.experience_for_upgrade();
    if (source.has_total_projectiles_fired()) result.total_projectiles_fired = source.total_projectiles_fired();
    if (source.has_remaining_ammo()) result.remaining_ammo = source.remaining_ammo();
    if (source.has_is_out_of_combat()) result.is_out_of_combat = source.is_out_of_combat();
    if (source.has_out_of_combat_countdown()) result.out_of_combat_countdown = source.out_of_combat_countdown();
    if (source.has_can_remote_heal()) result.can_remote_heal = source.can_remote_heal();
    if (source.has_can_remote_ammo()) result.can_remote_ammo = source.can_remote_ammo();
    return result;
}

wire::RobotDynamicStatus toWire(const domain::RobotDynamicData &source)
{
    wire::RobotDynamicStatus result;
    if (source.current_health) result.set_current_health(*source.current_health);
    if (source.current_heat) result.set_current_heat(*source.current_heat);
    if (source.last_projectile_fire_rate) result.set_last_projectile_fire_rate(*source.last_projectile_fire_rate);
    if (source.reserved) result.set_reserved(*source.reserved);
    if (source.current_buffer_energy) result.set_current_buffer_energy(*source.current_buffer_energy);
    if (source.current_experience) result.set_current_experience(*source.current_experience);
    if (source.experience_for_upgrade) result.set_experience_for_upgrade(*source.experience_for_upgrade);
    if (source.total_projectiles_fired) result.set_total_projectiles_fired(*source.total_projectiles_fired);
    if (source.remaining_ammo) result.set_remaining_ammo(*source.remaining_ammo);
    if (source.is_out_of_combat) result.set_is_out_of_combat(*source.is_out_of_combat);
    if (source.out_of_combat_countdown) result.set_out_of_combat_countdown(*source.out_of_combat_countdown);
    if (source.can_remote_heal) result.set_can_remote_heal(*source.can_remote_heal);
    if (source.can_remote_ammo) result.set_can_remote_ammo(*source.can_remote_ammo);
    return result;
}

domain::RobotModuleData fromWire(const wire::RobotModuleStatus &source)
{
    domain::RobotModuleData result;
    if (source.has_power_manager()) result.power_manager = source.power_manager();
    if (source.has_rfid()) result.rfid = source.rfid();
    if (source.has_light_strip()) result.light_strip = source.light_strip();
    if (source.has_small_shooter()) result.small_shooter = source.small_shooter();
    if (source.has_big_shooter()) result.big_shooter = source.big_shooter();
    if (source.has_uwb()) result.uwb = source.uwb();
    if (source.has_armor()) result.armor = source.armor();
    if (source.has_video_transmission()) result.video_transmission = source.video_transmission();
    if (source.has_capacitor()) result.capacitor = source.capacitor();
    if (source.has_main_controller()) result.main_controller = source.main_controller();
    if (source.has_modular_42mm()) result.modular_42mm = source.modular_42mm();
    return result;
}

wire::RobotModuleStatus toWire(const domain::RobotModuleData &source)
{
    wire::RobotModuleStatus result;
    if (source.power_manager) result.set_power_manager(*source.power_manager);
    if (source.rfid) result.set_rfid(*source.rfid);
    if (source.light_strip) result.set_light_strip(*source.light_strip);
    if (source.small_shooter) result.set_small_shooter(*source.small_shooter);
    if (source.big_shooter) result.set_big_shooter(*source.big_shooter);
    if (source.uwb) result.set_uwb(*source.uwb);
    if (source.armor) result.set_armor(*source.armor);
    if (source.video_transmission) result.set_video_transmission(*source.video_transmission);
    if (source.capacitor) result.set_capacitor(*source.capacitor);
    if (source.main_controller) result.set_main_controller(*source.main_controller);
    if (source.modular_42mm) result.set_modular_42mm(*source.modular_42mm);
    return result;
}

domain::RobotInjuryData fromWire(const wire::RobotInjuryStat &source)
{
    domain::RobotInjuryData result;
    if (source.has_total_damage()) result.total_damage = source.total_damage();
    if (source.has_collision_damage()) result.collision_damage = source.collision_damage();
    if (source.has_small_projectile_damage()) result.small_projectile_damage = source.small_projectile_damage();
    if (source.has_large_projectile_damage()) result.large_projectile_damage = source.large_projectile_damage();
    if (source.has_dart_splash_damage()) result.dart_splash_damage = source.dart_splash_damage();
    if (source.has_module_offline_damage()) result.module_offline_damage = source.module_offline_damage();
    if (source.has_offline_damage()) result.offline_damage = source.offline_damage();
    if (source.has_penalty_damage()) result.penalty_damage = source.penalty_damage();
    if (source.has_server_kill_damage()) result.server_kill_damage = source.server_kill_damage();
    if (source.has_killer_id()) result.killer_id = source.killer_id();
    return result;
}

wire::RobotInjuryStat toWire(const domain::RobotInjuryData &source)
{
    wire::RobotInjuryStat result;
    if (source.total_damage) result.set_total_damage(*source.total_damage);
    if (source.collision_damage) result.set_collision_damage(*source.collision_damage);
    if (source.small_projectile_damage) result.set_small_projectile_damage(*source.small_projectile_damage);
    if (source.large_projectile_damage) result.set_large_projectile_damage(*source.large_projectile_damage);
    if (source.dart_splash_damage) result.set_dart_splash_damage(*source.dart_splash_damage);
    if (source.module_offline_damage) result.set_module_offline_damage(*source.module_offline_damage);
    if (source.offline_damage) result.set_offline_damage(*source.offline_damage);
    if (source.penalty_damage) result.set_penalty_damage(*source.penalty_damage);
    if (source.server_kill_damage) result.set_server_kill_damage(*source.server_kill_damage);
    if (source.killer_id) result.set_killer_id(*source.killer_id);
    return result;
}

domain::RobotRespawnData fromWire(const wire::RobotRespawnStatus &source)
{
    domain::RobotRespawnData result;
    if (source.has_is_pending_respawn()) result.is_pending_respawn = source.is_pending_respawn();
    if (source.has_total_respawn_progress()) result.total_respawn_progress = source.total_respawn_progress();
    if (source.has_current_respawn_progress()) result.current_respawn_progress = source.current_respawn_progress();
    if (source.has_can_free_respawn()) result.can_free_respawn = source.can_free_respawn();
    if (source.has_gold_cost_for_respawn()) result.gold_cost_for_respawn = source.gold_cost_for_respawn();
    if (source.has_can_pay_for_respawn()) result.can_pay_for_respawn = source.can_pay_for_respawn();
    return result;
}

wire::RobotRespawnStatus toWire(const domain::RobotRespawnData &source)
{
    wire::RobotRespawnStatus result;
    if (source.is_pending_respawn) result.set_is_pending_respawn(*source.is_pending_respawn);
    if (source.total_respawn_progress) result.set_total_respawn_progress(*source.total_respawn_progress);
    if (source.current_respawn_progress) result.set_current_respawn_progress(*source.current_respawn_progress);
    if (source.can_free_respawn) result.set_can_free_respawn(*source.can_free_respawn);
    if (source.gold_cost_for_respawn) result.set_gold_cost_for_respawn(*source.gold_cost_for_respawn);
    if (source.can_pay_for_respawn) result.set_can_pay_for_respawn(*source.can_pay_for_respawn);
    return result;
}

domain::TechCoreMotionStateSync fromWire(const wire::TechCoreMotionStateSync &source)
{
    domain::TechCoreMotionStateSync result;
    if (source.has_maximum_difficulty_level()) result.maximum_difficulty_level = source.maximum_difficulty_level();
    if (source.has_basic_state()) result.basic_state = source.basic_state();
    if (source.has_putin_state()) result.putin_state = source.putin_state();
    if (source.has_move_state()) result.move_state = source.move_state();
    if (source.has_rotate_state()) result.rotate_state = source.rotate_state();
    if (source.has_enemy_core_status()) result.enemy_core_status = source.enemy_core_status();
    if (source.has_remain_time_all()) result.remain_time_all = source.remain_time_all();
    if (source.has_remain_time_step()) result.remain_time_step = source.remain_time_step();
    return result;
}

wire::TechCoreMotionStateSync toWire(const domain::TechCoreMotionStateSync &source)
{
    wire::TechCoreMotionStateSync result;
    if (source.maximum_difficulty_level) result.set_maximum_difficulty_level(*source.maximum_difficulty_level);
    if (source.basic_state) result.set_basic_state(*source.basic_state);
    if (source.putin_state) result.set_putin_state(*source.putin_state);
    if (source.move_state) result.set_move_state(*source.move_state);
    if (source.rotate_state) result.set_rotate_state(*source.rotate_state);
    if (source.enemy_core_status) result.set_enemy_core_status(*source.enemy_core_status);
    if (source.remain_time_all) result.set_remain_time_all(*source.remain_time_all);
    if (source.remain_time_step) result.set_remain_time_step(*source.remain_time_step);
    return result;
}

// §§2.2.23–24 share fields. The topic and message type determine the direction.
template<class Target, class Source>
Target performanceFields(const Source &source)
{
    Target result;
    if (source.has_shooter()) result.shooter = source.shooter();
    if (source.has_chassis()) result.chassis = source.chassis();
    if (source.has_sentry_control()) result.sentry_control = source.sentry_control();
    return result;
}

template<class Target, class Source>
Target performanceWire(const Source &source)
{
    Target result;
    if (source.shooter) result.set_shooter(*source.shooter);
    if (source.chassis) result.set_chassis(*source.chassis);
    if (source.sentry_control) result.set_sentry_control(*source.sentry_control);
    return result;
}

domain::RobotPerformanceSelectionSync fromWire(const wire::RobotPerformanceSelectionSync &source)
{
    return performanceFields<domain::RobotPerformanceSelectionSync>(source);
}

wire::RobotPerformanceSelectionSync toWire(const domain::RobotPerformanceSelectionSync &source)
{
    return performanceWire<wire::RobotPerformanceSelectionSync>(source);
}

domain::RobotPosition fromWire(const wire::RobotPosition &wirePosition)
{
    domain::RobotPosition position;
    if (wirePosition.has_x()) position.x = wirePosition.x();
    if (wirePosition.has_y()) position.y = wirePosition.y();
    if (wirePosition.has_z()) position.z = wirePosition.z();
    if (wirePosition.has_yaw()) position.yaw = wirePosition.yaw();
    if (wirePosition.has_robot_id()) position.robot_id = wirePosition.robot_id();
    return position;
}

wire::RobotPosition toWire(const domain::RobotPosition &position)
{
    wire::RobotPosition report;
    if (position.x) report.set_x(*position.x);
    if (position.y) report.set_y(*position.y);
    if (position.z) report.set_z(*position.z);
    if (position.yaw) report.set_yaw(*position.yaw);
    if (position.robot_id) report.set_robot_id(*position.robot_id);
    return report;
}

domain::Buff fromWire(const wire::Buff &message)
{
    domain::Buff buff;
    if (message.has_robot_id()) buff.robot_id = message.robot_id();
    if (message.has_buff_type()) buff.buff_type = message.buff_type();
    if (message.has_buff_level()) buff.buff_level = message.buff_level();
    if (message.has_buff_max_time()) buff.buff_max_time = message.buff_max_time();
    if (message.has_buff_left_time()) buff.buff_left_time = message.buff_left_time();
    return buff;
}

wire::Buff toWire(const domain::Buff &buff)
{
    wire::Buff message;
    if (buff.robot_id) message.set_robot_id(*buff.robot_id);
    if (buff.buff_type) message.set_buff_type(*buff.buff_type);
    if (buff.buff_level) message.set_buff_level(*buff.buff_level);
    if (buff.buff_max_time) message.set_buff_max_time(*buff.buff_max_time);
    if (buff.buff_left_time) message.set_buff_left_time(*buff.buff_left_time);
    return message;
}

domain::PenaltyInfo fromWire(const wire::PenaltyInfo &message)
{
    domain::PenaltyInfo notice;
    if (message.has_penalty_type()) notice.penalty_type = message.penalty_type();
    if (message.has_penalty_effect_sec()) notice.penalty_effect_sec = message.penalty_effect_sec();
    if (message.has_total_penalty_num()) notice.total_penalty_num = message.total_penalty_num();
    return notice;
}

wire::PenaltyInfo toWire(const domain::PenaltyInfo &notice)
{
    wire::PenaltyInfo message;
    if (notice.penalty_type) message.set_penalty_type(*notice.penalty_type);
    if (notice.penalty_effect_sec) message.set_penalty_effect_sec(*notice.penalty_effect_sec);
    if (notice.total_penalty_num) message.set_total_penalty_num(*notice.total_penalty_num);
    return message;
}

domain::CustomByteBlock fromWire(const wire::CustomByteBlock &message)
{
    domain::CustomByteBlock block;
    if (message.has_data()) block.data = message.data();
    return block;
}

wire::CustomByteBlock toWire(const domain::CustomByteBlock &block)
{
    wire::CustomByteBlock message;
    if (block.data) message.set_data(*block.data);
    return message;
}

domain::SentryStatusSync fromWire(const wire::SentryStatusSync &source)
{
    domain::SentryStatusSync result;
    if (source.has_posture_id()) result.posture_id = source.posture_id();
    if (source.has_is_weakened()) result.is_weakened = source.is_weakened();
    if (source.has_is_powered()) result.is_powered = source.is_powered();
    return result;
}

wire::SentryStatusSync toWire(const domain::SentryStatusSync &source)
{
    wire::SentryStatusSync result;
    if (source.posture_id) result.set_posture_id(*source.posture_id);
    if (source.is_weakened) result.set_is_weakened(*source.is_weakened);
    if (source.is_powered) result.set_is_powered(*source.is_powered);
    return result;
}

domain::DartSelectTargetStatusSync fromWire(const wire::DartSelectTargetStatusSync &source)
{
    domain::DartSelectTargetStatusSync result;
    if (source.has_target_id()) result.target_id = source.target_id();
    if (source.has_open()) result.open = source.open();
    return result;
}

wire::DartSelectTargetStatusSync toWire(const domain::DartSelectTargetStatusSync &source)
{
    wire::DartSelectTargetStatusSync result;
    if (source.target_id) result.set_target_id(*source.target_id);
    if (source.open) result.set_open(*source.open);
    return result;
}

domain::SentryCtrlResult fromWire(const wire::SentryCtrlResult &source)
{
    domain::SentryCtrlResult result;
    if (source.has_command_id()) result.command_id = source.command_id();
    if (source.has_result_code()) result.result_code = source.result_code();
    return result;
}

wire::SentryCtrlResult toWire(const domain::SentryCtrlResult &source)
{
    wire::SentryCtrlResult result;
    if (source.command_id) result.set_command_id(*source.command_id);
    if (source.result_code) result.set_result_code(*source.result_code);
    return result;
}

domain::RuneStatusSync fromWire(const wire::RuneStatusSync &source)
{
    domain::RuneStatusSync result;
    if (source.has_rune_status()) result.rune_status = source.rune_status();
    if (source.has_activated_arms()) result.activated_arms = source.activated_arms();
    if (source.has_average_rings()) result.average_rings = source.average_rings();
    return result;
}

wire::RuneStatusSync toWire(const domain::RuneStatusSync &source)
{
    wire::RuneStatusSync result;
    if (source.rune_status) result.set_rune_status(*source.rune_status);
    if (source.activated_arms) result.set_activated_arms(*source.activated_arms);
    if (source.average_rings) result.set_average_rings(*source.average_rings);
    return result;
}

QString validateEvent(const domain::EventData &value)
{
    QString reason;
    if (!value.event_id)
        reason = QStringLiteral("缺少事件编号 event_id");
    else if (value.event_id == 1) {
        if (!value.elimination())
            reason = QStringLiteral("淘汰事件参数应依次提供被淘汰方和淘汰方的两个机器人编号，用英文逗号分隔");
    } else if (value.event_id == 2) {
        if (!value.param)
            reason = QStringLiteral("前哨站被摧毁事件缺少 param");
        else if (!value.destroyedOutpostTeam())
            reason = QStringLiteral("前哨站被摧毁事件 param 应为字符串 11 或 111");
    } else if (value.event_id == 3) {
        if (!value.largeRuneResult())
            reason = QStringLiteral("大能量机关成功激活结果 param 应为灯臂数（5–10 的整数）,平均环数（1–10 的数值）");
    } else if (value.event_id == 4) {
        if (!value.param)
            reason = QStringLiteral("能量机关激活事件缺少 param");
        else if (!value.activatedRune())
            reason = QStringLiteral("能量机关激活事件 param 应为字符串 1 或 2");
    } else if (value.isOutpostChange()) {
        if (!value.param)
            reason = QStringLiteral("前哨阵地事件缺少 param");
        else if (!value.positionControl())
            reason = QStringLiteral("前哨阵地事件 param 应为字符串 1、2、3 或 4");
    } else if (value.isBaseChange()) {
        if (!value.param)
            reason = QStringLiteral("基地阵地事件缺少 param");
        else if (!value.positionControl())
            reason = QStringLiteral("基地阵地事件 param 应为字符串 1 或 2");
    } else if (value.event_id == 9 && !value.dartHit()) {
        reason = QStringLiteral("飞镖命中须按命中方（1 或 2）、目标（1 至 5）用英文逗号分隔");
    } else if (value.event_id == 10 && !value.isOpponentDartGateOpened()) {
        reason = QStringLiteral("对方飞镖开闸不应携带参数");
    } else if (value.event_id == 11 && !value.isOwnBaseAttacked()) {
        reason = QStringLiteral("基地受击通知不应携带参数");
    } else if (value.event_id == 12 && !value.isOpponentOutpostStop()) {
        reason = QStringLiteral("对方前哨站停转事件应无参数");
    } else if (value.event_id == 13 && !value.isOpponentBaseArmorOpen()) {
        reason = QStringLiteral("对方基地护甲展开事件应无参数");
    } else if (value.event_id == 14 && !value.isHeavyBufferEntry()) {
        reason = QStringLiteral("重装进入强制退出缓冲期事件未定义非空参数，本轮不解释该值");
    } else if (value.event_id == 15) {
        if (!value.param)
            reason = QStringLiteral("装配结果事件缺少 param");
        else if (!value.assemblyResult())
            reason = QStringLiteral("装配结果事件 param 应为字符串 0 至 8 中的一个数字");
    } else if (value.event_id == 16 && !value.isModularLauncherInstalled()) {
        reason = QStringLiteral("重装安装 42 mm 模块事件未定义非空参数");
    }
    if (reason.isEmpty()) return {};

    // Quote received text so even an empty string or a line break is unambiguous.
    QJsonObject fields;
    if (value.event_id) fields.insert(QStringLiteral("event_id"), *value.event_id);
    if (value.param) {
        const auto &param = *value.param;
        constexpr std::size_t previewLimit = 96;
        if (param.size() <= previewLimit) {
            fields.insert(QStringLiteral("param"), QString::fromStdString(param));
        } else {
            auto length = previewLimit;
            // Stop before a partial UTF-8 character at the display boundary.
            while (length && (static_cast<unsigned char>(param[length]) & 0xc0u) == 0x80u) --length;
            fields.insert(QStringLiteral("param（已截断）"), QString::fromUtf8(param.data(), qsizetype(length)));
            fields.insert(QStringLiteral("原参数字节数"), qint64(param.size()));
        }
    }
    return reason + QStringLiteral("，收到 ")
           + QString::fromUtf8(QJsonDocument(fields).toJson(QJsonDocument::Compact));
}

QString validate(const domain::BasicMessage &message)
{
    return std::visit([](const auto &value) -> QString {
        using T = std::decay_t<decltype(value)>;
        if constexpr (std::is_same_v<T, domain::GlobalUnitData>) {
            if (!value.robot_health.empty() && value.robot_health.size() != 8)
                return QStringLiteral("robot_health 必须为空或为协议规定的 8 项。");
            if (!value.robot_bullets.empty() && value.robot_bullets.size() != domain::bulletSlots.size())
                return QStringLiteral("robot_bullets 必须为空或为 P-002 规定的己方四项。");
        } else if constexpr (std::is_same_v<T, domain::PenaltyInfo>) {
            if (value.penalty_type.value_or(0) < 1 || *value.penalty_type > 6)
                return QStringLiteral("PenaltyInfo 判罚类型须为 1 至 6。");
        } else if constexpr (std::is_same_v<T, domain::CustomByteBlock>) {
            if (value.data && value.data->size() > domain::CustomByteBlock::maxDataBytes)
                return QStringLiteral("CustomByteBlock.data 不得超过 300 字节。");
        } else if constexpr (std::is_same_v<T, domain::EventData>) {
            return validateEvent(value);
        } else if constexpr (std::is_same_v<T, domain::RobotStaticData>) {
            if (value.heat_cooldown_rate && !std::isfinite(*value.heat_cooldown_rate))
                return QStringLiteral("heat_cooldown_rate 不是有限数值。");
        } else if constexpr (std::is_same_v<T, domain::RobotDynamicData>) {
            if ((value.current_heat && !std::isfinite(*value.current_heat))
                || (value.last_projectile_fire_rate && !std::isfinite(*value.last_projectile_fire_rate)))
                return QStringLiteral("机器人热量或射速不是有限数值。");
        } else if constexpr (std::is_same_v<T, domain::RobotPosition>) {
            if (!value.hasFiniteValues()) return QStringLiteral("RobotPosition 坐标和朝向须为有限数值。");
        } else if constexpr (std::is_same_v<T, domain::RuneStatusSync>) {
            // The wire has no small/large discriminator. Leave applicability
            // to the reader. Do not silently change an unusual report to zero.
            if (value.average_rings && !std::isfinite(*value.average_rings))
                return QStringLiteral("RuneStatusSync.average_rings 必须为有限数值。");
        } else if constexpr (std::is_same_v<T, domain::RobotModuleData>) {
            for (const auto field : {value.power_manager, value.rfid, value.light_strip,
                    value.small_shooter, value.big_shooter, value.uwb, value.armor,
                    value.video_transmission, value.capacitor, value.main_controller}) {
                if (field && *field > 2)
                    return QStringLiteral("模块状态必须为 0、1 或 2。");
            }
            if (value.modular_42mm && *value.modular_42mm > 1)
                return QStringLiteral("42mm 安装权限必须为 0 或 1。");
        }
        return {};
    }, message);
}

QString mapClickCmdLengthError()
{
    return QStringLiteral("MapClickCmd.robot_id 必须为 %1 字节。").arg(domain::MapClickCmd::recipientBytes);
}

QString customControlLengthError()
{
    return QStringLiteral("CustomControl.data 不得超过 %1 字节。").arg(customControlMaxDataBytes);
}

bool fitsVarintField(std::uint64_t value, google::protobuf::FieldDescriptor::Type type)
{
    using Field = google::protobuf::FieldDescriptor;
    switch (type) {
    case Field::TYPE_UINT32: return value <= std::numeric_limits<std::uint32_t>::max();
    case Field::TYPE_UINT64: return true;
    case Field::TYPE_INT32:
        // Negative int32 values are sign extended on the wire.
        return value <= std::numeric_limits<std::int32_t>::max()
            || value >= static_cast<std::uint64_t>(std::numeric_limits<std::int32_t>::min());
    case Field::TYPE_BOOL: return value <= 1;
    default: return false;
    }
}

QString validateWireFields(QByteArrayView payload, const google::protobuf::Descriptor &message,
                           int firstField, int lastField, std::initializer_list<int> extras = {})
{
    using google::protobuf::internal::WireFormatLite;
    google::protobuf::io::CodedInputStream input(
        reinterpret_cast<const std::uint8_t *>(payload.constData()), static_cast<int>(payload.size()));
    constexpr auto uint32Max = std::numeric_limits<std::uint32_t>::max();
    const auto malformed = [&] {
        return QStringLiteral("%1 负载不完整或格式错误。").arg(QString::fromStdString(message.name()));
    };
    const auto readLength = [&](int &size) {
        const auto start = input.CurrentPosition();
        return input.ReadVarintSizeAsInt(&size) && input.CurrentPosition() - start <= 5
            && size <= input.BytesUntilLimit();
    };
    const auto readInteger = [&](google::protobuf::FieldDescriptor::Type type) {
        const auto start = input.CurrentPosition();
        std::uint64_t value = 0;
        // The protobuf reader can discard bits past bit 63 in the tenth byte.
        return input.ReadVarint64(&value) && fitsVarintField(value, type)
            && (input.CurrentPosition() - start < 10
                || static_cast<unsigned char>(payload.at(input.CurrentPosition() - 1)) <= 1);
    };
    std::vector<int> groups;
    while (input.CurrentPosition() < payload.size()) {
        const auto tagStart = input.CurrentPosition();
        std::uint64_t rawTag = 0;
        if (!input.ReadVarint64(&rawTag) || rawTag > uint32Max || input.CurrentPosition() - tagStart > 5)
            return malformed();
        const auto tag = static_cast<std::uint32_t>(rawTag);
        const auto field = WireFormatLite::GetTagFieldNumber(tag);
        if (field == 0) return malformed();
        const bool checked = (field >= firstField && field <= lastField)
            || std::find(extras.begin(), extras.end(), field) != extras.end();
        const auto *descriptor = checked && groups.empty() ? message.FindFieldByNumber(field) : nullptr;
        const auto wireType = WireFormatLite::GetTagWireType(tag);
        if (!descriptor) {
            // Unknown values still have to fit their wire type. A group contains
            // nested tags, but a length-delimited extension is opaque.
            if (wireType == WireFormatLite::WIRETYPE_VARINT) {
                if (!readInteger(google::protobuf::FieldDescriptor::TYPE_UINT64)) return malformed();
            } else if (wireType == WireFormatLite::WIRETYPE_LENGTH_DELIMITED) {
                int size = 0;
                if (!readLength(size) || !input.Skip(size)) return malformed();
            } else if (wireType == WireFormatLite::WIRETYPE_START_GROUP) {
                if (!input.IncrementRecursionDepth()) return malformed();
                groups.push_back(field);
            } else if (wireType == WireFormatLite::WIRETYPE_END_GROUP) {
                if (groups.empty() || groups.back() != field) return malformed();
                groups.pop_back();
                input.DecrementRecursionDepth();
            } else if (!WireFormatLite::SkipField(&input, tag)) {
                return malformed();
            }
            continue;
        }
        // Check each occurrence, including values that a later field replaces.
        if (descriptor->type() == google::protobuf::FieldDescriptor::TYPE_BYTES) {
            if (wireType != WireFormatLite::WIRETYPE_LENGTH_DELIMITED)
                return QStringLiteral("%1.%2 应为字节字段。")
                    .arg(QString::fromStdString(message.name()), QString::fromStdString(descriptor->name()));
            int size = 0;
            if (!readLength(size)) return malformed();
            if (&message == wire::MapClickCmd::descriptor() && size != domain::MapClickCmd::recipientBytes)
                return mapClickCmdLengthError();
            if (&message == wire::CustomByteBlock::descriptor() && size > domain::CustomByteBlock::maxDataBytes)
                return QStringLiteral("CustomByteBlock.data 不得超过 300 字节。");
            if (&message == wire::CustomControl::descriptor() && size > customControlMaxDataBytes)
                return customControlLengthError();
            if (!input.Skip(size)) return malformed();
            continue;
        }
        if (descriptor->type() == google::protobuf::FieldDescriptor::TYPE_FLOAT) {
            std::uint32_t bits = 0;
            if (wireType != WireFormatLite::WIRETYPE_FIXED32
                || !input.ReadLittleEndian32(&bits) || !std::isfinite(WireFormatLite::DecodeFloat(bits)))
                return QStringLiteral("%1 第 %2 字段应为有限的 float。")
                    .arg(QString::fromStdString(message.name())).arg(field);
            continue;
        }
        if (descriptor->is_repeated() && wireType == WireFormatLite::WIRETYPE_LENGTH_DELIMITED) {
            // Packed and individual values may be interleaved. A value cannot
            // extend past its packed segment, even when the next segment exists.
            int size = 0;
            if (!readLength(size)) return malformed();
            const auto previous = input.PushLimit(size);
            while (input.BytesUntilLimit() > 0) {
                if (!readInteger(descriptor->type()))
                    return QStringLiteral("%1 中的 %2 含无效整数。")
                        .arg(QString::fromStdString(message.name()), QString::fromStdString(descriptor->name()));
            }
            input.PopLimit(previous);
            continue;
        }
        if (wireType != WireFormatLite::WIRETYPE_VARINT || !readInteger(descriptor->type()))
            return QStringLiteral("%1 第 %2 字段应为有效的 %3。")
                .arg(QString::fromStdString(message.name())).arg(field).arg(QString::fromLatin1(descriptor->type_name()));
    }
    if (!groups.empty()) return malformed();
    return {};
}

template<class Wire>
DecodeResult parse(const QByteArray &payload)
{
    if constexpr (std::is_same_v<Wire, wire::RobotPerformanceSelectionSync>) {
        const auto error = validateWireFields(payload, *Wire::descriptor(),
            Wire::kShooterFieldNumber, Wire::kSentryControlFieldNumber);
        if (!error.isEmpty()) return {std::nullopt, error};
    } else if constexpr (std::is_same_v<Wire, wire::GlobalUnitStatus>) {
        const auto error = validateWireFields(payload, *Wire::descriptor(),
            Wire::kBaseHealthFieldNumber, Wire::kRobotBulletsFieldNumber);
        if (!error.isEmpty()) return {std::nullopt, error};
    } else if constexpr (std::is_same_v<Wire, wire::TechCoreMotionStateSync>) {
        const auto error = validateWireFields(payload, *Wire::descriptor(),
            Wire::kMaximumDifficultyLevelFieldNumber, Wire::kRemainTimeStepFieldNumber);
        if (!error.isEmpty()) return {std::nullopt, error};
    } else if constexpr (std::is_same_v<Wire, wire::RobotPosition>) {
        const auto error = validateWireFields(payload, *Wire::descriptor(),
            Wire::kXFieldNumber, Wire::kRobotIdFieldNumber);
        if (!error.isEmpty()) return {std::nullopt, error};
    } else if constexpr (std::is_same_v<Wire, wire::Buff>) {
        const auto error = validateWireFields(payload, *Wire::descriptor(),
            Wire::kRobotIdFieldNumber, Wire::kBuffLeftTimeFieldNumber);
        if (!error.isEmpty()) return {std::nullopt, error};
    } else if constexpr (std::is_same_v<Wire, wire::PenaltyInfo>) {
        const auto error = validateWireFields(payload, *Wire::descriptor(),
            Wire::kPenaltyTypeFieldNumber, Wire::kTotalPenaltyNumFieldNumber);
        if (!error.isEmpty()) return {std::nullopt, error};
    } else if constexpr (std::is_same_v<Wire, wire::CustomByteBlock>) {
        const auto error = validateWireFields(payload, *Wire::descriptor(),
            Wire::kDataFieldNumber, Wire::kDataFieldNumber);
        if (!error.isEmpty()) return {std::nullopt, error};
    } else if constexpr (std::is_same_v<Wire, wire::SentryStatusSync>) {
        const auto error = validateWireFields(payload, *Wire::descriptor(),
            Wire::kPostureIdFieldNumber, Wire::kIsPoweredFieldNumber);
        if (!error.isEmpty()) return {std::nullopt, error};
    } else if constexpr (std::is_same_v<Wire, wire::DartSelectTargetStatusSync>) {
        const auto error = validateWireFields(payload, *Wire::descriptor(),
            Wire::kTargetIdFieldNumber, Wire::kOpenFieldNumber);
        if (!error.isEmpty()) return {std::nullopt, error};
    } else if constexpr (std::is_same_v<Wire, wire::SentryCtrlResult>) {
        const auto error = validateWireFields(payload, *Wire::descriptor(),
            Wire::kCommandIdFieldNumber, Wire::kResultCodeFieldNumber);
        if (!error.isEmpty()) return {std::nullopt, error};
    } else if constexpr (std::is_same_v<Wire, wire::RuneStatusSync>) {
        const auto error = validateWireFields(payload, *Wire::descriptor(),
            Wire::kRuneStatusFieldNumber, Wire::kAverageRingsFieldNumber);
        if (!error.isEmpty()) return {std::nullopt, error};
    }
    Wire message;
    if (!message.ParseFromArray(payload.constData(), static_cast<int>(payload.size())))
        return {std::nullopt, QStringLiteral("Protobuf 负载不完整或格式错误。")};
    if constexpr (std::is_same_v<Wire, wire::GameStatus>) {
        const auto error = validateWireFields(payload, *Wire::descriptor(),
            Wire::kCurrentRoundFieldNumber, Wire::kEndReasonFieldNumber);
        if (!error.isEmpty()) return {std::nullopt, error};
    } else if constexpr (std::is_same_v<Wire, wire::GlobalLogisticsStatus>) {
        // Check all occurrences, including fields that Protobuf skips or narrows.
        const auto error = validateWireFields(payload, *Wire::descriptor(),
            Wire::kRemainingEconomyFieldNumber, Wire::kEncryptionLevelFieldNumber);
        if (!error.isEmpty()) return {std::nullopt, error};
    } else if constexpr (std::is_same_v<Wire, wire::RobotStaticStatus>) {
        const auto error = validateWireFields(payload, *Wire::descriptor(),
            Wire::kConnectionStateFieldNumber, Wire::kMaxChassisEnergyFieldNumber);
        if (!error.isEmpty()) return {std::nullopt, error};
    } else if constexpr (std::is_same_v<Wire, wire::RobotDynamicStatus>) {
        const auto error = validateWireFields(payload, *Wire::descriptor(),
            Wire::kCurrentBufferEnergyFieldNumber, Wire::kCanRemoteAmmoFieldNumber,
            {Wire::kCurrentHealthFieldNumber, Wire::kLastProjectileFireRateFieldNumber});
        if (!error.isEmpty()) return {std::nullopt, error};
    } else if constexpr (std::is_same_v<Wire, wire::GlobalSpecialMechanism>) {
        if (message.mechanism_id_size() != message.mechanism_time_sec_size())
            return {std::nullopt, QStringLiteral("机制编号与时间的数组长度不一致。")};
    } else if constexpr (std::is_same_v<Wire, wire::Event>) {
        const auto id = message.event_id();
        if (id == 9 || id == 10) {
            const auto &unknown = message.GetReflection()->GetUnknownFields(message);
            for (int i = 0; i < unknown.field_count(); ++i)
                if (unknown.field(i).number() == Wire::kParamFieldNumber)
                    return {std::nullopt, QStringLiteral("飞镖通知 param 必须是字符串。")};
        }
        if (id == 12 || id == 13 || id == 14 || id == 15 || id == 16) {
            // Protobuf keeps occurrences with the wrong wire type as unknown fields,
            // even if another occurrence has the expected type.
            const auto &unknown = message.GetReflection()->GetUnknownFields(message);
            for (int i = 0; i < unknown.field_count(); ++i) {
                if ((id == 14 || id == 15) && unknown.field(i).number() == wire::Event::kEventIdFieldNumber) {
                    const auto reason = id == 14
                        ? QStringLiteral("重装进入强制退出缓冲期事件 event_id 类型错误，应为整数。")
                        : QStringLiteral("装配结果事件 event_id 类型错误，应为整数。");
                    return {std::nullopt, reason};
                }
                if (unknown.field(i).number() != wire::Event::kParamFieldNumber) continue;
                const auto reason = id == 12
                    ? QStringLiteral("对方前哨站停转事件 param 类型错误，应为可省略的字符串。")
                    : id == 13
                    ? QStringLiteral("对方基地护甲展开事件 param 类型错误，应为可省略的字符串。")
                    : id == 14
                    ? QStringLiteral("重装进入强制退出缓冲期事件 param 类型错误，应为可省略的字符串。")
                    : id == 15
                    ? QStringLiteral("装配结果事件 param 类型错误，应为字符串。")
                    : QStringLiteral("重装安装 42 mm 模块事件 param 类型错误，应为可省略的字符串。");
                return {std::nullopt, reason};
            }
        }
        if (id == 9 || id == 10 || id == 14 || id == 15) {
            // A value outside int32 can narrow to a valid notification ID during parsing.
            // Check every original ID, including one superseded by a later occurrence.
            const auto error = validateWireFields(payload, *Wire::descriptor(),
                Wire::kEventIdFieldNumber, Wire::kEventIdFieldNumber);
            if (!error.isEmpty()) return {std::nullopt, error};
        }
    }
    domain::BasicMessage result = fromWire(message);
    const auto error = validate(result);
    if (!error.isEmpty()) return {std::nullopt, error};
    return {std::move(result), {}};
}
} // namespace

EncodeResult encodeCustomControl(const std::optional<QByteArray> &data)
{
    wire::CustomControl request;
    if (data) {
        if (data->size() > customControlMaxDataBytes) return {{}, {}, customControlLengthError()};
        request.set_data(data->constData(), static_cast<std::size_t>(data->size()));
    }
    std::string bytes;
    if (!request.SerializeToString(&bytes))
        return {{}, {}, QStringLiteral("CustomControl Protobuf 编码失败。")};
    return {QString::fromLatin1(customControlContract.name), QByteArray::fromStdString(bytes), {}};
}

CustomControlDecodeResult decodeCustomControl(const QByteArray &payload)
{
    if (payload.size() > maxLocalPayloadBytes)
        return {std::nullopt, QStringLiteral("负载超过本地 1 MiB 防护上限。")};
    using Request = wire::CustomControl;
    const auto error = validateWireFields(payload, *Request::descriptor(),
        Request::kDataFieldNumber, Request::kDataFieldNumber);
    if (!error.isEmpty()) return {std::nullopt, error};
    Request request;
    if (!request.ParseFromArray(payload.constData(), static_cast<int>(payload.size())))
        return {std::nullopt, QStringLiteral("CustomControl Protobuf 负载不完整或格式错误。")};
    if (!request.has_data()) return {std::nullopt, {}};
    return {QByteArray::fromStdString(request.data()), {}};
}

EncodeResult encodeMapClickCmd(const domain::MapClickCmd &command)
{
    if (command.robot_id && command.robot_id->size() != domain::MapClickCmd::recipientBytes)
        return {{}, {}, mapClickCmdLengthError()};
    if ((command.map_x && !std::isfinite(*command.map_x)) || (command.map_y && !std::isfinite(*command.map_y)))
        return {{}, {}, QStringLiteral("MapClickCmd 的地图坐标必须为有限数值。")};

    wire::MapClickCmd request;
    if (command.is_send_all) request.set_is_send_all(*command.is_send_all);
    if (command.robot_id) request.set_robot_id(*command.robot_id);
    if (command.mode) request.set_mode(*command.mode);
    if (command.enemy_id) request.set_enemy_id(*command.enemy_id);
    if (command.ascii) request.set_ascii(*command.ascii);
    if (command.type) request.set_type(*command.type);
    if (command.map_x) request.set_map_x(*command.map_x);
    if (command.map_y) request.set_map_y(*command.map_y);
    std::string bytes;
    if (!request.SerializeToString(&bytes))
        return {{}, {}, QStringLiteral("MapClickCmd Protobuf 编码失败。")};
    return {QString::fromLatin1(mapClickCmdContract.name), QByteArray::fromStdString(bytes), {}};
}

MapClickCmdDecodeResult decodeMapClickCmd(const QByteArray &payload)
{
    if (payload.size() > maxLocalPayloadBytes)
        return {std::nullopt, QStringLiteral("负载超过本地 1 MiB 防护上限。")};
    using Request = wire::MapClickCmd;
    const auto error = validateWireFields(payload, *Request::descriptor(),
        Request::kIsSendAllFieldNumber, Request::kMapYFieldNumber);
    if (!error.isEmpty()) return {std::nullopt, error};
    Request request;
    if (!request.ParseFromArray(payload.constData(), static_cast<int>(payload.size())))
        return {std::nullopt, QStringLiteral("MapClickCmd Protobuf 负载不完整或格式错误。")};
    domain::MapClickCmd command;
    if (request.has_is_send_all()) command.is_send_all = request.is_send_all();
    if (request.has_robot_id()) command.robot_id = request.robot_id();
    if (request.has_mode()) command.mode = request.mode();
    if (request.has_enemy_id()) command.enemy_id = request.enemy_id();
    if (request.has_ascii()) command.ascii = request.ascii();
    if (request.has_type()) command.type = request.type();
    if (request.has_map_x()) command.map_x = request.map_x();
    if (request.has_map_y()) command.map_y = request.map_y();
    return {std::move(command), {}};
}

EncodeResult encodeRuneActivateCommand()
{
    wire::RuneActivateCommand request;
    request.set_activate(1);
    std::string bytes;
    if (!request.SerializeToString(&bytes))
        return {{}, {}, QStringLiteral("RuneActivateCommand Protobuf 编码失败。")};
    return {QString::fromLatin1(runeActivateCommandContract.name),
            QByteArray(bytes.data(), static_cast<qsizetype>(bytes.size())), {}};
}

RuneActivateDecodeResult decodeRuneActivateCommand(const QByteArray &payload)
{
    if (payload.size() > maxLocalPayloadBytes)
        return {std::nullopt, QStringLiteral("负载超过本地 1 MiB 防护上限。")};
    using Request = wire::RuneActivateCommand;
    const auto error = validateWireFields(payload, *Request::descriptor(),
        Request::kActivateFieldNumber, Request::kActivateFieldNumber);
    if (!error.isEmpty()) return {std::nullopt, error};
    Request request;
    if (!request.ParseFromArray(payload.constData(), static_cast<int>(payload.size())))
        return {std::nullopt, QStringLiteral("RuneActivateCommand Protobuf 负载不完整或格式错误。")};
    if (!request.has_activate()) return {std::nullopt, {}};
    return {request.activate(), {}};
}

EncodeResult encodeAssemblyCommand(const domain::AssemblyCommand &command)
{
    wire::AssemblyCommand request;
    if (command.operation) request.set_operation(*command.operation);
    if (command.difficulty) request.set_difficulty(*command.difficulty);
    std::string bytes;
    if (!request.SerializeToString(&bytes))
        return {{}, {}, QStringLiteral("AssemblyCommand Protobuf 编码失败。")};
    return {QString::fromLatin1(assemblyCommandContract.name), QByteArray::fromStdString(bytes), {}};
}

AssemblyCommandDecodeResult decodeAssemblyCommand(const QString &topic, const QByteArray &payload)
{
    if (topic != QLatin1String(assemblyCommandContract.name))
        return {std::nullopt, QStringLiteral("装配请求主题应为 AssemblyCommand。")};
    if (payload.size() > maxLocalPayloadBytes)
        return {std::nullopt, QStringLiteral("负载超过本地 1 MiB 防护上限。")};
    using Request = wire::AssemblyCommand;
    const auto error = validateWireFields(payload, *Request::descriptor(),
        Request::kOperationFieldNumber, Request::kDifficultyFieldNumber);
    if (!error.isEmpty()) return {std::nullopt, error};
    Request request;
    if (!request.ParseFromArray(payload.constData(), static_cast<int>(payload.size())))
        return {std::nullopt, QStringLiteral("AssemblyCommand Protobuf 负载不完整或格式错误。")};
    domain::AssemblyCommand command;
    if (request.has_operation()) command.operation = request.operation();
    if (request.has_difficulty()) command.difficulty = request.difficulty();
    return {command, {}};
}

EncodeResult encodePerformanceCommand(const domain::RobotPerformanceSelectionCommand &command)
{
    const auto request = performanceWire<wire::RobotPerformanceSelectionCommand>(command);
    std::string bytes;
    if (!request.SerializeToString(&bytes))
        return {{}, {}, QStringLiteral("RobotPerformanceSelectionCommand Protobuf 编码失败。")};
    return {QString::fromLatin1(performanceCommandContract.name), QByteArray::fromStdString(bytes), {}};
}

PerformanceCommandDecodeResult decodePerformanceCommand(const QByteArray &payload)
{
    if (payload.size() > maxLocalPayloadBytes)
        return {std::nullopt, QStringLiteral("负载超过本地 1 MiB 防护上限。")};
    using Request = wire::RobotPerformanceSelectionCommand;
    const auto error = validateWireFields(payload, *Request::descriptor(),
        Request::kShooterFieldNumber, Request::kSentryControlFieldNumber);
    if (!error.isEmpty()) return {std::nullopt, error};
    Request request;
    if (!request.ParseFromArray(payload.constData(), static_cast<int>(payload.size())))
        return {std::nullopt, QStringLiteral("RobotPerformanceSelectionCommand Protobuf 负载不完整或格式错误。")};
    return {performanceFields<domain::RobotPerformanceSelectionCommand>(request), {}};
}

EncodeResult encodeDartCommand(const domain::DartCommand &command)
{
    wire::DartCommand request;
    if (command.target_id) request.set_target_id(*command.target_id);
    if (command.open) request.set_open(*command.open);
    if (command.launch_confirm) request.set_launch_confirm(*command.launch_confirm);
    std::string bytes;
    if (!request.SerializeToString(&bytes))
        return {{}, {}, QStringLiteral("DartCommand Protobuf 编码失败。")};
    return {QString::fromLatin1(dartCommandContract.name), QByteArray::fromStdString(bytes), {}};
}

DartCommandDecodeResult decodeDartCommand(const QByteArray &payload)
{
    if (payload.size() > maxLocalPayloadBytes)
        return {std::nullopt, QStringLiteral("负载超过本地 1 MiB 防护上限。")};
    using Request = wire::DartCommand;
    const auto error = validateWireFields(payload, *Request::descriptor(),
        Request::kTargetIdFieldNumber, Request::kLaunchConfirmFieldNumber);
    if (!error.isEmpty()) return {std::nullopt, error};
    Request request;
    if (!request.ParseFromArray(payload.constData(), static_cast<int>(payload.size())))
        return {std::nullopt, QStringLiteral("DartCommand Protobuf 负载不完整或格式错误。")};
    domain::DartCommand command;
    if (request.has_target_id()) command.target_id = request.target_id();
    if (request.has_open()) command.open = request.open();
    if (request.has_launch_confirm()) command.launch_confirm = request.launch_confirm();
    return {command, {}};
}

EncodeResult encodeSentryCtrlCommand(std::int64_t commandId)
{
    if (!domain::validSentryCommand(commandId))
        return {{}, {}, QStringLiteral("SentryCtrlCommand 指令编号应为 1 或 3 到 12。")};
    wire::SentryCtrlCommand request;
    request.set_command_id(static_cast<std::uint32_t>(commandId));
    std::string bytes;
    if (!request.SerializeToString(&bytes))
        return {{}, {}, QStringLiteral("SentryCtrlCommand Protobuf 编码失败。")};
    return {QString::fromLatin1(sentryCtrlCommandContract.name), QByteArray::fromStdString(bytes), {}};
}

SentryCtrlCommandDecodeResult decodeSentryCtrlCommand(const QByteArray &payload)
{
    if (payload.size() > maxLocalPayloadBytes)
        return {std::nullopt, QStringLiteral("负载超过本地 1 MiB 防护上限。")};
    using Request = wire::SentryCtrlCommand;
    const auto error = validateWireFields(payload, *Request::descriptor(),
        Request::kCommandIdFieldNumber, Request::kCommandIdFieldNumber);
    if (!error.isEmpty()) return {std::nullopt, error};
    Request request;
    if (!request.ParseFromArray(payload.constData(), static_cast<int>(payload.size())))
        return {std::nullopt, QStringLiteral("SentryCtrlCommand Protobuf 负载不完整或格式错误。")};
    if (!request.has_command_id()) return {std::nullopt, {}};
    return {request.command_id(), {}};
}

const TopicContract *contractFor(const QString &topic)
{
    for (const auto &contract : contracts)
        if (topic == QLatin1String(contract.name)) return &contract;
    return nullptr;
}

DecodeResult decode(const QString &topic, const QByteArray &payload)
{
    if (!contractFor(topic))
        return {std::nullopt, QStringLiteral("本批尚不支持该 topic：%1").arg(topic)};
    if (payload.size() > maxLocalPayloadBytes)
        return {std::nullopt, QStringLiteral("负载超过本地 1 MiB 防护上限。")};
    if (topic == QLatin1String("GameStatus")) return parse<wire::GameStatus>(payload);
    if (topic == QLatin1String("GlobalUnitStatus")) return parse<wire::GlobalUnitStatus>(payload);
    if (topic == QLatin1String("GlobalLogisticsStatus")) return parse<wire::GlobalLogisticsStatus>(payload);
    if (topic == QLatin1String("GlobalSpecialMechanism")) return parse<wire::GlobalSpecialMechanism>(payload);
    if (topic == QLatin1String("Event")) return parse<wire::Event>(payload);
    if (topic == QLatin1String("RobotStaticStatus")) return parse<wire::RobotStaticStatus>(payload);
    if (topic == QLatin1String("RobotDynamicStatus")) return parse<wire::RobotDynamicStatus>(payload);
    if (topic == QLatin1String("RobotModuleStatus")) return parse<wire::RobotModuleStatus>(payload);
    if (topic == QLatin1String("RobotInjuryStat")) return parse<wire::RobotInjuryStat>(payload);
    if (topic == QLatin1String("RobotRespawnStatus")) return parse<wire::RobotRespawnStatus>(payload);
    if (topic == QLatin1String("TechCoreMotionStateSync")) return parse<wire::TechCoreMotionStateSync>(payload);
    if (topic == QLatin1String("RobotPerformanceSelectionSync")) return parse<wire::RobotPerformanceSelectionSync>(payload);
    if (topic == QLatin1String("RobotPosition")) return parse<wire::RobotPosition>(payload);
    if (topic == QLatin1String("Buff")) return parse<wire::Buff>(payload);
    if (topic == QLatin1String("PenaltyInfo")) return parse<wire::PenaltyInfo>(payload);
    if (topic == QLatin1String("CustomByteBlock")) return parse<wire::CustomByteBlock>(payload);
    if (topic == QLatin1String("SentryStatusSync")) return parse<wire::SentryStatusSync>(payload);
    if (topic == QLatin1String("DartSelectTargetStatusSync")) return parse<wire::DartSelectTargetStatusSync>(payload);
    if (topic == QLatin1String("SentryCtrlResult")) return parse<wire::SentryCtrlResult>(payload);
    if (topic == QLatin1String("RuneStatusSync")) return parse<wire::RuneStatusSync>(payload);
    return {std::nullopt, QStringLiteral("未找到解析器。")};
}

EncodeResult encode(const domain::BasicMessage &message)
{
    const auto error = validate(message);
    if (!error.isEmpty()) return {{}, {}, error};
    return std::visit([](const auto &value) -> EncodeResult {
        const auto wire = toWire(value);
        std::string bytes;
        if (!wire.SerializeToString(&bytes))
            return {{}, {}, QStringLiteral("Protobuf 编码失败。")};
        QString topic;
        using T = std::decay_t<decltype(value)>;
        if constexpr (std::is_same_v<T, domain::GameData>) topic = QStringLiteral("GameStatus");
        if constexpr (std::is_same_v<T, domain::GlobalUnitData>) topic = QStringLiteral("GlobalUnitStatus");
        if constexpr (std::is_same_v<T, domain::LogisticsData>) topic = QStringLiteral("GlobalLogisticsStatus");
        if constexpr (std::is_same_v<T, domain::GlobalSpecialMechanismData>) topic = QStringLiteral("GlobalSpecialMechanism");
        if constexpr (std::is_same_v<T, domain::EventData>) topic = QStringLiteral("Event");
        if constexpr (std::is_same_v<T, domain::RobotStaticData>) topic = QStringLiteral("RobotStaticStatus");
        if constexpr (std::is_same_v<T, domain::RobotDynamicData>) topic = QStringLiteral("RobotDynamicStatus");
        if constexpr (std::is_same_v<T, domain::RobotModuleData>) topic = QStringLiteral("RobotModuleStatus");
        if constexpr (std::is_same_v<T, domain::RobotInjuryData>) topic = QStringLiteral("RobotInjuryStat");
        if constexpr (std::is_same_v<T, domain::RobotRespawnData>) topic = QStringLiteral("RobotRespawnStatus");
        if constexpr (std::is_same_v<T, domain::RobotPosition>) topic = QStringLiteral("RobotPosition");
        if constexpr (std::is_same_v<T, domain::Buff>) topic = QStringLiteral("Buff");
        if constexpr (std::is_same_v<T, domain::PenaltyInfo>) topic = QStringLiteral("PenaltyInfo");
        if constexpr (std::is_same_v<T, domain::CustomByteBlock>) topic = QStringLiteral("CustomByteBlock");
        if constexpr (std::is_same_v<T, domain::SentryStatusSync>) topic = QStringLiteral("SentryStatusSync");
        if constexpr (std::is_same_v<T, domain::DartSelectTargetStatusSync>) topic = QStringLiteral("DartSelectTargetStatusSync");
        if constexpr (std::is_same_v<T, domain::SentryCtrlResult>) topic = QStringLiteral("SentryCtrlResult");
        if constexpr (std::is_same_v<T, domain::TechCoreMotionStateSync>) topic = QStringLiteral("TechCoreMotionStateSync");
        if constexpr (std::is_same_v<T, domain::RobotPerformanceSelectionSync>)
            topic = QStringLiteral("RobotPerformanceSelectionSync");
        if constexpr (std::is_same_v<T, domain::RuneStatusSync>) topic = QStringLiteral("RuneStatusSync");
        return {topic, QByteArray(bytes.data(), static_cast<qsizetype>(bytes.size())), {}};
    }, message);
}
} // namespace rm27::protocol

