#include "protocol/BasicCodec.h"
#include <QCoreApplication>
#include <QDir>
#include <QFile>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QTextStream>
#include <cmath>
#include <limits>
#include <stdexcept>
#include <type_traits>

using namespace rm27;
namespace {
void check(bool condition, const char *description)
{
    if (!condition) throw std::runtime_error(description);
}

template<class T> T decoded(const char *topic, const char *hex)
{
    auto result = protocol::decode(QString::fromLatin1(topic), QByteArray::fromHex(hex));
    check(result.message.has_value(), "fixed payload must parse");
    return std::get<T>(*result.message);
}

QJsonObject toJson(const domain::BasicMessage &message)
{
    return std::visit([](const auto &value) -> QJsonObject {
        QJsonObject result;
        using T = std::decay_t<decltype(value)>;
        if constexpr (std::is_same_v<T, domain::GameData>) {
            if (value.current_round) result.insert(QStringLiteral("current_round"), static_cast<double>(*value.current_round));
            if (value.total_rounds) result.insert(QStringLiteral("total_rounds"), static_cast<double>(*value.total_rounds));
            if (value.red_score) result.insert(QStringLiteral("red_score"), static_cast<double>(*value.red_score));
            if (value.blue_score) result.insert(QStringLiteral("blue_score"), static_cast<double>(*value.blue_score));
            if (value.current_stage) result.insert(QStringLiteral("current_stage"), static_cast<double>(*value.current_stage));
            if (value.stage_countdown_sec) result.insert(QStringLiteral("stage_countdown_sec"), static_cast<double>(*value.stage_countdown_sec));
            if (value.stage_elapsed_sec) result.insert(QStringLiteral("stage_elapsed_sec"), static_cast<double>(*value.stage_elapsed_sec));
            if (value.is_paused) result.insert(QStringLiteral("is_paused"), *value.is_paused);
            if (value.game_result) result.insert(QStringLiteral("game_result"), static_cast<double>(*value.game_result));
            if (value.end_reason) result.insert(QStringLiteral("end_reason"), static_cast<double>(*value.end_reason));
        }
        if constexpr (std::is_same_v<T, domain::GlobalUnitData>) {
            if (value.base_health) result.insert(QStringLiteral("base_health"), static_cast<double>(*value.base_health));
            if (value.base_status) result.insert(QStringLiteral("base_status"), static_cast<double>(*value.base_status));
            if (value.base_shield) result.insert(QStringLiteral("base_shield"), static_cast<double>(*value.base_shield));
            if (value.outpost_R_health) result.insert(QStringLiteral("outpost_R_health"), static_cast<double>(*value.outpost_R_health));
            if (value.outpost_R_status) result.insert(QStringLiteral("outpost_R_status"), static_cast<double>(*value.outpost_R_status));
            if (value.enemy_base_health) result.insert(QStringLiteral("enemy_base_health"), static_cast<double>(*value.enemy_base_health));
            if (value.enemy_base_status) result.insert(QStringLiteral("enemy_base_status"), static_cast<double>(*value.enemy_base_status));
            if (value.enemy_base_shield) result.insert(QStringLiteral("enemy_base_shield"), static_cast<double>(*value.enemy_base_shield));
            if (value.outpost_B_health) result.insert(QStringLiteral("outpost_B_health"), static_cast<double>(*value.outpost_B_health));
            if (value.outpost_B_status) result.insert(QStringLiteral("outpost_B_status"), static_cast<double>(*value.outpost_B_status));
            if (value.total_damage_ally) result.insert(QStringLiteral("total_damage_ally"), static_cast<double>(*value.total_damage_ally));
            if (value.total_damage_enemy) result.insert(QStringLiteral("total_damage_enemy"), static_cast<double>(*value.total_damage_enemy));
            if (value.total_CP_ally) result.insert(QStringLiteral("total_CP_ally"), static_cast<double>(*value.total_CP_ally));
            if (value.total_CP_enemy) result.insert(QStringLiteral("total_CP_enemy"), static_cast<double>(*value.total_CP_enemy));
            QJsonArray robot_health;
            for (auto item : value.robot_health) robot_health.append(static_cast<double>(item));
            result.insert(QStringLiteral("robot_health"), robot_health);
            QJsonArray robot_bullets;
            for (auto item : value.robot_bullets) robot_bullets.append(static_cast<double>(item));
            result.insert(QStringLiteral("robot_bullets"), robot_bullets);
        }
        if constexpr (std::is_same_v<T, domain::LogisticsData>) {
            if (value.remaining_economy) result.insert(QStringLiteral("remaining_economy"), static_cast<double>(*value.remaining_economy));
            if (value.total_economy_obtained) result.insert(QStringLiteral("total_economy_obtained"), QString::number(*value.total_economy_obtained));
            if (value.tech_level) result.insert(QStringLiteral("tech_level"), static_cast<double>(*value.tech_level));
            if (value.encryption_level) result.insert(QStringLiteral("encryption_level"), static_cast<double>(*value.encryption_level));
        }
        if constexpr (std::is_same_v<T, domain::RobotStaticData>) {
            if (value.connection_state) result.insert(QStringLiteral("connection_state"), static_cast<double>(*value.connection_state));
            if (value.field_state) result.insert(QStringLiteral("field_state"), static_cast<double>(*value.field_state));
            if (value.alive_state) result.insert(QStringLiteral("alive_state"), static_cast<double>(*value.alive_state));
            if (value.robot_id) result.insert(QStringLiteral("robot_id"), static_cast<double>(*value.robot_id));
            if (value.robot_type) result.insert(QStringLiteral("robot_type"), static_cast<double>(*value.robot_type));
            if (value.performance_system_shooter) result.insert(QStringLiteral("performance_system_shooter"), static_cast<double>(*value.performance_system_shooter));
            if (value.performance_system_chassis) result.insert(QStringLiteral("performance_system_chassis"), static_cast<double>(*value.performance_system_chassis));
            if (value.level) result.insert(QStringLiteral("level"), static_cast<double>(*value.level));
            if (value.max_health) result.insert(QStringLiteral("max_health"), static_cast<double>(*value.max_health));
            if (value.max_heat) result.insert(QStringLiteral("max_heat"), static_cast<double>(*value.max_heat));
            if (value.heat_cooldown_rate) result.insert(QStringLiteral("heat_cooldown_rate"), static_cast<double>(*value.heat_cooldown_rate));
            if (value.max_power) result.insert(QStringLiteral("max_power"), static_cast<double>(*value.max_power));
            if (value.max_buffer_energy) result.insert(QStringLiteral("max_buffer_energy"), static_cast<double>(*value.max_buffer_energy));
            if (value.max_chassis_energy) result.insert(QStringLiteral("max_chassis_energy"), static_cast<double>(*value.max_chassis_energy));
        }
        if constexpr (std::is_same_v<T, domain::RobotDynamicData>) {
            if (value.current_health) result.insert(QStringLiteral("current_health"), static_cast<double>(*value.current_health));
            if (value.current_heat) result.insert(QStringLiteral("current_heat"), static_cast<double>(*value.current_heat));
            if (value.last_projectile_fire_rate) result.insert(QStringLiteral("last_projectile_fire_rate"), static_cast<double>(*value.last_projectile_fire_rate));
            if (value.reserved) result.insert(QStringLiteral("reserved"), static_cast<double>(*value.reserved));
            if (value.current_buffer_energy) result.insert(QStringLiteral("current_buffer_energy"), static_cast<double>(*value.current_buffer_energy));
            if (value.current_experience) result.insert(QStringLiteral("current_experience"), static_cast<double>(*value.current_experience));
            if (value.experience_for_upgrade) result.insert(QStringLiteral("experience_for_upgrade"), static_cast<double>(*value.experience_for_upgrade));
            if (value.total_projectiles_fired) result.insert(QStringLiteral("total_projectiles_fired"), static_cast<double>(*value.total_projectiles_fired));
            if (value.remaining_ammo) result.insert(QStringLiteral("remaining_ammo"), static_cast<double>(*value.remaining_ammo));
            if (value.is_out_of_combat) result.insert(QStringLiteral("is_out_of_combat"), *value.is_out_of_combat);
            if (value.out_of_combat_countdown) result.insert(QStringLiteral("out_of_combat_countdown"), static_cast<double>(*value.out_of_combat_countdown));
            if (value.can_remote_heal) result.insert(QStringLiteral("can_remote_heal"), *value.can_remote_heal);
            if (value.can_remote_ammo) result.insert(QStringLiteral("can_remote_ammo"), *value.can_remote_ammo);
        }
        if constexpr (std::is_same_v<T, domain::RobotInjuryData>) {
            if (value.total_damage) result.insert(QStringLiteral("total_damage"), static_cast<double>(*value.total_damage));
            if (value.collision_damage) result.insert(QStringLiteral("collision_damage"), static_cast<double>(*value.collision_damage));
            if (value.small_projectile_damage) result.insert(QStringLiteral("small_projectile_damage"), static_cast<double>(*value.small_projectile_damage));
            if (value.large_projectile_damage) result.insert(QStringLiteral("large_projectile_damage"), static_cast<double>(*value.large_projectile_damage));
            if (value.dart_splash_damage) result.insert(QStringLiteral("dart_splash_damage"), static_cast<double>(*value.dart_splash_damage));
            if (value.module_offline_damage) result.insert(QStringLiteral("module_offline_damage"), static_cast<double>(*value.module_offline_damage));
            if (value.offline_damage) result.insert(QStringLiteral("offline_damage"), static_cast<double>(*value.offline_damage));
            if (value.penalty_damage) result.insert(QStringLiteral("penalty_damage"), static_cast<double>(*value.penalty_damage));
            if (value.server_kill_damage) result.insert(QStringLiteral("server_kill_damage"), static_cast<double>(*value.server_kill_damage));
            if (value.killer_id) result.insert(QStringLiteral("killer_id"), static_cast<double>(*value.killer_id));
        }
        if constexpr (std::is_same_v<T, domain::RobotModuleData>) {
            if (value.power_manager) result.insert(QStringLiteral("power_manager"), static_cast<double>(*value.power_manager));
            if (value.rfid) result.insert(QStringLiteral("rfid"), static_cast<double>(*value.rfid));
            if (value.light_strip) result.insert(QStringLiteral("light_strip"), static_cast<double>(*value.light_strip));
            if (value.small_shooter) result.insert(QStringLiteral("small_shooter"), static_cast<double>(*value.small_shooter));
            if (value.big_shooter) result.insert(QStringLiteral("big_shooter"), static_cast<double>(*value.big_shooter));
            if (value.uwb) result.insert(QStringLiteral("uwb"), static_cast<double>(*value.uwb));
            if (value.armor) result.insert(QStringLiteral("armor"), static_cast<double>(*value.armor));
            if (value.video_transmission) result.insert(QStringLiteral("video_transmission"), static_cast<double>(*value.video_transmission));
            if (value.capacitor) result.insert(QStringLiteral("capacitor"), static_cast<double>(*value.capacitor));
            if (value.main_controller) result.insert(QStringLiteral("main_controller"), static_cast<double>(*value.main_controller));
            if (value.modular_42mm) result.insert(QStringLiteral("modular_42mm"), static_cast<double>(*value.modular_42mm));
        }
        if constexpr (std::is_same_v<T, domain::RobotRespawnData>) {
            if (value.is_pending_respawn) result.insert(QStringLiteral("is_pending_respawn"), *value.is_pending_respawn);
            if (value.total_respawn_progress) result.insert(QStringLiteral("total_respawn_progress"), qint64(*value.total_respawn_progress));
            if (value.current_respawn_progress) result.insert(QStringLiteral("current_respawn_progress"), qint64(*value.current_respawn_progress));
            if (value.can_free_respawn) result.insert(QStringLiteral("can_free_respawn"), *value.can_free_respawn);
            if (value.gold_cost_for_respawn) result.insert(QStringLiteral("gold_cost_for_respawn"), qint64(*value.gold_cost_for_respawn));
            if (value.can_pay_for_respawn) result.insert(QStringLiteral("can_pay_for_respawn"), *value.can_pay_for_respawn);
        }
        if constexpr (std::is_same_v<T, domain::GlobalSpecialMechanismData>) {
            QJsonArray ids, seconds;
            for (const auto &timer : value.timers) {
                ids.append(qint64(timer.id));
                seconds.append(timer.seconds);
            }
            result.insert(QStringLiteral("mechanism_id"), ids);
            result.insert(QStringLiteral("mechanism_time_sec"), seconds);
        }
        if constexpr (std::is_same_v<T, domain::EventData>) {
            if (value.event_id) result.insert(QStringLiteral("event_id"), *value.event_id);
            if (value.param) result.insert(QStringLiteral("param"), QString::fromStdString(*value.param));
        }
        if constexpr (std::is_same_v<T, domain::SentryStatusSync>) {
            if (value.posture_id) result.insert(QStringLiteral("posture_id"), qint64(*value.posture_id));
            if (value.is_weakened) result.insert(QStringLiteral("is_weakened"), *value.is_weakened);
            if (value.is_powered) result.insert(QStringLiteral("is_powered"), *value.is_powered);
        }
        if constexpr (std::is_same_v<T, domain::DartSelectTargetStatusSync>) {
            if (value.target_id) result.insert(QStringLiteral("target_id"), qint64(*value.target_id));
            if (value.open) result.insert(QStringLiteral("open"), qint64(*value.open));
        }
        if constexpr (std::is_same_v<T, domain::SentryCtrlResult>) {
            if (value.command_id) result.insert(QStringLiteral("command_id"), qint64(*value.command_id));
            if (value.result_code) result.insert(QStringLiteral("result_code"), qint64(*value.result_code));
        }
        if constexpr (std::is_same_v<T, domain::RobotPerformanceSelectionSync>) {
            if (value.shooter) result.insert(QStringLiteral("shooter"), qint64(*value.shooter));
            if (value.chassis) result.insert(QStringLiteral("chassis"), qint64(*value.chassis));
            if (value.sentry_control) result.insert(QStringLiteral("sentry_control"), qint64(*value.sentry_control));
        }
        if constexpr (std::is_same_v<T, domain::RuneStatusSync>) {
            if (value.rune_status) result.insert(QStringLiteral("rune_status"), qint64(*value.rune_status));
            if (value.activated_arms) result.insert(QStringLiteral("activated_arms"), qint64(*value.activated_arms));
            if (value.average_rings) result.insert(QStringLiteral("average_rings"), static_cast<double>(*value.average_rings));
        }
        return result;
    }, message);
}

QString staticRoleName(const domain::RobotStaticData &message)
{
    const auto role = message.role();
    if (!role) return QStringLiteral("未知");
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

void checkEvents()
{
    const auto topic = QStringLiteral("Event");
    const auto *contract = protocol::contractFor(topic);
    check(contract && contract->frequencyHz == 0 && contract->maximumQos == 1, "Event is triggered, QoS <= 1");

    // §2.2.7 puts the eliminated robot first, including in the "1,101" example.
    const struct EliminationFixture { const char *hex; unsigned victim; unsigned winner; } eliminations[] = {
        {"08011205312c313031", 1, 101}, {"080112053130312c31", 101, 1},
        {"0801120630342c313035", 4, 105}, {"080112063131312c3130", 111, 10},
    };
    for (const auto &fixture : eliminations) {
        const auto event = decoded<domain::EventData>("Event", fixture.hex);
        const auto pair = event.elimination();
        check(pair && pair->victim.id == fixture.victim && pair->winner.id == fixture.winner,
              "decode both absolute robot IDs in wire order");
        check(protocol::encode(event).payload == QByteArray::fromHex(fixture.hex), "preserve original elimination bytes");
    }
    for (const auto param : {"", "1", "1,", ",101", "1,101,3", "1,0", "0,1", "2,101", "1,102",
                             "1,112", "4294967296,1", "1, 101", "1,101x", "1，101", "-1,101"}) {
        const auto invalid = protocol::encode(domain::EventData{1, param});
        check(invalid.error.contains(QStringLiteral("两个机器人编号")), "reject incomplete or invalid elimination pair");
    }

    // §2.2.7: the destroyed outpost ID is an absolute ID encoded as text.
    const struct OutpostFixture { const char *hex; const char *param; domain::Team team; } outposts[] = {
        {"080212023131", "11", domain::Team::Red},
        {"08021203313131", "111", domain::Team::Blue},
    };
    for (const auto &fixture : outposts) {
        const auto event = decoded<domain::EventData>("Event", fixture.hex);
        check(event.event_id == 2 && event.param == fixture.param && event.destroyedOutpostTeam() == fixture.team
              && !event.positionControl(), "destroyed outpost decoded as its absolute team");
        const auto encoded = protocol::encode(event);
        check(encoded.topic == topic && encoded.payload == QByteArray::fromHex(fixture.hex),
              "outpost destruction encoding matches fixed bytes");
    }

    // §2.2.7: event 12 has no argument. Preserve the optional string's presence.
    for (auto hex : {"080c", "080c1200"}) {
        const auto event = decoded<domain::EventData>("Event", hex);
        check(event.isOpponentOutpostStop() && event.param.has_value() == (QByteArray(hex) == "080c1200")
              && !event.destroyedOutpostTeam(), "accept absent or explicitly empty stop parameter");
        check(protocol::encode(event).payload == QByteArray::fromHex(hex), "preserve stop notification bytes");
    }
    check(!protocol::encode(domain::EventData{12, "111"}).error.isEmpty(),
          "a stop notification cannot carry an absolute outpost ID");
    check(decoded<domain::EventData>("Event", "080c1801").isOpponentOutpostStop(),
          "unrelated unknown fields do not change a valid stop notification");

    // §2.2.7: event 13 is a no-argument notification, not a periodic base state.
    for (auto hex : {"080d", "080d1200"}) {
        const auto event = decoded<domain::EventData>("Event", hex);
        check(event.isOpponentBaseArmorOpen() && event.param.has_value() == (QByteArray(hex) == "080d1200")
              && !event.isBaseChange() && !event.isOpponentOutpostStop(),
              "armor opening preserves optional presence and is separate from position control");
        check(protocol::encode(event).payload == QByteArray::fromHex(hex), "preserve armor-opening bytes");
    }
    check(!protocol::encode(domain::EventData{13, "110"}).error.isEmpty(),
          "armor opening cannot carry an invented base ID");
    check(decoded<domain::EventData>("Event", "080d1801").isOpponentBaseArmorOpen(),
          "unrelated future fields do not change a valid armor notification");

    // §2.2.7 defines no event-14 argument semantics; this slice accepts omitted/empty.
    for (auto hex : {"080e", "080e1200"}) {
        const auto event = decoded<domain::EventData>("Event", hex);
        check(event.isHeavyBufferEntry() && event.param.has_value() == (QByteArray(hex) == "080e1200")
              && !event.assemblyResult() && !event.isOpponentOutpostStop(),
              "buffer entry keeps optional presence and is distinct from buffer expiry");
        check(protocol::encode(event).payload == QByteArray::fromHex(hex), "preserve buffer-entry bytes");
    }
    check(!protocol::encode(domain::EventData{14, "15"}).error.isEmpty(),
          "buffer entry cannot invent a countdown parameter");
    check(decoded<domain::EventData>("Event", "080e1801").isHeavyBufferEntry(),
          "unrelated future fields do not change a valid buffer-entry notification");

    // §2.2.7: each assembly outcome is a single decimal digit in string field 2.
    using Assembly = domain::AssemblyResult;
    const struct AssemblyFixture { const char *hex; Assembly result; } assemblyResults[] = {
        {"080f120130", Assembly::Success}, {"080f120131", Assembly::PulledOut},
        {"080f120132", Assembly::Timeout}, {"080f120133", Assembly::AwayFromAssemblyArea},
        {"080f120134", Assembly::HeavyRobotDefeated}, {"080f120135", Assembly::LevelFourCooperationTimeout},
        {"080f120136", Assembly::VoluntaryExit}, {"080f120137", Assembly::EnergyUnitMissing},
        {"080f120138", Assembly::BufferExpired},
    };
    for (const auto &fixture : assemblyResults) {
        const auto event = decoded<domain::EventData>("Event", fixture.hex);
        check(event.assemblyResult() == fixture.result, "decode assembly result according to the event table");
        check(protocol::encode(event).payload == QByteArray::fromHex(fixture.hex), "preserve assembly result bytes");
    }
    check(!protocol::encode(domain::EventData{15, "9"}).error.isEmpty(), "reject an undefined assembly result");
    check(decoded<domain::EventData>("Event", "080f1201301801").assemblyResult() == Assembly::Success,
          "ignore unrelated future fields on an assembly result");

    // §2.2.7 defines no argument semantics for event 16.
    for (auto hex : {"0810", "08101200"}) {
        const auto event = decoded<domain::EventData>("Event", hex);
        check(event.isModularLauncherInstalled() && event.param.has_value() == (QByteArray(hex) == "08101200")
              && !event.assemblyResult(), "installation notification preserves optional presence");
        check(protocol::encode(event).payload == QByteArray::fromHex(hex), "preserve installation notification bytes");
    }
    check(!protocol::encode(domain::EventData{16, "1"}).error.isEmpty(),
          "installation notification cannot carry an invented robot ID");
    check(decoded<domain::EventData>("Event", "08101801").isModularLauncherInstalled(),
          "unrelated future fields do not change a valid installation notification");

    // §2.2.7 supplies "10,9.6"; the remaining fixed bytes exercise scoring boundaries.
    const struct ResultFixture { const char *hex; const char *param; unsigned arms; const char *rings; } results[] = {
        {"0803120631302c392e36", "10,9.6", 10, "9.6"},
        {"08031203352c31", "5,1", 5, "1"},
        {"08031204362c3130", "6,10", 6, "10"},
        {"08031206372c382e3735", "7,8.75", 7, "8.75"},
        {"08031206382c31652b31", "8,1e+1", 8, "10"},
        {"08031206352c2b392e36", "5,+9.6", 5, "9.6"},
        {"08031207372c3936452d31", "7,96E-1", 7, "9.6"},
        {"08031217382c312e30303030303030303030303030303030303031", "8,1.0000000000000000001", 8, "1.0000000000000000001"},
        {"08031217362c392e39393939393939393939393939393939393939", "6,9.9999999999999999999", 6, "9.9999999999999999999"},
    };
    for (const auto &fixture : results) {
        const auto event = decoded<domain::EventData>("Event", fixture.hex);
        const auto result = event.largeRuneResult();
        check(event.param == fixture.param && result && result->activatedArms == fixture.arms
              && result->averageRings == fixture.rings && !event.activatedRune() && !event.positionControl(),
              "large rune result requires both values from the same report");
        check(protocol::encode(event).payload == QByteArray::fromHex(fixture.hex), "preserve original scoring text");
    }
    for (auto param : {"", "9", "9,", ",8", "9,8,1", "5，9.6", "4,9.6", "11,9.6", "5.5,9",
                       "5,0.99", "5,10.01", "5,nan", "5,inf", "5,1e999", "5,8.5x", "5, 9",
                       "5,10.0000000000000000001", "5,.99999999999999999999", "5,10e+-1"}) {
        const auto bad = protocol::encode(domain::EventData{3, param});
        check(!bad.error.isEmpty(), "reject malformed or out-of-range scoring pair");
    }
    // Independent §2.2.7 wire samples. For event 4 field 2 carries one digit as text.
    const struct RuneFixture { const char *hex; const char *param; domain::RuneSize size; } runes[] = {
        {"0804120131", "1", domain::RuneSize::Small},
        {"0804120132", "2", domain::RuneSize::Large},
    };
    for (const auto &fixture : runes) {
        const auto event = decoded<domain::EventData>("Event", fixture.hex);
        check(event.event_id == 4 && event.param == fixture.param && event.activatedRune() == fixture.size
              && !event.positionControl(), "rune type matches the activation event");
        const auto encoded = protocol::encode(event);
        check(encoded.topic == topic && encoded.payload == QByteArray::fromHex(fixture.hex),
              "rune activation encoding matches fixed bytes");
    }
    using Control = domain::PositionControl;
    const struct Fixture { const char *hex; int id; const char *param; Control control; } fixtures[] = {
        {"0805120131", 5, "1", Control::RedTemporary}, {"0806120131", 6, "1", Control::RedTemporary},
        {"0805120132", 5, "2", Control::RedFull},      {"0806120132", 6, "2", Control::RedFull},
        {"0805120133", 5, "3", Control::BlueTemporary},{"0806120133", 6, "3", Control::BlueTemporary},
        {"0805120134", 5, "4", Control::BlueFull},     {"0806120134", 6, "4", Control::BlueFull},
        {"0807120131", 7, "1", Control::RedFull},      {"0808120131", 8, "1", Control::BlueFull},
        {"0807120132", 7, "2", Control::BlueTemporary},{"0808120132", 8, "2", Control::RedTemporary},
    };
    for (const auto &fixture : fixtures) {
        const auto bytes = QByteArray::fromHex(fixture.hex);
        const auto parsed = protocol::decode(topic, bytes);
        check(parsed.message.has_value(), "position fixture decodes");
        const auto &event = std::get<domain::EventData>(*parsed.message);
        check(event.event_id == fixture.id && event.param == fixture.param
              && event.positionControl() == fixture.control && !event.activatedRune(), "position and control match event-specific table");
        const auto encoded = protocol::encode(event);
        check(encoded.topic == topic && encoded.payload == bytes, "position event encoding matches fixed bytes");
    }
    for (auto hex : {"", "120134", "0801", "08011200", "08011202312c", "08011203312c30", "08011001", "08011205312c31",
                     "0802", "08021200", "080212023130", "08021203313130",
                     "080c120131", "080c120120", "080c120100", "080c1000", "080c12001000", "080c1201",
                     "080e120131", "080e120120", "080e120100", "080e1000", "080e12001000", "080e10001200", "080e1201",
                     "080d120131", "080d120120", "080d120100", "080d1000", "080d12001000", "080d10001200", "080d1201",
                     "08021203303131", "08021203313120", "0802120531312c3131", "0802100b", "080212033131",
                     "0805", "08061200", "0805120130", "0806120135",
                     "080612023031", "080512023120", "08051203312c32", "08051003", "0806120231",
                     "0807", "0808", "08071200", "0808120130", "0807120133", "0808120134",
                     "080712023031", "080812023220", "08071002", "0808120232",
                     "0804", "08041200", "0804120130", "0804120133", "080412023031",
                     "080412023220", "08041203312c32", "08041001", "0804120231",
                     "080f", "080f1200", "080f120139", "080f12022d31", "080f12023030", "080f1201321002",
                     "080f1002", "080f12023220", "080f1203efbc92", "080f1201",
                     "0810120131", "0810120120", "0810120100", "08101000", "081012001000", "081010001200", "08101201",
                     "0803", "08031200", "08031005", "08031203352c", "08031203342c31", "08031204352c3131",
                     "08031218352c31302e30303030303030303030303030303030303031", // above 10
                     "08031217352c2e3939393939393939393939393939393939393939", // below 1
                     "08031208352c3130652b2d31"}) {
        const auto rejected = protocol::decode(topic, QByteArray::fromHex(hex));
        check(!rejected.message && !rejected.error.isEmpty(), "reject missing, invalid or truncated event fields");
    }
    const auto invalid = protocol::encode(domain::EventData{5, "1,2"});
    check(!invalid.error.isEmpty() && invalid.error.contains(QStringLiteral("1,2")), "retain invalid parameter in diagnostic");
    const auto oversized = protocol::encode(domain::EventData{5, std::string(10000, 'x')});
    check(oversized.error.contains(QStringLiteral("已截断")) && oversized.error.contains(QStringLiteral("10000"))
          && oversized.error.size() < 200, "bound invalid parameter preview");
    const auto unknown = decoded<domain::EventData>("Event", "08ffffffffffffffffff011203312c32");
    check(unknown.event_id == -1 && unknown.param == "1,2" && !unknown.positionControl(), "retain signed unknown event and original parameter");
    const auto noParam = decoded<domain::EventData>("Event", "080a");
    check(!noParam.param && !noParam.positionControl(), "another event may omit its parameter");
}

void checkStaticMaxHealth()
{
    // Communication §2.2.10: max_health is optional uint32, field 9 (tag 0x48).
    const struct Fixture { const char *hex; std::optional<std::uint32_t> points; } cases[] = {
        {"200348c801", 200}, {"20674800", 0}, {"20675001", std::nullopt},
        {"200348ffffffff0f", std::numeric_limits<std::uint32_t>::max()},
    };
    for (const auto &fixture : cases) {
        const auto data = decoded<domain::RobotStaticData>("RobotStaticStatus", fixture.hex);
        check(data.max_health == fixture.points, "max_health presence or value changed");
        check(protocol::encode(data).payload == QByteArray::fromHex(fixture.hex), "max_health wire round trip");
    }
    for (const char *hex : {"20034a0101", "206748014a00", "2003488080808010",
                            "20674880808080104801", "20034880808080808080808002", "20674880"}) {
        const auto result = protocol::decode(QStringLiteral("RobotStaticStatus"), QByteArray::fromHex(hex));
        check(!result.message && !result.error.isEmpty(), "invalid max_health must reject the whole report");
    }
}

void checkStaticMaxHeat()
{
    // §2.2.10: field 10 uses varint (0x50), between health and a float.
    const struct Fixture { const char *hex; std::optional<std::uint32_t> limit; } cases[] = {
        {"200348c80150285d00004041", 40}, {"20675000", 0}, {"200348005d00004041", std::nullopt},
        {"206750ffffffff0f", std::numeric_limits<std::uint32_t>::max()},
    };
    for (const auto &fixture : cases) {
        const auto data = decoded<domain::RobotStaticData>("RobotStaticStatus", fixture.hex);
        check(data.max_heat == fixture.limit, "max_heat presence or value changed");
        check(protocol::encode(data).payload == QByteArray::fromHex(fixture.hex), "max_heat wire round trip");
    }
    const auto correction = decoded<domain::RobotStaticData>("RobotStaticStatus", "200350285068");
    check(correction.max_heat == 104, "last valid max_heat must win");
    for (const char *hex : {"2003520101", "206750015200", "2003508080808010",
                            "20675080808080105001", "20035080808080808080808002", "20675080"}) {
        const auto result = protocol::decode(QStringLiteral("RobotStaticStatus"), QByteArray::fromHex(hex));
        check(!result.message && !result.error.isEmpty(), "invalid max_heat must reject the whole report");
    }
}

void checkStaticCooldownRate()
{
    // §2.2.10: optional field 11, tag 0x5d followed by one little-endian binary32.
    const struct Fixture { const char *hex; std::optional<float> rate; } cases[] = {
        {"200350285d000046416001", 12.375f}, {"20675d00000000", 0.0f},
        {"200350286001", std::nullopt}, {"20675dcdcccc3d", 0.1f},
        {"20035d01000000", std::numeric_limits<float>::denorm_min()},
        {"20675dffff7f7f", std::numeric_limits<float>::max()}, {"20035d000000bf", -0.5f}
    };
    for (const auto &fixture : cases) {
        const auto data = decoded<domain::RobotStaticData>("RobotStaticStatus", fixture.hex);
        check(data.heat_cooldown_rate == fixture.rate, "cooldown presence or precision changed");
        check(protocol::encode(data).payload == QByteArray::fromHex(fixture.hex), "cooldown wire round trip");
    }
    const auto corrected = decoded<domain::RobotStaticData>("RobotStaticStatus", "5d000000005d00004641");
    check(corrected.heat_cooldown_rate == 12.375f, "last valid cooldown must win");
    for (const char *hex : {"5801", "5a0400004641", "5d000046", "5d0000807f", "5d000080ff",
                            "5d0000c07f", "5d0000807f5d00004641", "5d000046415800", "58005d00004641"}) {
        const auto result = protocol::decode(QStringLiteral("RobotStaticStatus"), QByteArray::fromHex(hex));
        check(!result.message && !result.error.isEmpty(), "invalid cooldown must reject the entire report");
    }
    for (const auto invalid : {std::numeric_limits<float>::infinity(), std::numeric_limits<float>::quiet_NaN()}) {
        domain::RobotStaticData data;
        data.heat_cooldown_rate = invalid;
        check(!protocol::encode(data).error.isEmpty(), "encoder accepted non-finite cooldown");
    }
}

void checkStaticMaxPower()
{
    // §2.2.10: tag 0x60, optional uint32, between cooldown and two energy limits.
    const struct Fixture { const char *hex; std::optional<std::uint32_t> watts; } cases[] = {
        {"20035d00004041602d683c7078", 45}, {"20676000", 0},
        {"2003683c7078", std::nullopt}, {"206760ffffffff0f", std::numeric_limits<std::uint32_t>::max()},
    };
    for (const auto &fixture : cases) {
        const auto data = decoded<domain::RobotStaticData>("RobotStaticStatus", fixture.hex);
        check(data.max_power == fixture.watts, "max_power presence or value changed");
        check(protocol::encode(data).payload == QByteArray::fromHex(fixture.hex), "max_power wire round trip");
    }
    const auto corrected = decoded<domain::RobotStaticData>("RobotStaticStatus", "6000602d800101");
    check(corrected.max_power == 45, "last valid power must win despite unrelated fields");
    for (const char *hex : {"2003620101", "206760016500000000", "200362006001", "2003608080808010",
                            "20676080808080106001", "20036080808080808080808002", "20676080"}) {
        const auto result = protocol::decode(QStringLiteral("RobotStaticStatus"), QByteArray::fromHex(hex));
        check(!result.message && !result.error.isEmpty(), "invalid max_power must reject the whole report");
    }
}

void checkStaticEnergyLimits()
{
    // §2.2.10: field 13 (0x68, J) and field 14 (0x70, raw) are independent.
    constexpr auto maximum = std::numeric_limits<std::uint32_t>::max();
    const struct Fixture { const char *hex; std::optional<std::uint32_t> buffer, chassis; } cases[] = {
        {"2003602d683c708901", 60, 137}, {"20676800", 0, std::nullopt},
        {"2003602d708901", std::nullopt, 137}, {"206768ffffffff0f", maximum, std::nullopt},
        {"20036050683470ac02", 52, 300}, {"20677000", std::nullopt, 0},
        {"200360506834", 52, std::nullopt}, {"206770ffffffff0f", std::nullopt, maximum},
    };
    for (const auto &fixture : cases) {
        const auto data = decoded<domain::RobotStaticData>("RobotStaticStatus", fixture.hex);
        check(data.max_buffer_energy == fixture.buffer, "max_buffer_energy presence or value changed");
        check(data.max_chassis_energy == fixture.chassis, "max_chassis_energy presence or value changed");
        check(protocol::encode(data).payload == QByteArray::fromHex(fixture.hex), "energy limits wire round trip");
    }
    const auto corrected = decoded<domain::RobotStaticData>("RobotStaticStatus", "683c7000800101680070ac02");
    check(corrected.max_buffer_energy == 0, "last valid buffer limit must win despite unrelated fields");
    check(corrected.max_chassis_energy == 300, "last valid chassis limit must win despite unrelated fields");
    for (const char *hex : {"20036a0101", "206768016d00000000", "20036a006801", "2003688080808010",
                            "20676880808080106801", "20036880808080808080808002", "20676880",
                            "2003720101", "206770017500000000", "200372007001", "2003708080808010",
                            "20677080808080107001", "20037080808080808080808002", "20677080"}) {
        const auto result = protocol::decode(QStringLiteral("RobotStaticStatus"), QByteArray::fromHex(hex));
        check(!result.message && !result.error.isEmpty(), "invalid energy limit must reject the whole report");
    }
}

void checkLastProjectileFireRate()
{
    // Communication §2.2.11, tag 0x1d. The simulator's input limits do not clamp received floats.
    const struct Fixture { const char *hex; std::optional<float> rate; } cases[] = {
        {"", std::nullopt}, {"15000048412000", std::nullopt}, {"1d00000000", 0.0f},
        {"1d00000080", -0.0f}, {"1d000000bf", -0.5f}, {"1dcdcccc3d", 0.1f},
        {"1d01000000", std::numeric_limits<float>::denorm_min()},
        {"1dffff7f7f", std::numeric_limits<float>::max()},
        {"08890115000048411d000056412000281b", 13.375f}
    };
    for (const auto &fixture : cases) {
        const auto data = decoded<domain::RobotDynamicData>("RobotDynamicStatus", fixture.hex);
        check(data.last_projectile_fire_rate == fixture.rate, "fire rate presence or precision changed");
        const auto encoded = protocol::encode(data);
        check(encoded.error.isEmpty() && encoded.topic == QStringLiteral("RobotDynamicStatus")
              && encoded.payload == QByteArray::fromHex(fixture.hex), "fire rate binary32 round trip");
    }
    // Unknown field 16 encloses nested tags, not top-level fire rates.
    for (const char *extension : {"800101", "8201051d0000807f", "830118011d0000c07f8401"}) {
        const auto wire = QByteArray::fromHex("1d00000000") + QByteArray::fromHex(extension)
            + QByteArray::fromHex("1d00005641");
        const auto result = protocol::decode(QStringLiteral("RobotDynamicStatus"), wire);
        check(result.message && std::get<domain::RobotDynamicData>(*result.message).last_projectile_fire_rate == 13.375f,
              "last valid rate must win across an unrelated extension");
    }
    for (const char *hex : {"1801", "190000000000000000", "1a0400004841", "1b1c", "1d000048",
                            "1d0000807f", "1d000080ff", "1d0000c07f", "1d0000c07f1d00004841",
                            "1d000048411801", "18011d00004841", "830118018c01"}) {
        const auto result = protocol::decode(QStringLiteral("RobotDynamicStatus"), QByteArray::fromHex(hex));
        check(!result.message && !result.error.isEmpty(), "a bad rate invalidates the entire dynamic report");
    }
    for (const auto invalid : {std::numeric_limits<float>::infinity(), -std::numeric_limits<float>::infinity(),
                               std::numeric_limits<float>::quiet_NaN()}) {
        domain::RobotDynamicData data;
        data.current_health = 100;
        data.last_projectile_fire_rate = invalid;
        const auto result = protocol::encode(data);
        check(!result.error.isEmpty() && result.payload.isEmpty(), "encoder accepted a non-finite fire rate");
    }
}

void checkCurrentHealth()
{
    const struct Fixture { const char *hex; std::optional<std::uint32_t> health; } cases[] = {
        {"088901281b6000", 137}, {"0800281b6000", 0}, {"281b6000", std::nullopt},
        {"08ffffffff0f281b6000", std::numeric_limits<std::uint32_t>::max()},
    };
    for (const auto &fixture : cases) {
        const auto data = decoded<domain::RobotDynamicData>("RobotDynamicStatus", fixture.hex);
        check(data.current_health == fixture.health && data.current_buffer_energy == 27
                  && data.can_remote_heal == false, "current health or independent readings changed");
        check(protocol::encode(data).payload == QByteArray::fromHex(fixture.hex), "current health wire round trip");
    }
    const auto corrected = decoded<domain::RobotDynamicData>("RobotDynamicStatus", "0800800101088901");
    check(corrected.current_health == 137, "last valid HP wins despite unrelated fields");
    for (const char *hex : {"0a0101", "08010d00000000", "0a000801", "088080808010",
                            "0880808080100801", "0880808080808080808002", "0880"}) {
        const auto result = protocol::decode(QStringLiteral("RobotDynamicStatus"), QByteArray::fromHex(hex));
        check(!result.message && !result.error.isEmpty(), "bad HP must reject the whole dynamic sample");
    }
}

void checkCurrentBufferEnergy()
{
    // §2.2.11: 0x20 is reserved, 0x28 is current energy, 0x30 is experience.
    const struct Fixture { const char *hex; std::optional<std::uint32_t> joules; } cases[] = {
        {"200028ac023011", 300}, {"200028003011", 0}, {"20003011", std::nullopt},
        {"200028ffffffff0f3011", std::numeric_limits<std::uint32_t>::max()},
    };
    for (const auto &fixture : cases) {
        const auto data = decoded<domain::RobotDynamicData>("RobotDynamicStatus", fixture.hex);
        check(data.reserved == 0 && data.current_buffer_energy == fixture.joules && data.current_experience == 17,
              "current energy presence, value or adjacent fields changed");
        check(protocol::encode(data).payload == QByteArray::fromHex(fixture.hex), "dynamic energy wire round trip");
    }
    const auto corrected = decoded<domain::RobotDynamicData>("RobotDynamicStatus", "2800800101281b");
    check(corrected.current_buffer_energy == 27, "last valid energy wins despite unrelated fields");
    for (const char *hex : {"2a0101", "28012d00000000", "2a002801", "288080808010",
                            "2880808080102801", "2880808080808080808002", "2880"}) {
        const auto result = protocol::decode(QStringLiteral("RobotDynamicStatus"), QByteArray::fromHex(hex));
        check(!result.message && !result.error.isEmpty(), "bad current energy must reject the whole report");
    }
}

void checkExperience()
{
    // §2.2.11: 27 J, current experience (0x30), experience still needed (0x38).
    constexpr auto maximum = std::numeric_limits<std::uint32_t>::max();
    const struct Fixture { const char *hex; std::optional<std::uint32_t> current, needed; } cases[] = {
        {"281b30a6043825", 550, 37}, {"281b30003825", 0, 37}, {"281b3825", std::nullopt, 37},
        {"281b30ffffffff0f3825", maximum, 37}, {"281b30a60438ac02", 550, 300},
        {"281b30a6043800", 550, 0}, {"281b30a604", 550, std::nullopt},
        {"281b30a60438ffffffff0f", 550, maximum}, {"281b", std::nullopt, std::nullopt},
    };
    for (const auto &fixture : cases) {
        const auto data = decoded<domain::RobotDynamicData>("RobotDynamicStatus", fixture.hex);
        check(data.current_buffer_energy == 27 && data.current_experience == fixture.current
                  && data.experience_for_upgrade == fixture.needed, "experience presence, value or neighbors changed");
        check(protocol::encode(data).payload == QByteArray::fromHex(fixture.hex), "experience wire round trip");
    }
    const auto corrected = decoded<domain::RobotDynamicData>("RobotDynamicStatus", "3000382580010130113800");
    check(corrected.current_experience == 17 && corrected.experience_for_upgrade == 0,
          "last valid occurrence of each experience field wins");
    for (const char *hex : {"320101", "30013500000000", "32003001", "308080808010",
                            "3080808080103001", "3080808080808080808002", "3080",
                            "3a0101", "38013d00000000", "3a003801", "388080808010",
                            "3880808080103801", "3880808080808080808002", "3880"}) {
        const auto result = protocol::decode(QStringLiteral("RobotDynamicStatus"), QByteArray::fromHex(hex));
        check(!result.message && !result.error.isEmpty(), "bad experience must reject the whole report");
    }
}

void checkDynamicCounts()
{
    // §2.2.11: cumulative count (0x40) and remaining allowance (0x48).
    constexpr auto maximum = std::numeric_limits<std::uint32_t>::max();
    const struct Fixture { const char *hex; std::optional<std::uint32_t> fired, remaining; } cases[] = {
        {"40254889016800", 37, 137}, {"402548006800", 37, 0}, {"40256800", 37, std::nullopt},
        {"402548ffffffff0f6800", 37, maximum}, {"40004889016800", 0, 137},
        {"4889016800", std::nullopt, 137}, {"40ffffffff0f4889016800", maximum, 137},
        {"6800", std::nullopt, std::nullopt},
    };
    for (const auto &fixture : cases) {
        const auto data = decoded<domain::RobotDynamicData>("RobotDynamicStatus", fixture.hex);
        check(data.total_projectiles_fired == fixture.fired && data.remaining_ammo == fixture.remaining
                  && data.can_remote_ammo == false, "dynamic counts or permission changed");
        check(protocol::encode(data).payload == QByteArray::fromHex(fixture.hex), "dynamic counts wire round trip");
    }
    const auto corrected = decoded<domain::RobotDynamicData>("RobotDynamicStatus", "48008001014811");
    check(corrected.remaining_ammo == 17 && !corrected.total_projectiles_fired,
          "last valid allowance wins without supplying a missing cumulative count");
    const auto counters = decoded<domain::RobotDynamicData>("RobotDynamicStatus", "402548890140004811");
    check(counters.total_projectiles_fired == 0 && counters.remaining_ammo == 17,
          "a smaller corrected total must replace the previous value independently");
    for (const char *hex : {"420101", "40014500000000", "42004001", "408080808010",
                            "4080808080104001", "4080808080808080808002", "4080",
                            "4a0101", "48014d00000000", "4a004801", "488080808010",
                            "4880808080104801", "4880808080808080808002", "4880"}) {
        const auto result = protocol::decode(QStringLiteral("RobotDynamicStatus"), QByteArray::fromHex(hex));
        check(!result.message && !result.error.isEmpty(), "bad dynamic count must reject the whole report");
    }
}

void checkOutOfCombat()
{
    // §2.2.11: flag, seconds and both permissions are independent.
    const struct Fixture {
        const char *hex;
        std::optional<bool> flag;
        std::optional<std::uint32_t> seconds;
        std::optional<bool> heal = true;
        std::optional<bool> ammo = false;
    } cases[] = {
        {"5001580660016800", true, 6}, {"5000580660016800", false, 6}, {"580660016800", std::nullopt, 6},
        {"5000580060016800", false, 0}, {"500060016800", false, std::nullopt},
        {"500058ffffffff0f60016800", false, std::numeric_limits<std::uint32_t>::max()},
        {"5000580660006800", false, 6, false}, {"500058066800", false, 6, std::nullopt},
        {"5000580660006801", false, 6, false, true}, {"500058066000", false, 6, false, std::nullopt},
        {"50005806", false, 6, std::nullopt, std::nullopt},
    };
    for (const auto &fixture : cases) {
        const auto data = decoded<domain::RobotDynamicData>("RobotDynamicStatus", fixture.hex);
        check(data.is_out_of_combat == fixture.flag && data.out_of_combat_countdown == fixture.seconds
                  && data.can_remote_heal == fixture.heal && data.can_remote_ammo == fixture.ammo,
              "combat flag, countdown or permissions changed");
        check(protocol::encode(data).payload == QByteArray::fromHex(fixture.hex), "combat status wire round trip");
    }
    const auto flag = decoded<domain::RobotDynamicData>("RobotDynamicStatus", "50018001015000");
    check(flag.is_out_of_combat == false && !flag.out_of_combat_countdown,
          "last valid flag wins without supplying a countdown");
    const auto corrected = decoded<domain::RobotDynamicData>("RobotDynamicStatus", "58008001015803");
    check(corrected.out_of_combat_countdown == 3 && !corrected.is_out_of_combat,
          "last valid countdown wins without supplying a missing flag");
    const auto heal = decoded<domain::RobotDynamicData>("RobotDynamicStatus", "600168016000");
    check(heal.can_remote_heal == false && heal.can_remote_ammo == true && !heal.is_out_of_combat,
          "last valid heal permission wins without supplying a missing flag");
    const auto ammo = decoded<domain::RobotDynamicData>("RobotDynamicStatus", "680060008001016801");
    check(ammo.can_remote_ammo == true && ammo.can_remote_heal == false && !ammo.is_out_of_combat,
          "last valid ammo permission wins independently of the other flags");
    for (const char *hex : {"520101", "50015500000000", "52005001", "5002", "50025000",
                            "50005002", "5080808080808080808002", "5080",
                            "5a0101", "58015d00000000", "5a005801", "588080808010",
                            "5880808080105801", "5880808080808080808002", "5880",
                            "620101", "60016500000000", "62006001", "6002", "60026000",
                            "60006002", "6080808080808080808002", "6080",
                            "6a0101", "68016d00000000", "6a006801", "6802", "68026800",
                            "68006802", "6880808080808080808002", "6880"}) {
        const auto result = protocol::decode(QStringLiteral("RobotDynamicStatus"), QByteArray::fromHex(hex));
        check(!result.message && !result.error.isEmpty(), "bad combat field must reject the whole report");
    }
}

domain::RuneStatusSync runeFixture()
{
    return {2, 4, 7.25f};
}

void checkRuneStatusSync()
{
    // RM27 Table 2-1 and §2.2.27: two optional varints and a little-endian fixed32 float.
    using Rune = domain::RuneStatusSync;
    constexpr auto topicName = "RuneStatusSync";
    const auto topic = QString::fromLatin1(topicName);
    const auto *contract = protocol::contractFor(topic);
    check(contract && contract->frequencyHz == 1 && contract->maximumQos == 1,
          "RuneStatusSync downlink at 1 Hz, maximum QoS 1");
    const auto verify = [&](const char *hex, const Rune &expected) {
        const auto value = decoded<Rune>(topicName, hex);
        check(value.rune_status == expected.rune_status && value.activated_arms == expected.activated_arms
              && value.average_rings == expected.average_rings, "RuneStatusSync raw values and field presence");
        const auto encoded = protocol::encode(value);
        check(encoded.topic == topic && encoded.error.isEmpty() && encoded.payload == QByteArray::fromHex(hex),
              "RuneStatusSync canonical bytes, including signed zero");
    };
    verify("", {});
    verify("0800", {0, {}, {}});
    verify("1000", {{}, 0, {}});
    verify("1d00000000", {{}, {}, 0.f});
    verify("08001000", {0, 0, {}});
    verify("08001d00000000", {0, {}, 0.f});
    verify("10001d00000000", {{}, 0, 0.f});
    verify("080010001d00000000", {0, 0, 0.f});
    verify("080210041d0000e840", runeFixture());
    // Context determines whether to display the average. Preserve the reported value here.
    verify("080110071d000040bf", {1, 7, -0.75f});
    verify("08031d00000080", {3, {}, -0.f});
    constexpr auto max = std::numeric_limits<std::uint32_t>::max();
    verify("08ffffffff0f10ffffffff0f1dffff7f7f", {max, max, std::numeric_limits<float>::max()});
    verify("1dffff7fff", {{}, {}, std::numeric_limits<float>::lowest()});
    verify("1d01000000", {{}, {}, std::numeric_limits<float>::denorm_min()});

    const auto repeated = decoded<Rune>(topicName, "080110031d0000803f 2201ff 23180124 1d0000e84010040802");
    check(repeated.rune_status == 2 && repeated.activated_arms == 4 && repeated.average_rings == 7.25f,
          "last valid rune fields win across opaque bytes and grouped extensions");

    // A later valid value must not hide a bad wire type, uint32 overflow or non-finite float.
    for (const auto *hex : {"0d000000000802", "12001004", "18001d0000e840",
                            "0880808080100802", "1080808080101004",
                            "1d0000807f1d0000e840", "1d000080ff1d0000e840", "1d0000c07f1d0000e840",
                            "10040880", "08021080", "080210041d0000e8", "08022202ff"}) {
        const auto bad = protocol::decode(topic, QByteArray::fromHex(hex));
        check(!bad.message && !bad.error.isEmpty(), "invalid RuneStatusSync must not yield partial data");
    }
    for (const float invalid : {std::numeric_limits<float>::quiet_NaN(), std::numeric_limits<float>::infinity(),
                                -std::numeric_limits<float>::infinity()}) {
        const auto encoded = protocol::encode(Rune{2, 4, invalid});
        check(!encoded.error.isEmpty() && encoded.topic.isEmpty() && encoded.payload.isEmpty(),
              "refuse to encode a non-finite rune average");
    }
}

void selfTest()
{
    checkRuneStatusSync();
    checkEvents();
    checkStaticMaxHealth();
    checkStaticMaxHeat();
    checkStaticCooldownRate();
    checkStaticMaxPower();
    checkStaticEnergyLimits();
    checkCurrentHealth();
    checkLastProjectileFireRate();
    checkCurrentBufferEnergy();
    checkExperience();
    checkDynamicCounts();
    checkOutOfCombat();
    // Hand-calculated wire bytes, independently checked against the PDF.
    const auto game = decoded<domain::GameData>("GameStatus", "280430c1023806400048ff0150ff01");
    check(game.current_stage == 4 && game.stage_countdown_sec == 321, "stage/countdown field numbers");
    check(game.stage_elapsed_sec == 6 && game.is_paused && !*game.is_paused, "elapsed/false presence");
    check(game.game_result == 255 && game.end_reason == 255 && !game.current_round, "unset vs result sentinel");
    const auto dynamic = decoded<domain::RobotDynamicData>("RobotDynamicStatus", "08c10215000048414863");
    check(dynamic.current_health == 321 && dynamic.current_heat == 12.5f, "health and float heat");
    check(dynamic.remaining_ammo == 99 && !dynamic.reserved, "ammo is field 9, field 4 reserved");
    const auto stat = decoded<domain::RobotStaticData>("RobotStaticStatus", "206748d80450f001");
    check(stat.robot_id == 103 && stat.max_health == 600 && stat.max_heat == 240, "static ID/limits");
    const auto unit = decoded<domain::GlobalUnitData>("GlobalUnitStatus", "5a08010203040506070862060b16212c3742");
    check(unit.robot_health == std::vector<std::uint32_t>({1,2,3,4,5,6,7,8}), "eight health slots");
    check(unit.robot_bullets == std::vector<std::int32_t>({11,22,33,44,55,66}), "P-002 six bullet slots");
    const auto logistics = decoded<domain::LogisticsData>("GlobalLogisticsStatus", "080010ffffffffffffffffff01");
    check(logistics.remaining_economy == 0 && logistics.total_economy_obtained == std::numeric_limits<std::uint64_t>::max(),
          "zero economy presence and full uint64 precision");

    for (auto topic : {"GameStatus", "GlobalUnitStatus", "GlobalLogisticsStatus", "RobotStaticStatus",
                       "RobotDynamicStatus", "RobotModuleStatus", "RobotInjuryStat", "RobotRespawnStatus",
                       "GlobalSpecialMechanism"}) {
        const auto empty = protocol::decode(QString::fromLatin1(topic), {});
        check(empty.message.has_value(), "empty protobuf is valid but unknown");
        const auto encoded = protocol::encode(*empty.message);
        check(encoded.error.isEmpty() && encoded.payload.isEmpty(), "empty stays empty");
        check(protocol::contractFor(QString::fromLatin1(topic))->maximumQos == 1, "QoS maximum 1");
    }
    check(!protocol::decode(QStringLiteral("GameStatus"), QByteArray::fromHex("3080")).message, "reject truncated varint");
    check(!protocol::decode(QStringLiteral("GameStatus"), QByteArray::fromHex("00")).message, "reject invalid field zero");
    check(!protocol::decode(QStringLiteral("NotATopic"), {}).message, "reject unsupported topic");
    check(!protocol::decode(QStringLiteral("GlobalUnitStatus"), QByteArray::fromHex("5a0101")).message, "reject wrong health length");
    check(!protocol::decode(QStringLiteral("GlobalUnitStatus"), QByteArray::fromHex("620101")).message, "reject wrong bullets length");
    check(!protocol::decode(QStringLiteral("RobotDynamicStatus"), QByteArray::fromHex("150000c07f")).message, "reject NaN heat");
    const auto future = decoded<domain::GameData>("GameStatus", "288407980607");
    check(future.current_stage == 900, "preserve unknown stage, accept unknown protobuf fields");

    // PDF §2.2.6. Field 2 uses int32 (sign-extended varints).
    const char timerBytes[] = "0a03050403120c07feffffffffffffffff0100";
    const auto mechanisms = decoded<domain::GlobalSpecialMechanismData>("GlobalSpecialMechanism", timerBytes);
    const auto &timers = mechanisms.timers;
    check(timers.size() == 3 && timers[0].id == 5 && timers[0].seconds == 7
          && timers[1].id == 4 && timers[1].seconds == -2 && timers[2].id == 3 && timers[2].seconds == 0,
          "pair mechanism timers in received order and preserve their signs");
    const auto encodedTimers = protocol::encode(mechanisms);
    check(encodedTimers.topic == QStringLiteral("GlobalSpecialMechanism") && encodedTimers.error.isEmpty()
          && encodedTimers.payload == QByteArray::fromHex(timerBytes), "mechanism fixed bytes encode");
    const auto unpacked = decoded<domain::GlobalSpecialMechanismData>("GlobalSpecialMechanism", "0809100208091003");
    check(unpacked.timers.size() == 2 && unpacked.timers[0].id == 9 && unpacked.timers[0].seconds == 2
          && unpacked.timers[1].id == 9 && unpacked.timers[1].seconds == 3,
          "unknown IDs and duplicate entries survive unpacked wire format");
    for (auto hex : {"0a0101", "120100", "0a02030412010a", "0a010312020708", "0a020304120280"}) {
        check(!protocol::decode(QStringLiteral("GlobalSpecialMechanism"), QByteArray::fromHex(hex)).message,
              "mismatched or truncated mechanism arrays discarded as a whole");
    }
    check(protocol::contractFor(QStringLiteral("GlobalSpecialMechanism"))->frequencyHz == 1,
          "global mechanism at 1 Hz");

    // PDF §2.2.8. The server's single-life sample carries all ten independent fields.
    const char injuryBytes[] = "08ac02100118022003280430053806400748085000";
    const auto injury = decoded<domain::RobotInjuryData>("RobotInjuryStat", injuryBytes);
    check(injury.total_damage == 300 && injury.collision_damage == 1 && injury.small_projectile_damage == 2
          && injury.large_projectile_damage == 3 && injury.dart_splash_damage == 4 && injury.module_offline_damage == 5
          && injury.offline_damage == 6 && injury.penalty_damage == 7 && injury.server_kill_damage == 8
          && injury.killer_id == 0, "ten injury fields including explicit undetected killer");
    const auto injuryEncoded = protocol::encode(injury);
    check(injuryEncoded.topic == QStringLiteral("RobotInjuryStat") && injuryEncoded.error.isEmpty()
          && injuryEncoded.payload == QByteArray::fromHex(injuryBytes), "injury fixed bytes encode");
    const auto injuriesOnly = decoded<domain::RobotInjuryData>("RobotInjuryStat", "08ffffffff0f980601");
    check(injuriesOnly.total_damage == std::numeric_limits<std::uint32_t>::max() && !injuriesOnly.killer_id,
          "injury uint32 limit and absent killer survive unknown fields");
    check(!protocol::decode(QStringLiteral("RobotInjuryStat"), QByteArray::fromHex("08075080")).message,
          "incomplete killer varint rejects the entire injury sample");
    check(protocol::contractFor(QStringLiteral("RobotInjuryStat"))->frequencyHz == 1, "injury statistics at 1 Hz");

    // §2.2.9. Independently calculated bytes include a present false and a multi-byte gold cost.
    const char respawnBytes[] = "0801100a1803200028ac023001";
    const auto respawn = decoded<domain::RobotRespawnData>("RobotRespawnStatus", respawnBytes);
    check(respawn.is_pending_respawn == true && respawn.total_respawn_progress == 10
          && respawn.current_respawn_progress == 3 && respawn.can_free_respawn == false
          && respawn.gold_cost_for_respawn == 300 && respawn.can_pay_for_respawn == true,
          "six optional respawn fields in protocol order");
    const auto respawnEncoded = protocol::encode(respawn);
    check(respawnEncoded.topic == QStringLiteral("RobotRespawnStatus") && respawnEncoded.error.isEmpty()
          && respawnEncoded.payload == QByteArray::fromHex(respawnBytes), "respawn fixed bytes encode");
    const auto partial = decoded<domain::RobotRespawnData>("RobotRespawnStatus", "100018ffffffff0f3000980601");
    check(partial.total_respawn_progress == 0 && partial.current_respawn_progress == 0xffffffffu
          && partial.can_pay_for_respawn == false && !partial.can_free_respawn
          && !partial.gold_cost_for_respawn && !partial.is_pending_respawn, "respawn zeros, maximum and missing fields");
    check(!protocol::decode(QStringLiteral("RobotRespawnStatus"), QByteArray::fromHex("08012880")).message,
          "truncated respawn discarded as a whole");
    check(protocol::contractFor(QStringLiteral("RobotRespawnStatus"))->frequencyHz == 1, "respawn at 1 Hz");

    const auto module = decoded<domain::RobotModuleData>("RobotModuleStatus", "08001001180220002801300238004001480250005801");
    check(module.power_manager == 0 && module.rfid == 1 && module.light_strip == 2
          && module.small_shooter == 0 && module.big_shooter == 1 && module.uwb == 2
          && module.armor == 0 && module.video_transmission == 1 && module.capacitor == 2
          && module.main_controller == 0 && module.modular_42mm == 1, "eleven module field numbers and independent values");
    const auto moduleEncoded = protocol::encode(module);
    check(moduleEncoded.error.isEmpty() && moduleEncoded.payload.toHex() == "08001001180220002801300238004001480250005801",
          "module fixed bytes roundtrip");
    const auto moduleZero = decoded<domain::RobotModuleData>("RobotModuleStatus", "5800");
    check(moduleZero.modular_42mm == 0 && !moduleZero.armor && !moduleZero.power_manager,
          "permission zero present and missing modules stay missing");
    for (int field = 1; field <= 11; ++field) {
        QByteArray invalid;
        invalid.append(static_cast<char>(field << 3));
        invalid.append(static_cast<char>(field == 11 ? 2 : 3));
        check(!protocol::decode(QStringLiteral("RobotModuleStatus"), invalid).message,
              "module invalid enum must reject the entire sample");
    }
    auto invalidPermission = module;
    invalidPermission.modular_42mm = 2;
    check(!protocol::encode(invalidPermission).error.isEmpty(), "encoder rejects permission 2");
    check(!protocol::decode(QStringLiteral("RobotModuleStatus"), QByteArray::fromHex("5880")).message,
          "module truncated varint rejected");
    const auto moduleFuture = decoded<domain::RobotModuleData>("RobotModuleStatus", "3801980601");
    check(moduleFuture.armor == 1, "unknown protobuf fields do not create extra armor states");
    check(protocol::contractFor(QStringLiteral("RobotModuleStatus"))->frequencyHz == 1,
          "module frequency is 1 Hz");

    domain::GameData signedTime;
    signedTime.stage_countdown_sec = -1;
    signedTime.stage_elapsed_sec = std::numeric_limits<std::int32_t>::min();
    auto encoded = protocol::encode(signedTime);
    auto result = protocol::decode(encoded.topic, encoded.payload);
    check(result.message && std::get<domain::GameData>(*result.message).stage_countdown_sec == -1
          && std::get<domain::GameData>(*result.message).stage_elapsed_sec == std::numeric_limits<std::int32_t>::min(),
          "signed time preserved");

    domain::GlobalUnitData signedAmmo;
    signedAmmo.robot_bullets = {-1,0,1,2,3,std::numeric_limits<std::int32_t>::min()};
    encoded = protocol::encode(signedAmmo);
    result = protocol::decode(encoded.topic, encoded.payload);
    check(result.message && std::get<domain::GlobalUnitData>(*result.message).robot_bullets == signedAmmo.robot_bullets,
          "signed cumulative ammo preserved");
    domain::RobotStaticData unknownType;
    unknownType.robot_type = 900;
    encoded = protocol::encode(unknownType);
    result = protocol::decode(encoded.topic, encoded.payload);
    check(result.message && std::get<domain::RobotStaticData>(*result.message).robot_type == 900, "P-003 raw type preserved");
    check(!std::get<domain::RobotStaticData>(*result.message).role(), "unknown type remains unknown");

    // P-003: independently checked against the two appendices and RM26 code.
    for (std::uint32_t type = 1; type <= 9; ++type) {
        const std::array<domain::RobotRole, 9> roles{
            domain::RobotRole::Heavy, domain::RobotRole::Reserved,
            domain::RobotRole::Infantry, domain::RobotRole::Infantry, domain::RobotRole::Infantry,
            domain::RobotRole::Aerial, domain::RobotRole::Sentry, domain::RobotRole::Dart, domain::RobotRole::Radar};
        domain::RobotStaticData typeOnly;
        typeOnly.robot_type = type;
        encoded = protocol::encode(typeOnly);
        result = protocol::decode(encoded.topic, encoded.payload);
        const auto &received = std::get<domain::RobotStaticData>(*result.message);
        check(received.role() == roles[type - 1], "P-003 static type role mapping");
        check(!received.robot_id && received.robot_type == type, "type fallback preserves missing ID");
        for (const auto offset : {0u, 100u}) {
            typeOnly.robot_id = type + offset;
            typeOnly.robot_type = 900; // Even an unknown type cannot override a known ID.
            encoded = protocol::encode(typeOnly);
            result = protocol::decode(encoded.topic, encoded.payload);
            const auto &identified = std::get<domain::RobotStaticData>(*result.message);
            check(identified.role() == roles[type - 1], "P-003 red/blue ID takes precedence");
            check(identified.robot_type == 900, "P-003 precedence does not rewrite raw type");
        }
    }
    auto fallback = decoded<domain::RobotStaticData>("RobotStaticStatus", "20e7072806");
    check(fallback.robot_id == 999 && fallback.robot_type == 6
          && fallback.role() == domain::RobotRole::Aerial, "unknown ID uses known type 6");
    const auto missingType = decoded<domain::RobotStaticData>("RobotStaticStatus", "2065");
    check(!missingType.robot_type && missingType.role() == domain::RobotRole::Heavy,
          "known ID without type remains identifiable, missing type stays missing");
    const auto zeroType = decoded<domain::RobotStaticData>("RobotStaticStatus", "2800");
    check(zeroType.robot_type == 0 && !zeroType.role(), "explicit type zero is present and unknown");
    check(!domain::RobotStaticData{}.role(), "empty static message has no role");
    check(!domain::robotRoleFromStaticType(10) && !domain::robotRoleFromStaticType(11),
          "appendix object IDs do not invent static types 10 or 11");

    check(domain::healthRobotIds(false) == std::array<int,8>{1,3,4,7,101,103,104,107}, "red health IDs");
    check(domain::healthRobotIds(true) == std::array<int,8>{101,103,104,107,1,3,4,7}, "blue health IDs");
    check(domain::bulletRobotIds(true) == std::array<int,6>{101,102,103,104,106,107}, "blue P-002 IDs");
    check(domain::identifyRobot(1)->role == domain::RobotRole::Heavy, "2027 heavy ID");
    check(domain::identifyRobot(102)->role == domain::RobotRole::Reserved, "2027 reserved ID");
    check(domain::identifyRobot(105)->role == domain::RobotRole::Infantry, "2027 infantry 5 ID");
    check(domain::identifyRobot(106)->role == domain::RobotRole::Aerial, "2027 aerial ID");
    check(domain::identifyRobot(111)->team == domain::Team::Blue, "blue outpost ID");
    check(!domain::identifyRobot(100) && !domain::identifyRobot(12), "unknown IDs stay unknown");
    check(protocol::contractFor(QStringLiteral("GameStatus"))->frequencyHz == 5, "game frequency");
    check(protocol::contractFor(QStringLiteral("RobotDynamicStatus"))->frequencyHz == 10, "dynamic frequency");
    check(protocol::contractFor(QStringLiteral("RobotStaticStatus"))->frequencyHz == 1, "static frequency");
}

void emitFixtures(const QString &directory)
{
    QDir dir(directory);
    check(dir.exists() || dir.mkpath(QStringLiteral(".")), "create fixture output directory");
    domain::GameData game;
    game.current_stage = 4; game.stage_countdown_sec = -1; game.is_paused = false;
    game.game_result = 255; game.end_reason = 255;
    domain::GlobalUnitData unit;
    unit.robot_health = {321,322,323,324,325,326,327,328};
    unit.robot_bullets = {-1,0,333,334,336,337};
    unit.outpost_R_health = 123; unit.outpost_B_health = 456;
    unit.total_CP_ally = 12; unit.total_CP_enemy = 34;
    domain::LogisticsData logistics;
    logistics.remaining_economy = 0;
    logistics.total_economy_obtained = std::numeric_limits<std::uint64_t>::max();
    domain::RobotStaticData stat;
    stat.robot_id = 103; stat.robot_type = 3; stat.max_health = 600; stat.max_heat = 240;
    stat.heat_cooldown_rate = 12.5f;
    domain::RobotDynamicData dynamic;
    dynamic.current_health = 321; dynamic.current_heat = 12.5f;
    dynamic.last_projectile_fire_rate = 13.375f;
    dynamic.remaining_ammo = std::numeric_limits<std::uint32_t>::max();
    dynamic.reserved = 0;
    domain::RobotInjuryData injury;
    injury.total_damage = std::numeric_limits<std::uint32_t>::max();
    injury.penalty_damage = 23;
    injury.killer_id = 0;
    domain::RobotRespawnData respawn;
    respawn.is_pending_respawn = true;
    respawn.total_respawn_progress = 10;
    respawn.current_respawn_progress = 3;
    respawn.can_free_respawn = false;
    respawn.gold_cost_for_respawn = 42;
    respawn.can_pay_for_respawn = true;
    const domain::GlobalSpecialMechanismData mechanisms{{{1, 30}, {3, -17}, {6, 0}}};
    const domain::EventData outpost{6, "1"};
    for (const domain::BasicMessage &message :
            std::vector<domain::BasicMessage>{game,unit,logistics,stat,dynamic,injury,respawn,mechanisms,outpost,runeFixture()}) {
        const auto encoded = protocol::encode(message);
        check(encoded.error.isEmpty(), "encode C++ fixture");
        QFile file(dir.filePath(encoded.topic + QStringLiteral(".bin")));
        check(file.open(QIODevice::WriteOnly), "open C++ fixture output");
        check(file.write(encoded.payload) == encoded.payload.size(), "write C++ fixture");
    }
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        const auto args = app.arguments();
        if (args.size() == 4 && (args[1] == QStringLiteral("--decode")
                                || args[1] == QStringLiteral("--decode-role"))) {
            QFile file(args[3]);
            check(file.open(QIODevice::ReadOnly), "open payload file");
            const auto decoded = protocol::decode(args[2], file.readAll());
            if (!decoded.message) {
                QTextStream(stderr) << decoded.error << Qt::endl;
                return 1;
            }
            auto json = toJson(*decoded.message);
            if (args[1] == QStringLiteral("--decode-role")) {
                check(std::holds_alternative<domain::RobotStaticData>(*decoded.message),
                      "--decode-role requires RobotStaticStatus");
                // Diagnostic output only. No extra field is added to the wire.
                json.insert(QStringLiteral("role"), staticRoleName(std::get<domain::RobotStaticData>(*decoded.message)));
            }
            QTextStream(stdout) << QJsonDocument(json).toJson(QJsonDocument::Compact) << Qt::endl;
        } else if (args.size() == 3 && args[1] == QStringLiteral("--emit-fixtures")) {
            emitFixtures(args[2]);
        } else if (args.size() == 1) {
            selfTest();
            QTextStream(stdout) << "Protocol basic checks passed." << Qt::endl;
        } else {
            QTextStream(stderr) << "Usage: RM27_ProtocolCheck [--decode TOPIC FILE | --decode-role RobotStaticStatus FILE | --emit-fixtures DIR]" << Qt::endl;
            return 2;
        }
        return 0;
    } catch (const std::exception &error) {
        QTextStream(stderr) << error.what() << Qt::endl;
        return 1;
    }
}

