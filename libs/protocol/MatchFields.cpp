#include "MatchFields.h"
#include "OptionalScalar.h"

namespace rm27::protocol::detail {

domain::GameData fromWire(const wire::GameStatus &source)
{
    domain::GameData result;
    result.current_round = readScalar(source.has_current_round(), source.current_round());
    result.total_rounds = readScalar(source.has_total_rounds(), source.total_rounds());
    result.red_score = readScalar(source.has_red_score(), source.red_score());
    result.blue_score = readScalar(source.has_blue_score(), source.blue_score());
    result.current_stage = readScalar(source.has_current_stage(), source.current_stage());
    result.stage_countdown_sec = readScalar(source.has_stage_countdown_sec(), source.stage_countdown_sec());
    result.stage_elapsed_sec = readScalar(source.has_stage_elapsed_sec(), source.stage_elapsed_sec());
    result.is_paused = readScalar(source.has_is_paused(), source.is_paused());
    result.game_result = readScalar(source.has_game_result(), source.game_result());
    result.end_reason = readScalar(source.has_end_reason(), source.end_reason());
    return result;
}

wire::GameStatus toWire(const domain::GameData &source)
{
    wire::GameStatus result;
    if (source.current_round) {
        result.set_current_round(*source.current_round);
    }
    if (source.total_rounds) {
        result.set_total_rounds(*source.total_rounds);
    }
    if (source.red_score) {
        result.set_red_score(*source.red_score);
    }
    if (source.blue_score) {
        result.set_blue_score(*source.blue_score);
    }
    if (source.current_stage) {
        result.set_current_stage(*source.current_stage);
    }
    if (source.stage_countdown_sec) {
        result.set_stage_countdown_sec(*source.stage_countdown_sec);
    }
    if (source.stage_elapsed_sec) {
        result.set_stage_elapsed_sec(*source.stage_elapsed_sec);
    }
    if (source.is_paused) {
        result.set_is_paused(*source.is_paused);
    }
    if (source.game_result) {
        result.set_game_result(*source.game_result);
    }
    if (source.end_reason) {
        result.set_end_reason(*source.end_reason);
    }
    return result;
}

domain::GlobalUnitData fromWire(const wire::GlobalUnitStatus &source)
{
    domain::GlobalUnitData result;
    result.base_health = readScalar(source.has_base_health(), source.base_health());
    result.base_status = readScalar(source.has_base_status(), source.base_status());
    result.base_shield = readScalar(source.has_base_shield(), source.base_shield());
    result.outpost_R_health = readScalar(source.has_outpost_r_health(), source.outpost_r_health());
    result.outpost_R_status = readScalar(source.has_outpost_r_status(), source.outpost_r_status());
    result.enemy_base_health = readScalar(source.has_enemy_base_health(), source.enemy_base_health());
    result.enemy_base_status = readScalar(source.has_enemy_base_status(), source.enemy_base_status());
    result.enemy_base_shield = readScalar(source.has_enemy_base_shield(), source.enemy_base_shield());
    result.outpost_B_health = readScalar(source.has_outpost_b_health(), source.outpost_b_health());
    result.outpost_B_status = readScalar(source.has_outpost_b_status(), source.outpost_b_status());
    result.total_damage_ally = readScalar(source.has_total_damage_ally(), source.total_damage_ally());
    result.total_damage_enemy = readScalar(source.has_total_damage_enemy(), source.total_damage_enemy());
    result.total_CP_ally = readScalar(source.has_total_cp_ally(), source.total_cp_ally());
    result.total_CP_enemy = readScalar(source.has_total_cp_enemy(), source.total_cp_enemy());
    result.robot_health.assign(source.robot_health().begin(), source.robot_health().end());
    result.robot_bullets.assign(source.robot_bullets().begin(), source.robot_bullets().end());
    return result;
}

wire::GlobalUnitStatus toWire(const domain::GlobalUnitData &source)
{
    wire::GlobalUnitStatus result;
    if (source.base_health) {
        result.set_base_health(*source.base_health);
    }
    if (source.base_status) {
        result.set_base_status(*source.base_status);
    }
    if (source.base_shield) {
        result.set_base_shield(*source.base_shield);
    }
    if (source.outpost_R_health) {
        result.set_outpost_r_health(*source.outpost_R_health);
    }
    if (source.outpost_R_status) {
        result.set_outpost_r_status(*source.outpost_R_status);
    }
    if (source.enemy_base_health) {
        result.set_enemy_base_health(*source.enemy_base_health);
    }
    if (source.enemy_base_status) {
        result.set_enemy_base_status(*source.enemy_base_status);
    }
    if (source.enemy_base_shield) {
        result.set_enemy_base_shield(*source.enemy_base_shield);
    }
    if (source.outpost_B_health) {
        result.set_outpost_b_health(*source.outpost_B_health);
    }
    if (source.outpost_B_status) {
        result.set_outpost_b_status(*source.outpost_B_status);
    }
    if (source.total_damage_ally) {
        result.set_total_damage_ally(*source.total_damage_ally);
    }
    if (source.total_damage_enemy) {
        result.set_total_damage_enemy(*source.total_damage_enemy);
    }
    if (source.total_CP_ally) {
        result.set_total_cp_ally(*source.total_CP_ally);
    }
    if (source.total_CP_enemy) {
        result.set_total_cp_enemy(*source.total_CP_enemy);
    }
    for (const auto value : source.robot_health) {
        result.add_robot_health(value);
    }
    for (const auto value : source.robot_bullets) {
        result.add_robot_bullets(value);
    }
    return result;
}

domain::LogisticsData fromWire(const wire::GlobalLogisticsStatus &source)
{
    domain::LogisticsData result;
    result.remaining_economy = readScalar(source.has_remaining_economy(), source.remaining_economy());
    result.total_economy_obtained =
        readScalar(source.has_total_economy_obtained(), source.total_economy_obtained());
    result.tech_level = readScalar(source.has_tech_level(), source.tech_level());
    result.encryption_level = readScalar(source.has_encryption_level(), source.encryption_level());
    return result;
}

wire::GlobalLogisticsStatus toWire(const domain::LogisticsData &source)
{
    wire::GlobalLogisticsStatus result;
    if (source.remaining_economy) {
        result.set_remaining_economy(*source.remaining_economy);
    }
    if (source.total_economy_obtained) {
        result.set_total_economy_obtained(*source.total_economy_obtained);
    }
    if (source.tech_level) {
        result.set_tech_level(*source.tech_level);
    }
    if (source.encryption_level) {
        result.set_encryption_level(*source.encryption_level);
    }
    return result;
}

domain::GlobalSpecialMechanismData fromWire(const wire::GlobalSpecialMechanism &source)
{
    domain::GlobalSpecialMechanismData result;
    result.timers.reserve(source.mechanism_id_size());
    for (int index = 0; index < source.mechanism_id_size(); ++index) {
        result.timers.push_back({source.mechanism_id(index), source.mechanism_time_sec(index)});
    }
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

} // namespace rm27::protocol::detail
