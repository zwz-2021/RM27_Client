#include "RobotFields.h"
#include "OptionalScalar.h"

namespace rm27::protocol::detail {

domain::RobotStaticData fromWire(const wire::RobotStaticStatus &source)
{
    domain::RobotStaticData result;
    result.connection_state = readScalar(source.has_connection_state(), source.connection_state());
    result.field_state = readScalar(source.has_field_state(), source.field_state());
    result.alive_state = readScalar(source.has_alive_state(), source.alive_state());
    result.robot_id = readScalar(source.has_robot_id(), source.robot_id());
    result.robot_type = readScalar(source.has_robot_type(), source.robot_type());
    result.performance_system_shooter =
        readScalar(source.has_performance_system_shooter(), source.performance_system_shooter());
    result.performance_system_chassis =
        readScalar(source.has_performance_system_chassis(), source.performance_system_chassis());
    result.level = readScalar(source.has_level(), source.level());
    result.max_health = readScalar(source.has_max_health(), source.max_health());
    result.max_heat = readScalar(source.has_max_heat(), source.max_heat());
    result.heat_cooldown_rate = readScalar(source.has_heat_cooldown_rate(), source.heat_cooldown_rate());
    result.max_power = readScalar(source.has_max_power(), source.max_power());
    result.max_buffer_energy = readScalar(source.has_max_buffer_energy(), source.max_buffer_energy());
    result.max_chassis_energy = readScalar(source.has_max_chassis_energy(), source.max_chassis_energy());
    return result;
}

wire::RobotStaticStatus toWire(const domain::RobotStaticData &source)
{
    wire::RobotStaticStatus result;
    if (source.connection_state) {
        result.set_connection_state(*source.connection_state);
    }
    if (source.field_state) {
        result.set_field_state(*source.field_state);
    }
    if (source.alive_state) {
        result.set_alive_state(*source.alive_state);
    }
    if (source.robot_id) {
        result.set_robot_id(*source.robot_id);
    }
    if (source.robot_type) {
        result.set_robot_type(*source.robot_type);
    }
    if (source.performance_system_shooter) {
        result.set_performance_system_shooter(*source.performance_system_shooter);
    }
    if (source.performance_system_chassis) {
        result.set_performance_system_chassis(*source.performance_system_chassis);
    }
    if (source.level) {
        result.set_level(*source.level);
    }
    if (source.max_health) {
        result.set_max_health(*source.max_health);
    }
    if (source.max_heat) {
        result.set_max_heat(*source.max_heat);
    }
    if (source.heat_cooldown_rate) {
        result.set_heat_cooldown_rate(*source.heat_cooldown_rate);
    }
    if (source.max_power) {
        result.set_max_power(*source.max_power);
    }
    if (source.max_buffer_energy) {
        result.set_max_buffer_energy(*source.max_buffer_energy);
    }
    if (source.max_chassis_energy) {
        result.set_max_chassis_energy(*source.max_chassis_energy);
    }
    return result;
}

domain::RobotDynamicData fromWire(const wire::RobotDynamicStatus &source)
{
    domain::RobotDynamicData result;
    result.current_health = readScalar(source.has_current_health(), source.current_health());
    result.current_heat = readScalar(source.has_current_heat(), source.current_heat());
    result.last_projectile_fire_rate =
        readScalar(source.has_last_projectile_fire_rate(), source.last_projectile_fire_rate());
    result.reserved = readScalar(source.has_reserved(), source.reserved());
    result.current_buffer_energy =
        readScalar(source.has_current_buffer_energy(), source.current_buffer_energy());
    result.current_experience = readScalar(source.has_current_experience(), source.current_experience());
    result.experience_for_upgrade =
        readScalar(source.has_experience_for_upgrade(), source.experience_for_upgrade());
    result.total_projectiles_fired =
        readScalar(source.has_total_projectiles_fired(), source.total_projectiles_fired());
    result.remaining_ammo = readScalar(source.has_remaining_ammo(), source.remaining_ammo());
    result.is_out_of_combat = readScalar(source.has_is_out_of_combat(), source.is_out_of_combat());
    result.out_of_combat_countdown =
        readScalar(source.has_out_of_combat_countdown(), source.out_of_combat_countdown());
    result.can_remote_heal = readScalar(source.has_can_remote_heal(), source.can_remote_heal());
    result.can_remote_ammo = readScalar(source.has_can_remote_ammo(), source.can_remote_ammo());
    return result;
}

wire::RobotDynamicStatus toWire(const domain::RobotDynamicData &source)
{
    wire::RobotDynamicStatus result;
    if (source.current_health) {
        result.set_current_health(*source.current_health);
    }
    if (source.current_heat) {
        result.set_current_heat(*source.current_heat);
    }
    if (source.last_projectile_fire_rate) {
        result.set_last_projectile_fire_rate(*source.last_projectile_fire_rate);
    }
    if (source.reserved) {
        result.set_reserved(*source.reserved);
    }
    if (source.current_buffer_energy) {
        result.set_current_buffer_energy(*source.current_buffer_energy);
    }
    if (source.current_experience) {
        result.set_current_experience(*source.current_experience);
    }
    if (source.experience_for_upgrade) {
        result.set_experience_for_upgrade(*source.experience_for_upgrade);
    }
    if (source.total_projectiles_fired) {
        result.set_total_projectiles_fired(*source.total_projectiles_fired);
    }
    if (source.remaining_ammo) {
        result.set_remaining_ammo(*source.remaining_ammo);
    }
    if (source.is_out_of_combat) {
        result.set_is_out_of_combat(*source.is_out_of_combat);
    }
    if (source.out_of_combat_countdown) {
        result.set_out_of_combat_countdown(*source.out_of_combat_countdown);
    }
    if (source.can_remote_heal) {
        result.set_can_remote_heal(*source.can_remote_heal);
    }
    if (source.can_remote_ammo) {
        result.set_can_remote_ammo(*source.can_remote_ammo);
    }
    return result;
}

domain::RobotModuleData fromWire(const wire::RobotModuleStatus &source)
{
    domain::RobotModuleData result;
    result.power_manager = readScalar(source.has_power_manager(), source.power_manager());
    result.rfid = readScalar(source.has_rfid(), source.rfid());
    result.light_strip = readScalar(source.has_light_strip(), source.light_strip());
    result.small_shooter = readScalar(source.has_small_shooter(), source.small_shooter());
    result.big_shooter = readScalar(source.has_big_shooter(), source.big_shooter());
    result.uwb = readScalar(source.has_uwb(), source.uwb());
    result.armor = readScalar(source.has_armor(), source.armor());
    result.video_transmission = readScalar(source.has_video_transmission(), source.video_transmission());
    result.capacitor = readScalar(source.has_capacitor(), source.capacitor());
    result.main_controller = readScalar(source.has_main_controller(), source.main_controller());
    result.modular_42mm = readScalar(source.has_modular_42mm(), source.modular_42mm());
    return result;
}

wire::RobotModuleStatus toWire(const domain::RobotModuleData &source)
{
    wire::RobotModuleStatus result;
    if (source.power_manager) {
        result.set_power_manager(*source.power_manager);
    }
    if (source.rfid) {
        result.set_rfid(*source.rfid);
    }
    if (source.light_strip) {
        result.set_light_strip(*source.light_strip);
    }
    if (source.small_shooter) {
        result.set_small_shooter(*source.small_shooter);
    }
    if (source.big_shooter) {
        result.set_big_shooter(*source.big_shooter);
    }
    if (source.uwb) {
        result.set_uwb(*source.uwb);
    }
    if (source.armor) {
        result.set_armor(*source.armor);
    }
    if (source.video_transmission) {
        result.set_video_transmission(*source.video_transmission);
    }
    if (source.capacitor) {
        result.set_capacitor(*source.capacitor);
    }
    if (source.main_controller) {
        result.set_main_controller(*source.main_controller);
    }
    if (source.modular_42mm) {
        result.set_modular_42mm(*source.modular_42mm);
    }
    return result;
}

domain::RobotInjuryData fromWire(const wire::RobotInjuryStat &source)
{
    domain::RobotInjuryData result;
    result.total_damage = readScalar(source.has_total_damage(), source.total_damage());
    result.collision_damage = readScalar(source.has_collision_damage(), source.collision_damage());
    result.small_projectile_damage =
        readScalar(source.has_small_projectile_damage(), source.small_projectile_damage());
    result.large_projectile_damage =
        readScalar(source.has_large_projectile_damage(), source.large_projectile_damage());
    result.dart_splash_damage = readScalar(source.has_dart_splash_damage(), source.dart_splash_damage());
    result.module_offline_damage =
        readScalar(source.has_module_offline_damage(), source.module_offline_damage());
    result.offline_damage = readScalar(source.has_offline_damage(), source.offline_damage());
    result.penalty_damage = readScalar(source.has_penalty_damage(), source.penalty_damage());
    result.server_kill_damage = readScalar(source.has_server_kill_damage(), source.server_kill_damage());
    result.killer_id = readScalar(source.has_killer_id(), source.killer_id());
    return result;
}

wire::RobotInjuryStat toWire(const domain::RobotInjuryData &source)
{
    wire::RobotInjuryStat result;
    if (source.total_damage) {
        result.set_total_damage(*source.total_damage);
    }
    if (source.collision_damage) {
        result.set_collision_damage(*source.collision_damage);
    }
    if (source.small_projectile_damage) {
        result.set_small_projectile_damage(*source.small_projectile_damage);
    }
    if (source.large_projectile_damage) {
        result.set_large_projectile_damage(*source.large_projectile_damage);
    }
    if (source.dart_splash_damage) {
        result.set_dart_splash_damage(*source.dart_splash_damage);
    }
    if (source.module_offline_damage) {
        result.set_module_offline_damage(*source.module_offline_damage);
    }
    if (source.offline_damage) {
        result.set_offline_damage(*source.offline_damage);
    }
    if (source.penalty_damage) {
        result.set_penalty_damage(*source.penalty_damage);
    }
    if (source.server_kill_damage) {
        result.set_server_kill_damage(*source.server_kill_damage);
    }
    if (source.killer_id) {
        result.set_killer_id(*source.killer_id);
    }
    return result;
}

domain::RobotRespawnData fromWire(const wire::RobotRespawnStatus &source)
{
    domain::RobotRespawnData result;
    result.is_pending_respawn = readScalar(source.has_is_pending_respawn(), source.is_pending_respawn());
    result.total_respawn_progress =
        readScalar(source.has_total_respawn_progress(), source.total_respawn_progress());
    result.current_respawn_progress =
        readScalar(source.has_current_respawn_progress(), source.current_respawn_progress());
    result.can_free_respawn = readScalar(source.has_can_free_respawn(), source.can_free_respawn());
    result.gold_cost_for_respawn =
        readScalar(source.has_gold_cost_for_respawn(), source.gold_cost_for_respawn());
    result.can_pay_for_respawn = readScalar(source.has_can_pay_for_respawn(), source.can_pay_for_respawn());
    return result;
}

wire::RobotRespawnStatus toWire(const domain::RobotRespawnData &source)
{
    wire::RobotRespawnStatus result;
    if (source.is_pending_respawn) {
        result.set_is_pending_respawn(*source.is_pending_respawn);
    }
    if (source.total_respawn_progress) {
        result.set_total_respawn_progress(*source.total_respawn_progress);
    }
    if (source.current_respawn_progress) {
        result.set_current_respawn_progress(*source.current_respawn_progress);
    }
    if (source.can_free_respawn) {
        result.set_can_free_respawn(*source.can_free_respawn);
    }
    if (source.gold_cost_for_respawn) {
        result.set_gold_cost_for_respawn(*source.gold_cost_for_respawn);
    }
    if (source.can_pay_for_respawn) {
        result.set_can_pay_for_respawn(*source.can_pay_for_respawn);
    }
    return result;
}

} // namespace rm27::protocol::detail
