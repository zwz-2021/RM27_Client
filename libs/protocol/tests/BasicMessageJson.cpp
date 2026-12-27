#include "BasicMessageJson.h"

#include <QJsonArray>
#include <optional>
#include <type_traits>
#include <variant>

namespace rm27::protocol::test {
namespace {

template<typename T>
void addScalar(QJsonObject &result, const QString &name, const std::optional<T> &value)
{
    if (!value) {
        return;
    }
    if constexpr (std::is_same_v<T, bool>) {
        result.insert(name, *value);
    } else {
        result.insert(name, static_cast<double>(*value));
    }
}

template<typename Values>
QJsonArray numbers(const Values &values)
{
    QJsonArray result;
    for (auto number : values) {
        result.append(static_cast<double>(number));
    }
    return result;
}

QJsonObject fieldsFor(const domain::GameData &value)
{
    QJsonObject result;
    addScalar(result, QStringLiteral("current_round"), value.current_round);
    addScalar(result, QStringLiteral("total_rounds"), value.total_rounds);
    addScalar(result, QStringLiteral("red_score"), value.red_score);
    addScalar(result, QStringLiteral("blue_score"), value.blue_score);
    addScalar(result, QStringLiteral("current_stage"), value.current_stage);
    addScalar(result, QStringLiteral("stage_countdown_sec"), value.stage_countdown_sec);
    addScalar(result, QStringLiteral("stage_elapsed_sec"), value.stage_elapsed_sec);
    addScalar(result, QStringLiteral("is_paused"), value.is_paused);
    addScalar(result, QStringLiteral("game_result"), value.game_result);
    addScalar(result, QStringLiteral("end_reason"), value.end_reason);
    return result;
}

QJsonObject fieldsFor(const domain::GlobalUnitData &value)
{
    QJsonObject result;
    addScalar(result, QStringLiteral("base_health"), value.base_health);
    addScalar(result, QStringLiteral("base_status"), value.base_status);
    addScalar(result, QStringLiteral("base_shield"), value.base_shield);
    addScalar(result, QStringLiteral("outpost_R_health"), value.outpost_R_health);
    addScalar(result, QStringLiteral("outpost_R_status"), value.outpost_R_status);
    addScalar(result, QStringLiteral("enemy_base_health"), value.enemy_base_health);
    addScalar(result, QStringLiteral("enemy_base_status"), value.enemy_base_status);
    addScalar(result, QStringLiteral("enemy_base_shield"), value.enemy_base_shield);
    addScalar(result, QStringLiteral("outpost_B_health"), value.outpost_B_health);
    addScalar(result, QStringLiteral("outpost_B_status"), value.outpost_B_status);
    addScalar(result, QStringLiteral("total_damage_ally"), value.total_damage_ally);
    addScalar(result, QStringLiteral("total_damage_enemy"), value.total_damage_enemy);
    addScalar(result, QStringLiteral("total_CP_ally"), value.total_CP_ally);
    addScalar(result, QStringLiteral("total_CP_enemy"), value.total_CP_enemy);
    result.insert(QStringLiteral("robot_health"), numbers(value.robot_health));
    result.insert(QStringLiteral("robot_bullets"), numbers(value.robot_bullets));
    return result;
}

QJsonObject fieldsFor(const domain::LogisticsData &value)
{
    QJsonObject result;
    addScalar(result, QStringLiteral("remaining_economy"), value.remaining_economy);
    // uint64 经济值以十进制文本交给检查脚本，避免 JSON 数字丢精度。
    if (value.total_economy_obtained) {
        result.insert(QStringLiteral("total_economy_obtained"), QString::number(*value.total_economy_obtained));
    }
    addScalar(result, QStringLiteral("tech_level"), value.tech_level);
    addScalar(result, QStringLiteral("encryption_level"), value.encryption_level);
    return result;
}

QJsonObject fieldsFor(const domain::RobotStaticData &value)
{
    QJsonObject result;
    addScalar(result, QStringLiteral("connection_state"), value.connection_state);
    addScalar(result, QStringLiteral("field_state"), value.field_state);
    addScalar(result, QStringLiteral("alive_state"), value.alive_state);
    addScalar(result, QStringLiteral("robot_id"), value.robot_id);
    addScalar(result, QStringLiteral("robot_type"), value.robot_type);
    addScalar(result, QStringLiteral("performance_system_shooter"), value.performance_system_shooter);
    addScalar(result, QStringLiteral("performance_system_chassis"), value.performance_system_chassis);
    addScalar(result, QStringLiteral("level"), value.level);
    addScalar(result, QStringLiteral("max_health"), value.max_health);
    addScalar(result, QStringLiteral("max_heat"), value.max_heat);
    addScalar(result, QStringLiteral("heat_cooldown_rate"), value.heat_cooldown_rate);
    addScalar(result, QStringLiteral("max_power"), value.max_power);
    addScalar(result, QStringLiteral("max_buffer_energy"), value.max_buffer_energy);
    addScalar(result, QStringLiteral("max_chassis_energy"), value.max_chassis_energy);
    return result;
}

QJsonObject fieldsFor(const domain::RobotDynamicData &value)
{
    QJsonObject result;
    addScalar(result, QStringLiteral("current_health"), value.current_health);
    addScalar(result, QStringLiteral("current_heat"), value.current_heat);
    addScalar(result, QStringLiteral("last_projectile_fire_rate"), value.last_projectile_fire_rate);
    addScalar(result, QStringLiteral("reserved"), value.reserved);
    addScalar(result, QStringLiteral("current_buffer_energy"), value.current_buffer_energy);
    addScalar(result, QStringLiteral("current_experience"), value.current_experience);
    addScalar(result, QStringLiteral("experience_for_upgrade"), value.experience_for_upgrade);
    addScalar(result, QStringLiteral("total_projectiles_fired"), value.total_projectiles_fired);
    addScalar(result, QStringLiteral("remaining_ammo"), value.remaining_ammo);
    addScalar(result, QStringLiteral("is_out_of_combat"), value.is_out_of_combat);
    addScalar(result, QStringLiteral("out_of_combat_countdown"), value.out_of_combat_countdown);
    addScalar(result, QStringLiteral("can_remote_heal"), value.can_remote_heal);
    addScalar(result, QStringLiteral("can_remote_ammo"), value.can_remote_ammo);
    return result;
}

QJsonObject fieldsFor(const domain::RobotInjuryData &value)
{
    QJsonObject result;
    addScalar(result, QStringLiteral("total_damage"), value.total_damage);
    addScalar(result, QStringLiteral("collision_damage"), value.collision_damage);
    addScalar(result, QStringLiteral("small_projectile_damage"), value.small_projectile_damage);
    addScalar(result, QStringLiteral("large_projectile_damage"), value.large_projectile_damage);
    addScalar(result, QStringLiteral("dart_splash_damage"), value.dart_splash_damage);
    addScalar(result, QStringLiteral("module_offline_damage"), value.module_offline_damage);
    addScalar(result, QStringLiteral("offline_damage"), value.offline_damage);
    addScalar(result, QStringLiteral("penalty_damage"), value.penalty_damage);
    addScalar(result, QStringLiteral("server_kill_damage"), value.server_kill_damage);
    addScalar(result, QStringLiteral("killer_id"), value.killer_id);
    return result;
}

QJsonObject fieldsFor(const domain::RobotModuleData &value)
{
    QJsonObject result;
    addScalar(result, QStringLiteral("power_manager"), value.power_manager);
    addScalar(result, QStringLiteral("rfid"), value.rfid);
    addScalar(result, QStringLiteral("light_strip"), value.light_strip);
    addScalar(result, QStringLiteral("small_shooter"), value.small_shooter);
    addScalar(result, QStringLiteral("big_shooter"), value.big_shooter);
    addScalar(result, QStringLiteral("uwb"), value.uwb);
    addScalar(result, QStringLiteral("armor"), value.armor);
    addScalar(result, QStringLiteral("video_transmission"), value.video_transmission);
    addScalar(result, QStringLiteral("capacitor"), value.capacitor);
    addScalar(result, QStringLiteral("main_controller"), value.main_controller);
    addScalar(result, QStringLiteral("modular_42mm"), value.modular_42mm);
    return result;
}

QJsonObject fieldsFor(const domain::RobotRespawnData &value)
{
    QJsonObject result;
    addScalar(result, QStringLiteral("is_pending_respawn"), value.is_pending_respawn);
    addScalar(result, QStringLiteral("total_respawn_progress"), value.total_respawn_progress);
    addScalar(result, QStringLiteral("current_respawn_progress"), value.current_respawn_progress);
    addScalar(result, QStringLiteral("can_free_respawn"), value.can_free_respawn);
    addScalar(result, QStringLiteral("gold_cost_for_respawn"), value.gold_cost_for_respawn);
    addScalar(result, QStringLiteral("can_pay_for_respawn"), value.can_pay_for_respawn);
    return result;
}

QJsonObject fieldsFor(const domain::GlobalSpecialMechanismData &value)
{
    QJsonObject result;
    QJsonArray ids, seconds;
    for (const auto &timer : value.timers) {
        ids.append(qint64(timer.id));
        seconds.append(timer.seconds);
    }
    result.insert(QStringLiteral("mechanism_id"), ids);
    result.insert(QStringLiteral("mechanism_time_sec"), seconds);
    return result;
}

QJsonObject fieldsFor(const domain::EventData &value)
{
    QJsonObject result;
    addScalar(result, QStringLiteral("event_id"), value.event_id);
    if (value.param) {
        result.insert(QStringLiteral("param"), QString::fromStdString(*value.param));
    }
    return result;
}

QJsonObject fieldsFor(const domain::RobotPathPlanInfo &value)
{
    QJsonObject result;
    addScalar(result, QStringLiteral("intention"), value.intention);
    addScalar(result, QStringLiteral("start_pos_x"), value.start_pos_x);
    addScalar(result, QStringLiteral("start_pos_y"), value.start_pos_y);
    result.insert(QStringLiteral("offset_x"), numbers(value.offset_x));
    result.insert(QStringLiteral("offset_y"), numbers(value.offset_y));
    addScalar(result, QStringLiteral("sender_id"), value.sender_id);
    return result;
}

QJsonObject fieldsFor(const domain::MapClickInfo &value)
{
    QJsonObject result;
    addScalar(result, QStringLiteral("is_send_all"), value.is_send_all);
    if (value.robot_id) {
        result.insert(QStringLiteral("robot_id"), QString::fromLatin1(QByteArray::fromStdString(*value.robot_id).toHex()));
    }
    addScalar(result, QStringLiteral("mode"), value.mode);
    addScalar(result, QStringLiteral("enemy_id"), value.enemy_id);
    addScalar(result, QStringLiteral("ascii"), value.ascii);
    addScalar(result, QStringLiteral("type"), value.type);
    addScalar(result, QStringLiteral("map_x"), value.map_x);
    addScalar(result, QStringLiteral("map_y"), value.map_y);
    return result;
}

QJsonObject fieldsFor(const domain::RadarInfoToClient &value)
{
    QJsonObject result;
    QJsonArray entries;
    for (const auto &entry : value.robot_info) {
        entries.append(QJsonObject{{QStringLiteral("target_pos_x"), qint64(entry.target_pos_x)},
                                  {QStringLiteral("target_pos_y"), qint64(entry.target_pos_y)},
                                  {QStringLiteral("is_high_light"), qint64(entry.is_high_light)}});
    }
    result.insert(QStringLiteral("robot_info"), entries);
    return result;
}

QJsonObject fieldsFor(const domain::SentryStatusSync &value)
{
    QJsonObject result;
    addScalar(result, QStringLiteral("posture_id"), value.posture_id);
    addScalar(result, QStringLiteral("is_weakened"), value.is_weakened);
    addScalar(result, QStringLiteral("is_powered"), value.is_powered);
    return result;
}

QJsonObject fieldsFor(const domain::DartSelectTargetStatusSync &value)
{
    QJsonObject result;
    addScalar(result, QStringLiteral("target_id"), value.target_id);
    addScalar(result, QStringLiteral("open"), value.open);
    return result;
}

QJsonObject fieldsFor(const domain::SentryCtrlResult &value)
{
    QJsonObject result;
    addScalar(result, QStringLiteral("command_id"), value.command_id);
    addScalar(result, QStringLiteral("result_code"), value.result_code);
    return result;
}

QJsonObject fieldsFor(const domain::RobotPerformanceSelectionSync &value)
{
    QJsonObject result;
    addScalar(result, QStringLiteral("shooter"), value.shooter);
    addScalar(result, QStringLiteral("chassis"), value.chassis);
    addScalar(result, QStringLiteral("sentry_control"), value.sentry_control);
    return result;
}

QJsonObject fieldsFor(const domain::RuneStatusSync &value)
{
    QJsonObject result;
    addScalar(result, QStringLiteral("rune_status"), value.rune_status);
    addScalar(result, QStringLiteral("activated_arms"), value.activated_arms);
    addScalar(result, QStringLiteral("average_rings"), value.average_rings);
    return result;
}

// 此工具未展开的消息维持原有空对象输出。新增类型需要显式选择输出方式。
QJsonObject fieldsFor(const domain::RobotPosition &)
{
    return {};
}

QJsonObject fieldsFor(const domain::Buff &)
{
    return {};
}

QJsonObject fieldsFor(const domain::PenaltyInfo &)
{
    return {};
}

QJsonObject fieldsFor(const domain::CustomByteBlock &)
{
    return {};
}

QJsonObject fieldsFor(const domain::TechCoreMotionStateSync &)
{
    return {};
}

} // namespace

QJsonObject basicMessageJson(const domain::BasicMessage &message)
{
    return std::visit([](const auto &value) { return fieldsFor(value); }, message);
}

QString staticRoleName(const domain::RobotStaticData &message)
{
    const auto role = message.role();
    if (!role) {
        return QStringLiteral("未知");
    }
    switch (*role) {
    case domain::RobotRole::Heavy: return QStringLiteral("重装");
    case domain::RobotRole::Reserved: return QStringLiteral("保留");
    case domain::RobotRole::Infantry: return QStringLiteral("步兵");
    case domain::RobotRole::Aerial: return QStringLiteral("空中");
    case domain::RobotRole::Sentry: return QStringLiteral("哨兵");
    case domain::RobotRole::Dart: return QStringLiteral("飞镖");
    case domain::RobotRole::Radar: return QStringLiteral("雷达");
    case domain::RobotRole::Base: return QStringLiteral("基地");
    case domain::RobotRole::Outpost: return QStringLiteral("前哨");
    }
    return QStringLiteral("未知");
}

} // namespace rm27::protocol::test
