#include "application/ClientSession.h"
#include "config/AppConfig.h"
#include "protocol/BasicCodec.h"
#include <QCoreApplication>
#include <QEventLoop>
#include <QFile>
#include <QTemporaryDir>
#include <QTimer>
#include <algorithm>
#include <initializer_list>
#include <iostream>
#include <limits>
#include <stdexcept>

using namespace rm27;

void require(bool ok, const char *reason)
{
    if (!ok) {
        throw std::runtime_error(reason);
    }
}

class Source : public application::IDataSource {
public:
    int starts = 0;

    void start() override
    {
        ++starts;
        emit connectionChanged(domain::ConnectionState::Connected, "ready");
    }

    void stop() override
    {
        // 故意在停止时回调，验证已失效的会话不会重新写入状态。
        emit basicMessageReceived(domain::RobotDynamicData{});
    }

    void send(const domain::BasicMessage &message, qint64 ageMs = 0)
    {
        emit basicMessageReceived(message, ageMs);
    }
};

static void checkHeatSamples()
{
    Source source;
    application::ClientSession session(source);
    session.configureIdentity(3, "test", domain::OperatorSeat::Infantry);
    session.start();
    const auto &stat = session.basicState().robotStatic;
    const auto &dynamic = session.basicState().robotDynamic;
    domain::RobotStaticData identity;
    identity.robot_id = 3;
    identity.max_heat = 40;
    identity.heat_cooldown_rate = 12.375f;
    identity.max_power = 45;
    identity.max_buffer_energy = 53;
    identity.max_chassis_energy = 137;
    source.send(identity, 500);
    domain::RobotDynamicData reading;
    reading.current_heat = 65.625f;
    reading.current_buffer_energy = 27;
    source.send(reading);
    const auto received = stat.receivedAtMs;
    emit source.diagnosticReceived(QStringLiteral("RobotStaticStatus 坏包"));
    require(stat.value && stat.value->max_heat == 40 && stat.value->heat_cooldown_rate == 12.375f
                && stat.value->max_power == 45 && stat.value->max_buffer_energy == 53
                && stat.value->max_chassis_energy == 137 && stat.receivedAtMs == received,
            "diagnostic or dynamic reading refreshed the static sample");
    const auto dynamicTime = dynamic.receivedAtMs;
    identity.max_chassis_energy = 0;
    source.send(identity);
    require(stat.value && stat.value->max_chassis_energy == 0, "explicit zero chassis limit was lost");
    identity.max_chassis_energy.reset();
    source.send(identity);
    require(stat.value && !stat.value->max_chassis_energy && stat.value->max_power == 45
                && stat.value->max_buffer_energy == 53 && dynamic.value
                && dynamic.value->current_buffer_energy == 27 && dynamic.receivedAtMs == dynamicTime,
            "omitting max_chassis_energy retained zero or modified adjacent samples");
    identity.max_chassis_energy = 137;
    identity.max_buffer_energy = 0;
    source.send(identity);
    require(stat.value && stat.value->max_buffer_energy == 0 && dynamic.value && dynamic.value->current_buffer_energy == 27,
            "zero buffer limit was lost or clamped the independent current energy");
    identity.max_buffer_energy.reset();
    source.send(identity);
    require(stat.value && !stat.value->max_buffer_energy && stat.value->max_power == 45
                && stat.value->max_chassis_energy == 137 && dynamic.value
                && dynamic.value->current_buffer_energy == 27 && dynamic.receivedAtMs == dynamicTime,
            "omitting max_buffer_energy retained zero or modified adjacent samples");
    identity.max_buffer_energy = 53;
    identity.max_power = 0;
    source.send(identity);
    require(stat.value && stat.value->max_power == 0, "explicit zero max_power was lost");
    identity.max_power.reset();
    source.send(identity);
    require(stat.value && !stat.value->max_power && stat.value->max_heat == 40
                && stat.value->heat_cooldown_rate == 12.375f && stat.value->max_buffer_energy == 53
                && stat.value->max_chassis_energy == 137 && dynamic.value && dynamic.value->current_heat == 65.625f
                && dynamic.value->current_buffer_energy == 27 && dynamic.receivedAtMs == dynamicTime,
            "omitting max_power retained zero or modified heat or energy");
    identity.heat_cooldown_rate = 0.0f;
    source.send(identity);
    require(stat.value && stat.value->heat_cooldown_rate == 0.0f, "explicit zero rate was lost");
    identity.heat_cooldown_rate.reset();
    source.send(identity);
    require(stat.value && !stat.value->heat_cooldown_rate && stat.value->max_heat == 40
                && dynamic.value && dynamic.value->current_heat == 65.625f && dynamic.receivedAtMs == dynamicTime,
            "rate omission retained zero or changed another heat sample");
    identity.heat_cooldown_rate = 0.1f;
    identity.max_heat = 0;
    source.send(identity);
    require(stat.value && stat.value->max_heat == 0 && stat.value->heat_cooldown_rate == 0.1f,
            "explicit zero heat limit or corrected cooldown rate was lost");
    identity.max_heat.reset();
    source.send(identity);
    require(stat.value && !stat.value->max_heat && dynamic.value && dynamic.value->current_heat == 65.625f
                && dynamic.receivedAtMs == dynamicTime, "limit omission retained zero or changed the current heat");
    identity.max_heat = 104;
    source.send(identity);
    const auto limitTime = stat.receivedAtMs;
    reading.current_buffer_energy = 300;
    source.send(reading, 600);
    const auto energyTime = dynamic.receivedAtMs;
    emit source.diagnosticReceived(QStringLiteral("RobotDynamicStatus 坏包"));
    require(dynamic.value && dynamic.value->current_buffer_energy == 300 && dynamic.receivedAtMs == energyTime,
            "bad dynamic report refreshed or clamped the current energy");
    reading.current_buffer_energy = 0;
    source.send(reading);
    require(dynamic.value && dynamic.value->current_buffer_energy == 0 && dynamic.receivedAtMs > energyTime,
            "explicit zero did not correct the previous current energy");
    reading.current_buffer_energy.reset();
    source.send(reading);
    require(dynamic.value && !dynamic.value->current_buffer_energy && dynamic.value->current_heat == 65.625f
                && stat.value && stat.value->max_buffer_energy == 53 && stat.receivedAtMs == limitTime,
            "omission retained zero, lost the current heat or refreshed the static limit");
    source.send(domain::RobotDynamicData{});
    require(stat.value && stat.value->max_heat == 104 && dynamic.value && !dynamic.value->current_heat,
            "dynamic omission lost the corrected limit or retained a previous heat value");
    session.stop();
    require(!stat.value && !dynamic.value, "stopped session retained heat samples");
}

static void checkExperienceSamples()
{
    Source source;
    application::ClientSession session(source);
    session.configureIdentity(103, "test", domain::OperatorSeat::Infantry);
    session.start();
    domain::RobotStaticData identity;
    identity.robot_id = 103;
    identity.level = 4;
    source.send(identity, 500);
    const auto &stat = session.basicState().robotStatic;
    const auto &dynamic = session.basicState().robotDynamic;
    const auto levelTime = stat.receivedAtMs;
    domain::RobotDynamicData reading;
    reading.current_buffer_energy = 27;
    reading.current_experience = 550;
    reading.experience_for_upgrade = 37;
    source.send(reading, 600);
    const auto received = dynamic.receivedAtMs;
    emit source.diagnosticReceived(QStringLiteral("RobotDynamicStatus 坏包"));
    require(dynamic.value && dynamic.value->current_experience == 550 && dynamic.value->experience_for_upgrade == 37
                && dynamic.receivedAtMs == received, "bad report replaced or refreshed experience");
    reading.experience_for_upgrade = 0;
    source.send(reading, 400);
    require(dynamic.value && dynamic.value->experience_for_upgrade == 0 && dynamic.receivedAtMs > received,
            "explicit zero did not correct the previous experience for upgrade");
    reading.experience_for_upgrade.reset();
    source.send(reading, 200);
    require(dynamic.value && !dynamic.value->experience_for_upgrade && dynamic.value->current_experience == 550
                && dynamic.value->current_buffer_energy == 27 && stat.value && stat.value->level == 4
                && stat.receivedAtMs == levelTime, "missing experience for upgrade retained zero or changed other readings");
    const auto omittedAt = dynamic.receivedAtMs;
    reading.experience_for_upgrade = 37;
    reading.current_experience = 0;
    source.send(reading);
    require(dynamic.value && dynamic.value->current_experience == 0 && dynamic.value->experience_for_upgrade == 37
                && dynamic.receivedAtMs > omittedAt,
            "explicit zero did not correct the previous experience");
    reading.current_experience.reset();
    source.send(reading);
    require(dynamic.value && !dynamic.value->current_experience && dynamic.value->experience_for_upgrade == 37
                && dynamic.value->current_buffer_energy == 27 && stat.value && stat.value->level == 4
                && stat.receivedAtMs == levelTime, "missing experience retained zero or changed other readings");
    session.stop();
}

static void checkLastProjectileFireRate()
{
    for (const int robot : {3, 103}) {
        Source source;
        application::ClientSession session(source);
        session.configureIdentity(robot, "test", domain::OperatorSeat::Infantry);
        session.start();
        domain::RobotStaticData identity;
        identity.robot_id = robot;
        source.send(identity);
        const auto &state = session.basicState();
        const auto &sample = state.robotDynamic;
        const auto identityTime = state.robotStatic.receivedAtMs;
        const auto deliver = [&](const char *hex, qint64 age) {
            const auto decoded = protocol::decode(QStringLiteral("RobotDynamicStatus"), QByteArray::fromHex(hex));
            if (decoded.message) source.send(*decoded.message, age);
            else emit source.diagnosticReceived(decoded.error);
            return decoded.message.has_value();
        };
        require(deliver("08890115000048411d000056412000281b", 700), "valid rate rejected");
        const auto received = sample.receivedAtMs;
        const auto kept = [&] {
            return sample.value && sample.value->last_projectile_fire_rate == 13.375f
                && sample.value->current_health == 137 && sample.value->current_heat == 12.5f
                && sample.value->current_buffer_energy == 27 && sample.receivedAtMs == received && !sample.stale;
        };
        require(kept(), "initial dynamic fields incorrect");
        for (const char *hex : {"080018011d00004841", "1d0000807f1d000000002801", "1d0000"}) {
            require(!deliver(hex, 0) && !session.diagnostic().isEmpty() && kept(),
                    "invalid wire rate replaced or refreshed a reading");
        }
        domain::RobotDynamicData invalid;
        invalid.current_health = 0;
        invalid.last_projectile_fire_rate = std::numeric_limits<float>::infinity();
        source.send(invalid);
        require(kept() && session.diagnostic().contains(QStringLiteral("射速")),
                "non-finite typed rate bypassed validation");
        require(deliver("1d00000000", 500) && sample.value && sample.value->last_projectile_fire_rate == 0.0f
                && !sample.value->current_health && sample.receivedAtMs > received, "explicit zero lost");
        require(deliver("281b", 300) && sample.value && !sample.value->last_projectile_fire_rate
                && sample.value->current_buffer_energy == 27, "omitted rate kept a previous value");
        require(deliver("1d000000bf1dcdcccc3d", 0) && sample.value
                && sample.value->last_projectile_fire_rate == 0.1f && state.robotStatic.value
                && state.robotStatic.receivedAtMs == identityTime, "rate correction affected the static sample");
        require(deliver("1d01000000", 1100) && sample.stale, "already stale rate marked fresh");
        const auto staleTime = sample.receivedAtMs;
        require(!deliver("1d0000c07f1d00005641", 0) && sample.stale && sample.receivedAtMs == staleTime,
                "invalid rate revived a stale reading");
        session.stop();
        require(!sample.value, "stop retained dynamic data");
    }
}

static void checkCurrentHealth()
{
    Source source;
    application::ClientSession session(source);
    session.configureIdentity(3, "test", domain::OperatorSeat::Infantry);
    session.start();
    domain::RobotStaticData identity;
    identity.robot_id = 3;
    identity.max_health = 200;
    source.send(identity);
    domain::GlobalUnitData team;
    team.robot_health = {400, 137, 200, 400, 400, 200, 200, 400};
    source.send(team);
    const auto &state = session.basicState();
    const auto &sample = state.robotDynamic;
    domain::RobotDynamicData reading;
    reading.current_health = 0;
    reading.current_buffer_energy = 27;
    source.send(reading, 500);
    const auto received = sample.receivedAtMs;
    emit source.diagnosticReceived(QStringLiteral("RobotDynamicStatus 坏包"));
    require(sample.value && sample.value->current_health == 0 && sample.receivedAtMs == received,
            "bad report replaced or refreshed current HP");
    reading.current_health.reset();
    source.send(reading, 300);
    require(sample.value && !sample.value->current_health && sample.value->current_buffer_energy == 27
                && sample.receivedAtMs > received, "omitted HP inherited a zero, limit or team value");
    reading.current_health = 444;
    source.send(reading);
    require(sample.value && sample.value->current_health == 444 && state.robotStatic.value
                && state.robotStatic.value->max_health == 200 && state.units.value
                && state.units.value->robot_health == team.robot_health, "independent HP readings were clamped or merged");
    session.stop();
}

static void checkDynamicCounts()
{
    Source source;
    application::ClientSession session(source);
    session.configureIdentity(3, "test", domain::OperatorSeat::Infantry);
    session.start();
    domain::RobotStaticData identity;
    identity.robot_id = 3;
    source.send(identity);
    const auto &sample = session.basicState().robotDynamic;
    domain::RobotDynamicData reading;
    reading.total_projectiles_fired = 37;
    reading.remaining_ammo = 0;
    reading.can_remote_ammo = false;
    source.send(reading, 500);
    const auto received = sample.receivedAtMs;
    emit source.diagnosticReceived(QStringLiteral("RobotDynamicStatus 坏包"));
    require(sample.value && sample.value->remaining_ammo == 0 && sample.value->total_projectiles_fired == 37
                && sample.value->can_remote_ammo == false && sample.receivedAtMs == received,
            "bad report replaced or refreshed dynamic counts");
    reading.remaining_ammo.reset();
    source.send(reading, 400);
    require(sample.value && !sample.value->remaining_ammo && sample.value->total_projectiles_fired == 37
                && sample.receivedAtMs > received, "missing allowance retained zero or changed cumulative count");
    reading.remaining_ammo = 137;
    source.send(reading, 300);
    require(sample.value && sample.value->remaining_ammo == 137 && sample.value->can_remote_ammo == false
                && sample.value->total_projectiles_fired == 37, "allowance correction changed neighbors");
    const auto previous = sample.receivedAtMs;
    emit source.diagnosticReceived(QStringLiteral("RobotDynamicStatus 坏包"));
    require(sample.value && sample.value->total_projectiles_fired == 37 && sample.receivedAtMs == previous,
            "rejected cumulative count refreshed the sample");
    reading.total_projectiles_fired.reset();
    source.send(reading, 200);
    require(sample.value && !sample.value->total_projectiles_fired && sample.value->remaining_ammo == 137
                && sample.receivedAtMs > previous, "missing cumulative count changed remaining allowance");
    reading.total_projectiles_fired = 0;
    source.send(reading, 100);
    require(sample.value && sample.value->total_projectiles_fired == 0 && sample.value->remaining_ammo == 137
                && sample.value->can_remote_ammo == false, "explicit zero total was lost or changed neighbors");
    session.stop();
}

static void checkCombatSamples()
{
    Source source;
    application::ClientSession session(source);
    session.configureIdentity(3, "test", domain::OperatorSeat::Infantry);
    session.start();
    domain::RobotStaticData identity;
    identity.robot_id = 3;
    source.send(identity);
    const auto &sample = session.basicState().robotDynamic;
    domain::RobotDynamicData reading;
    reading.current_health = 137;
    reading.is_out_of_combat = false;
    reading.out_of_combat_countdown = 6;
    reading.can_remote_heal = false;
    reading.can_remote_ammo = true;
    source.send(reading, 600);
    const auto received = sample.receivedAtMs;
    emit source.diagnosticReceived(QStringLiteral("RobotDynamicStatus 坏包"));
    require(sample.value && sample.value->out_of_combat_countdown == 6 && sample.value->is_out_of_combat == false
                && sample.value->can_remote_heal == false && sample.value->can_remote_ammo == true
                && sample.value->current_health == 137 && sample.receivedAtMs == received,
            "bad report replaced or refreshed combat data");
    reading.out_of_combat_countdown = 0;
    source.send(reading, 500);
    require(sample.value && sample.value->out_of_combat_countdown == 0 && sample.value->is_out_of_combat == false
                && sample.receivedAtMs > received, "zero seconds must not change the combat flag");
    reading.out_of_combat_countdown.reset();
    source.send(reading, 400);
    require(sample.value && !sample.value->out_of_combat_countdown && sample.value->is_out_of_combat == false,
            "omitted countdown retained zero or cleared the flag");
    reading.is_out_of_combat.reset();
    source.send(reading, 300);
    const auto absentAt = sample.receivedAtMs;
    require(sample.value && !sample.value->is_out_of_combat && !sample.value->out_of_combat_countdown
                && sample.value->can_remote_heal == false && sample.value->can_remote_ammo == true,
            "omitted flag retained false or changed permissions");
    reading.out_of_combat_countdown = 3;
    source.send(reading, 150);
    require(sample.value && !sample.value->is_out_of_combat && sample.value->out_of_combat_countdown == 3,
            "seconds must not imply a missing combat flag");
    reading.is_out_of_combat = true;
    source.send(reading, 100);
    require(sample.value && sample.value->is_out_of_combat == true && sample.value->out_of_combat_countdown == 3
                && sample.value->can_remote_heal == false && sample.value->can_remote_ammo == true
                && sample.receivedAtMs > absentAt, "corrected flag changed other fields or failed to refresh");
    reading.can_remote_heal.reset();
    source.send(reading, 50);
    const auto missingHealAt = sample.receivedAtMs;
    require(sample.value && !sample.value->can_remote_heal && sample.value->can_remote_ammo == true
                && sample.value->current_health == 137 && sample.value->is_out_of_combat == true
                && sample.value->out_of_combat_countdown == 3, "missing heal permission retained false or changed neighbors");
    reading.can_remote_heal = true;
    reading.remaining_ammo = 137;
    source.send(reading, 40);
    require(sample.value && sample.value->can_remote_heal == true && sample.value->current_health == 137
                && sample.receivedAtMs > missingHealAt, "corrected heal permission changed health or failed to refresh");
    reading.can_remote_ammo = false;
    source.send(reading, 30);
    const auto deniedAt = sample.receivedAtMs;
    emit source.diagnosticReceived(QStringLiteral("RobotDynamicStatus 坏包"));
    require(sample.value && sample.value->can_remote_ammo == false && sample.receivedAtMs == deniedAt
                && sample.value->remaining_ammo == 137, "bad report replaced or refreshed denied permission");
    reading.can_remote_ammo.reset();
    source.send(reading, 15);
    require(sample.value && !sample.value->can_remote_ammo && sample.receivedAtMs > deniedAt
                && sample.value->can_remote_heal == true && sample.value->remaining_ammo == 137
                && sample.value->is_out_of_combat == true && sample.value->out_of_combat_countdown == 3,
            "missing ammo permission retained false or changed neighbors");
    reading.can_remote_ammo = true;
    source.send(reading);
    require(sample.value && sample.value->can_remote_ammo == true && sample.value->remaining_ammo == 137,
            "corrected permission changed remaining allowance");
    session.stop();
}

static void checkInjuryLifetime()
{
    Source source;
    application::ClientSession session(source);
    session.configureIdentity(3, "test", domain::OperatorSeat::Infantry);
    session.start();
    const auto &sample = session.basicState().robotInjury;
    domain::RobotStaticData identity;
    identity.robot_id = 3;
    identity.alive_state = 1;
    domain::RobotInjuryData injury;
    injury.total_damage = 320;
    injury.penalty_damage = 50;
    injury.killer_id = 0;
    source.send(injury);
    require(!sample.value, "injury accepted before matching static ID");
    source.send(identity, 3000);
    source.send(injury);
    require(!sample.value, "stale identity bound an injury sample");
    source.send(identity);
    source.send(injury, 3000);
    require(sample.value && sample.stale, "old queued injury considered fresh");
    source.send(injury);
    require(sample.value && !sample.stale && sample.value->killer_id == 0, "fresh explicit zero lost");
    domain::RobotInjuryData correction;
    correction.total_damage = 8;
    source.send(correction);
    source.send(correction);
    require(sample.value && sample.value->total_damage == 8 && !sample.value->penalty_damage && !sample.value->killer_id,
            "duplicate or partial injury report merged with previous report");

    domain::GameData game;
    game.current_round = 1;
    source.send(game);
    identity.alive_state = 2;
    source.send(identity);
    require(sample.value && sample.value->total_damage == 8, "death prematurely erased final statistics");
    identity.alive_state = 0;
    source.send(identity);
    identity.alive_state.reset();
    source.send(identity);
    require(sample.value && sample.value->total_damage == 8, "unknown or missing life state cleared statistics");
    identity.alive_state = 1;
    source.send(identity);
    require(!sample.value, "observed respawn retained statistics");
    source.send(injury);
    source.send(identity);
    source.send(game);
    require(sample.value && sample.value->total_damage == 320, "repeated alive or round cleared statistics");
    source.send(domain::GameData{});
    game.current_round = 0;
    source.send(game);
    require(sample.value && sample.value->total_damage == 320, "missing or zero round erased statistics");
    game.current_round = 2;
    source.send(game);
    require(!sample.value, "round change after missing round retained statistics");
    source.send(correction);
    require(sample.value && sample.value->total_damage == 8, "new round report not accepted");
    identity.robot_id = 103;
    source.send(identity);
    source.send(injury);
    require(!sample.value, "mismatched identity retained statistics");
    identity.robot_id = 3;
    source.send(identity);
    require(!sample.value, "recovered identity restored previous statistics");
    source.send(injury);
    source.connectionChanged(domain::ConnectionState::RetryWaiting, "lost");
    require(!sample.value, "abandoned connection retained injury statistics");
    source.connectionChanged(domain::ConnectionState::Connected, "reconnected");
    source.send(injury);
    require(!sample.value, "reconnected injury reused old static ID");
    source.send(identity);
    source.send(injury);
    session.stop();
    session.start();
    require(!sample.value, "session restart retained injury statistics");
}

static void checkMechanismTimers()
{
    Source source;
    application::ClientSession session(source);
    session.configureIdentity(3, "test", domain::OperatorSeat::Infantry);
    session.start();
    const auto &sample = session.basicState().globalSpecialMechanism;
    const domain::GlobalSpecialMechanismData timers{{{3, -4}, {4, 0}}};
    source.send(timers);
    require(!sample.value, "relative timers accepted before matching identity");
    domain::RobotStaticData identity;
    identity.robot_id = 3;
    source.send(identity);
    source.send(timers, 3000);
    require(sample.value && sample.stale, "old queued mechanism considered fresh");
    source.send(timers);
    require(!sample.stale && sample.value->timers.size() == 2 && sample.value->timers[0].seconds == -4,
            "fresh signed mechanism did not replace stale sample");
    source.send(domain::GlobalSpecialMechanismData{});
    require(sample.value && sample.value->timers.empty(), "empty list must clear timers but remain received");
    source.send(timers);
    identity.alive_state = 2;
    source.send(identity);
    identity.alive_state = 1;
    source.send(identity);
    require(sample.value && sample.value->timers.size() == 2, "respawn cleared a global timer");
    domain::GameData game;
    game.current_round = 1;
    source.send(game);
    source.send(domain::GameData{});
    require(sample.value.has_value(), "partial round report cleared mechanisms");
    game.current_round = 2;
    source.send(game);
    require(!sample.value, "round change retained old mechanisms");
    source.send(timers);
    identity.robot_id = 103;
    source.send(identity);
    require(!sample.value, "wrong identity retained old mechanism perspective");
    identity.robot_id = 3;
    source.send(identity);
    source.send(timers);
    source.connectionChanged(domain::ConnectionState::RetryWaiting, "lost");
    require(!sample.value, "abandoned connection retained mechanisms");
    source.connectionChanged(domain::ConnectionState::Connected, "reconnected");
    source.send(timers);
    require(!sample.value, "reconnection reused the old perspective");
    source.send(identity);
    source.send(timers);
    session.stop();
    session.start();
    require(!sample.value, "session restart retained old mechanisms");
}

namespace eventCases {

const domain::EventData red{5, "1"}, blue{6, "4"};
const domain::EventData redDestroyed{2, "11"}, blueDestroyed{2, "111"};
const domain::EventData stopped{12, std::nullopt};
const domain::EventData stoppedEmpty{12, ""};
const domain::EventData redBase{7, "2"}, blueBase{8, "1"};
const domain::EventData smallRune{4, "1"}, largeRune{4, "2"};
const domain::EventData runeResult{3, "10,9.6"};
const domain::EventData blueWin{1, "1,101"}, redWin{1, "101,1"};
const domain::EventData assemblySuccess{15, "0"}, assemblyTimeout{15, "2"};
const domain::EventData heavyBuffer{14, std::nullopt}, heavyBufferEmpty{14, ""};
const domain::EventData baseArmor{13, std::nullopt}, baseArmorEmpty{13, ""};
const domain::EventData moduleInstalled{16, std::nullopt}, moduleInstalledEmpty{16, ""};
const domain::EventData nextResult{3, "7,8.7500"};
const domain::EventData bufferExpired{15, "8"};

// 场景共享一次会话。通知历史、各类最新记录和身份生命周期需在同一时序中观察。
class EventSequence {
public:
    EventSequence()
    {
        session_.configureIdentity(3, "test", domain::OperatorSeat::Infantry);
        session_.start();
    }

    void checkFirstOutpost();
    void checkStaleIdentity();
    void checkRuneAndBase();
    void checkDuplicates();
    void checkEliminationAndAssembly();
    void checkArmorAndModules();
    void checkRoundChange();
    void checkSessionReset();

private:
    bool historyIs(std::initializer_list<domain::EventData> expected) const;
    bool eventsCleared() const;
    void sendAll();

    Source source_;
    application::ClientSession session_{source_};
    const domain::BasicState &state_ = session_.basicState();
    domain::RobotStaticData identity_;
    domain::GameData game_;
    domain::GlobalUnitData units_;
};

bool EventSequence::historyIs(std::initializer_list<domain::EventData> expected) const
{
    return std::equal(state_.eventHistory.begin(), state_.eventHistory.end(),
                      expected.begin(), expected.end(), [](const auto &actual, const auto &wanted) {
        return actual.event_id == wanted.event_id && actual.param == wanted.param;
    });
}

bool EventSequence::eventsCleared() const
{
    return !state_.event.value && !state_.lastElimination && !state_.lastAssemblyResult
           && !state_.receivedHeavyBufferEntry && !state_.receivedModularLauncherInstalled
           && !state_.receivedOpponentBaseArmorOpen
           && !state_.lastDestroyedOutpost && !state_.receivedOpponentOutpostStop
           && state_.eventHistory.empty()
           && !state_.lastOutpostEvent && !state_.lastBaseEvent
           && !state_.lastActivatedRune && !state_.lastLargeRuneResult;
}

void EventSequence::sendAll()
{
    source_.send(moduleInstalled);
    source_.send(baseArmor);
    source_.send(heavyBuffer);
    source_.send(assemblySuccess);
    source_.send(blueWin);
    source_.send(redDestroyed);
    source_.send(stopped);
    source_.send(red);
    source_.send(redBase);
    source_.send(smallRune);
    source_.send(runeResult);
}

void EventSequence::checkFirstOutpost()
{
    sendAll();
    require(eventsCleared(), "event accepted before identity");
    identity_.robot_id = 3;
    source_.send(identity_);
    game_.current_round = 1;
    source_.send(game_);
    source_.send(red, 5000);
    require(state_.lastOutpostEvent && state_.lastOutpostEvent->positionControl() == domain::PositionControl::RedTemporary
            && state_.event.value && !state_.event.stale, "triggered report treated as periodic");
    units_.outpost_R_health = 0;
    source_.send(units_);
    require(!state_.lastDestroyedOutpost, "health or position control fabricated an outpost destruction");
    source_.send(redDestroyed, 5000);
    require(state_.lastDestroyedOutpost == domain::Team::Red && !state_.event.stale
            && state_.lastOutpostEvent->event_id == 5, "outpost destruction expired or replaced position control");
    require(!state_.receivedOpponentOutpostStop, "other outpost reports fabricated a stop notification");
    source_.send(stopped, 5000);
    source_.send(stoppedEmpty, 5000);
    require(state_.receivedOpponentOutpostStop && !state_.event.stale && state_.event.value->param == ""
            && state_.lastDestroyedOutpost == domain::Team::Red && state_.lastOutpostEvent->event_id == 5,
            "repeated stop notifications expired or changed other outpost reports");
    require(historyIs({red, redDestroyed, stopped, stoppedEmpty}), "outpost history lost order or parameter presence");
}

void EventSequence::checkStaleIdentity()
{
    source_.send(identity_, 3000);
    source_.send(moduleInstalled);
    source_.send(baseArmor);
    source_.send(heavyBuffer);
    source_.send(assemblyTimeout);
    source_.send(blueWin);
    source_.send(blue);
    source_.send(blueDestroyed);
    source_.send(redBase);
    source_.send(largeRune);
    source_.send(runeResult);
    require(historyIs({red, redDestroyed, stopped, stoppedEmpty}) && state_.lastOutpostEvent->event_id == 5
            && !state_.lastActivatedRune && !state_.lastLargeRuneResult && !state_.lastElimination && !state_.lastAssemblyResult
            && !state_.receivedHeavyBufferEntry,
            "stale identity accepted or cleared a notification");
    require(!state_.receivedOpponentBaseArmorOpen, "stale identity accepted an armor notification");
    require(!state_.receivedModularLauncherInstalled, "stale identity accepted an installation notification");
}

void EventSequence::checkRuneAndBase()
{
    source_.send(identity_);
    source_.send(redBase, 5000);
    require(state_.lastBaseEvent && state_.lastBaseEvent->positionControl() == domain::PositionControl::BlueTemporary
            && !state_.event.stale && state_.lastOutpostEvent->event_id == 5, "base trigger replaced the outpost");
    require(historyIs({red, redDestroyed, stopped, stoppedEmpty, redBase}), "fifth notification evicted an earlier one");
    source_.send(smallRune, 5000);
    require(historyIs({redDestroyed, stopped, stoppedEmpty, redBase, smallRune}),
            "sixth notification did not evict just the oldest on rune activation");
    require(state_.lastActivatedRune == domain::RuneSize::Small && state_.event.value->param == "1"
            && !state_.event.stale && state_.lastBaseEvent->event_id == 7 && state_.lastOutpostEvent->event_id == 5,
            "rune trigger treated as periodic or replaced position event");
    require(!state_.lastLargeRuneResult, "rune activation fabricated a scoring result");
    source_.send(runeResult, 5000);
    require(state_.lastLargeRuneResult && state_.lastLargeRuneResult->activatedArms == 10
            && state_.lastLargeRuneResult->averageRings == "9.6" && !state_.event.stale
            && state_.lastActivatedRune == domain::RuneSize::Small, "result replaced the activation or expired");
    source_.send(largeRune);
    require(historyIs({stoppedEmpty, redBase, smallRune, runeResult, largeRune}),
            "large rune result and activation did not occupy two consecutive entries in receipt order");
    require(state_.lastActivatedRune == domain::RuneSize::Large && state_.lastLargeRuneResult->activatedArms == 10
            && state_.lastLargeRuneResult->averageRings == "9.6", "activation replaced the scoring result");
    source_.send(nextResult);
    require(state_.lastLargeRuneResult->activatedArms == 7 && state_.lastLargeRuneResult->averageRings == "8.75",
            "latest result did not replace both numbers together");
    source_.diagnosticReceived(QStringLiteral("已丢弃 Event 坏包：成绩参数错误"));
    require(historyIs({redBase, smallRune, runeResult, largeRune, nextResult})
            && state_.lastLargeRuneResult->activatedArms == 7 && state_.lastLargeRuneResult->averageRings == "8.75",
            "a rejected result changed a valid score or its raw history entry");
    source_.send(smallRune);
    require(historyIs({smallRune, runeResult, largeRune, nextResult, smallRune})
            && state_.lastActivatedRune == domain::RuneSize::Small && state_.lastLargeRuneResult->activatedArms == 7
            && state_.lastLargeRuneResult->averageRings == "8.75",
            "small rune activation changed the score or added a result to history");
    source_.send(blue);
    require(historyIs({runeResult, largeRune, nextResult, smallRune, blue}),
            "outpost change lost the order of mixed notifications");
    source_.send(blue);
    require(state_.lastOutpostEvent->event_id == 6 && state_.lastOutpostEvent->positionControl() == domain::PositionControl::BlueFull
            && state_.lastBaseEvent->event_id == 7 && state_.lastDestroyedOutpost == domain::Team::Red,
            "outpost control replaced a different notification");
}

void EventSequence::checkDuplicates()
{
    source_.send(blueDestroyed);
    source_.send(blueDestroyed);
    require(state_.lastDestroyedOutpost == domain::Team::Blue && state_.lastOutpostEvent->event_id == 6,
            "repeated blue destruction changed another notification");
    source_.send(blueBase);
    source_.send(blueBase);
    require(state_.lastBaseEvent->event_id == 8 && state_.lastBaseEvent->positionControl() == domain::PositionControl::BlueFull
            && state_.lastOutpostEvent->event_id == 6 && state_.lastActivatedRune == domain::RuneSize::Small,
            "duplicate changed the latest notifications");
    source_.send(largeRune);
    source_.send(largeRune);
    require(state_.lastActivatedRune == domain::RuneSize::Large && state_.event.value->param == "2"
            && state_.lastLargeRuneResult->activatedArms == 7 && state_.lastLargeRuneResult->averageRings == "8.75",
            "latest activation did not replace the previous rune");
    const std::string longParam(300, 'x');
    source_.send(domain::EventData{-25, longParam});
    require(state_.event.value->param == longParam && state_.lastOutpostEvent->event_id == 6
            && session_.diagnostic().contains("未知编号") && session_.diagnostic().size() < 160,
            "unknown event overwritten, mislabelled or displayed without a preview limit");
    source_.send(domain::EventData{10, std::nullopt});
    require(state_.event.value->event_id == 10 && state_.lastOutpostEvent->event_id == 6
            && state_.lastBaseEvent->event_id == 8 && state_.lastActivatedRune == domain::RuneSize::Large
            && state_.lastDestroyedOutpost == domain::Team::Blue && state_.receivedOpponentOutpostStop
            && state_.receivedOpponentDartGateOpened, "opponent gate overwrote a notification");
    source_.diagnosticReceived(QStringLiteral("已丢弃 Event 坏包：缺少参数"));
    require(historyIs({blueDestroyed, blueBase, blueBase, largeRune, largeRune}),
            "other events or a rejected payload changed the five received notifications");
    source_.send(blueDestroyed);
    require(historyIs({blueBase, blueBase, largeRune, largeRune, blueDestroyed}),
            "destruction did not advance the shared history");
    require(session_.diagnostic().isEmpty(), "valid outpost destruction retained an event diagnostic");
    source_.diagnosticReceived(QStringLiteral("已丢弃 Event 坏包：意外参数"));
    source_.send(stopped);
    require(session_.diagnostic().isEmpty(), "valid stop notification retained an event diagnostic");
    source_.diagnosticReceived(QStringLiteral("已丢弃 Event 坏包：缺少参数"));
    source_.send(runeResult);
    require(session_.diagnostic().isEmpty(), "corrected event retained prior event diagnostic");
    source_.diagnosticReceived(QStringLiteral("已丢弃 GameStatus 坏包"));
    source_.send(red);
    require(session_.diagnostic().contains("GameStatus"), "event cleared unrelated topic diagnostic");
    source_.send(domain::GameData{});
}

void EventSequence::checkEliminationAndAssembly()
{
    game_.current_round = 0;
    source_.send(game_);
    require(state_.lastDestroyedOutpost && state_.receivedOpponentOutpostStop && state_.lastOutpostEvent
            && state_.lastBaseEvent && state_.lastActivatedRune && state_.lastLargeRuneResult
            && historyIs({largeRune, blueDestroyed, stopped, runeResult, red}),
            "partial round report erased event");
    source_.send(blueWin);
    source_.diagnosticReceived(QStringLiteral("已丢弃 Event 坏包：缺少淘汰方"));
    require(state_.lastElimination && state_.lastElimination->victim.id == 1 && state_.lastElimination->winner.id == 101
            && historyIs({blueDestroyed, stopped, runeResult, red, blueWin}), "rejected pair changed elimination or history");
    source_.send(redWin, 5000);
    require(state_.lastElimination->victim.id == 101 && state_.lastElimination->winner.id == 1 && !state_.event.stale
            && session_.diagnostic().isEmpty() && historyIs({stopped, runeResult, red, blueWin, redWin}),
            "reversed pair or event diagnostic recovery incorrect");
    source_.send(assemblySuccess, 5000);
    source_.diagnosticReceived(QStringLiteral("已丢弃 Event 坏包：装配结果事件缺少 param"));
    require(state_.lastAssemblyResult == domain::AssemblyResult::Success && !state_.event.stale
            && historyIs({runeResult, red, blueWin, redWin, assemblySuccess}),
            "missing assembly result changed the previously received notification");
    source_.send(assemblyTimeout);
    require(state_.lastAssemblyResult == domain::AssemblyResult::Timeout && session_.diagnostic().isEmpty()
            && historyIs({red, blueWin, redWin, assemblySuccess, assemblyTimeout}),
            "new assembly outcome did not update the latest result and history together");
    require(!state_.receivedHeavyBufferEntry, "assembly results fabricated a buffer-entry notification");
    source_.send(heavyBuffer, 5000);
    require(state_.receivedHeavyBufferEntry && !state_.event.stale && !state_.event.value->param
            && state_.lastAssemblyResult == domain::AssemblyResult::Timeout
            && historyIs({blueWin, redWin, assemblySuccess, assemblyTimeout, heavyBuffer}),
            "buffer entry expired or changed the independently received assembly result");
    source_.diagnosticReceived(QStringLiteral("已丢弃 Event 坏包：缓冲通知参数错误"));
    require(state_.receivedHeavyBufferEntry && historyIs({blueWin, redWin, assemblySuccess, assemblyTimeout, heavyBuffer}),
            "invalid buffer-entry payload changed an accepted notification");
    source_.send(heavyBufferEmpty, 5000);
    require(state_.receivedHeavyBufferEntry && !state_.event.stale && state_.event.value->param == ""
            && session_.diagnostic().isEmpty()
            && historyIs({redWin, assemblySuccess, assemblyTimeout, heavyBuffer, heavyBufferEmpty}),
            "explicit-empty buffer entry lost optional presence or retained the prior diagnostic");
    source_.send(bufferExpired);
    require(state_.receivedHeavyBufferEntry && state_.lastAssemblyResult == domain::AssemblyResult::BufferExpired
            && historyIs({assemblySuccess, assemblyTimeout, heavyBuffer, heavyBufferEmpty, bufferExpired}),
            "buffer expiry overwrote entry history or was not independently displayed");
    require(!state_.receivedOpponentBaseArmorOpen, "other base or match reports fabricated armor opening");
}

void EventSequence::checkArmorAndModules()
{
    const auto baseBeforeArmor = state_.lastBaseEvent;
    source_.send(baseArmor, 5000);
    require(state_.receivedOpponentBaseArmorOpen && !state_.event.stale && !state_.event.value->param
            && state_.lastBaseEvent->event_id == baseBeforeArmor->event_id
            && state_.lastBaseEvent->param == baseBeforeArmor->param
            && historyIs({assemblyTimeout, heavyBuffer, heavyBufferEmpty, bufferExpired, baseArmor}),
            "armor notification expired or replaced base control");
    source_.diagnosticReceived(QStringLiteral("已丢弃 Event 坏包：护甲展开应无参数"));
    require(state_.receivedOpponentBaseArmorOpen
            && historyIs({assemblyTimeout, heavyBuffer, heavyBufferEmpty, bufferExpired, baseArmor}),
            "invalid armor payload changed valid latest notification or history");
    source_.send(baseArmorEmpty, 5000);
    require(state_.receivedOpponentBaseArmorOpen && !state_.event.stale && state_.event.value->param == ""
            && session_.diagnostic().isEmpty()
            && historyIs({heavyBuffer, heavyBufferEmpty, bufferExpired, baseArmor, baseArmorEmpty}),
            "explicit-empty armor notification lost presence, order or diagnostic recovery");
    domain::RobotModuleData modules;
    modules.modular_42mm = 1;
    modules.big_shooter = 1;
    source_.send(modules);
    require(!state_.receivedModularLauncherInstalled,
            "module status or prior assembly reports fabricated an installation notification");
    modules.modular_42mm = 0;
    modules.big_shooter = 0;
    source_.send(modules);
    source_.send(moduleInstalled, 5000);
    require(state_.receivedModularLauncherInstalled && !state_.event.stale && !state_.event.value->param
            && state_.lastAssemblyResult == domain::AssemblyResult::BufferExpired
            && state_.robotModule.value && state_.robotModule.value->modular_42mm == 0
            && state_.robotModule.value->big_shooter == 0
            && historyIs({heavyBufferEmpty, bufferExpired, baseArmor, baseArmorEmpty, moduleInstalled}),
            "installation notification expired or replaced an independent result or module status");
    source_.diagnosticReceived(QStringLiteral("已丢弃 Event 坏包：重装安装 42 mm 模块事件未定义非空参数"));
    require(state_.receivedModularLauncherInstalled
            && historyIs({heavyBufferEmpty, bufferExpired, baseArmor, baseArmorEmpty, moduleInstalled}),
            "invalid installation payload changed valid latest notification or history");
    source_.send(moduleInstalledEmpty, 5000);
    require(state_.receivedModularLauncherInstalled && !state_.event.stale && state_.event.value->param == ""
            && session_.diagnostic().isEmpty()
            && historyIs({bufferExpired, baseArmor, baseArmorEmpty, moduleInstalled, moduleInstalledEmpty}),
            "explicit-empty installation notification lost presence, order or diagnostic recovery");
}

void EventSequence::checkRoundChange()
{
    game_.current_round = 2;
    source_.send(game_);
    require(eventsCleared(), "changed round retained event");
    source_.send(nextResult);
    require(historyIs({nextResult}) && state_.lastLargeRuneResult && state_.lastLargeRuneResult->activatedArms == 7
            && state_.lastLargeRuneResult->averageRings == "8.75" && !state_.lastActivatedRune,
            "first result of the new round did not start a fresh history");
    source_.send(largeRune);
    require(historyIs({nextResult, largeRune}) && state_.lastActivatedRune == domain::RuneSize::Large,
            "first activation of the new round did not follow its result");
    sendAll();
    const domain::EventData redBaseFull{7, "1"}, blueBaseTemporary{8, "2"};
    source_.send(blueBase);
    source_.send(redBaseFull);
    source_.send(blueBaseTemporary);
    require(historyIs({smallRune, runeResult, blueBase, redBaseFull, blueBaseTemporary}),
            "base control reports did not share one history with rune activations and results");
    for (int i = 0; i < 5; ++i) {
        source_.send(stopped);
    }
    require(historyIs({stopped, stopped, stopped, stopped, stopped}) && state_.lastOutpostEvent
            && state_.lastOutpostEvent->event_id == red.event_id && state_.lastOutpostEvent->param == red.param
            && state_.lastBaseEvent && state_.lastBaseEvent->event_id == blueBaseTemporary.event_id
            && state_.lastBaseEvent->param == blueBaseTemporary.param
            && state_.lastActivatedRune == domain::RuneSize::Small && state_.lastLargeRuneResult
            && state_.lastLargeRuneResult->activatedArms == 10 && state_.lastLargeRuneResult->averageRings == "9.6"
            && state_.lastAssemblyResult == domain::AssemblyResult::Success
            && state_.receivedHeavyBufferEntry && state_.receivedModularLauncherInstalled
            && state_.receivedOpponentBaseArmorOpen
            && state_.lastElimination && state_.lastElimination->victim.id == 1 && state_.lastElimination->winner.id == 101,
            "evicting events also cleared an independent latest notification");
}

void EventSequence::checkSessionReset()
{
    identity_.robot_id = 103;
    source_.send(identity_);
    sendAll();
    require(eventsCleared(), "wrong identity received event");
    identity_.robot_id = 3;
    source_.send(identity_);
    sendAll();
    source_.connectionChanged(domain::ConnectionState::RetryWaiting, "lost");
    require(eventsCleared(), "abandoned connection retained event");
    source_.connectionChanged(domain::ConnectionState::Connected, "reconnected");
    sendAll();
    require(eventsCleared(), "reconnection reused previous identity");
    source_.send(identity_);
    sendAll();
    session_.stop();
    session_.start();
    require(eventsCleared(), "manual restart retained event");
    source_.send(identity_);
    source_.send(bufferExpired);
    require(!state_.receivedHeavyBufferEntry && state_.lastAssemblyResult == domain::AssemblyResult::BufferExpired
            && historyIs({bufferExpired}), "buffer expiry fabricated an unreceived entry in the new session");
    source_.send(heavyBuffer);
    require(state_.receivedHeavyBufferEntry && historyIs({bufferExpired, heavyBuffer}),
            "new session did not record its own buffer-entry notification in arrival order");
    require(!state_.receivedOpponentBaseArmorOpen, "new session retained armor opening without a new event");
    source_.send(baseArmor);
    require(state_.receivedOpponentBaseArmorOpen && historyIs({bufferExpired, heavyBuffer, baseArmor}),
            "new session did not accept its first armor notification");
    require(!state_.receivedModularLauncherInstalled, "new session retained the previous installation notification");
    source_.send(moduleInstalled);
    require(state_.receivedModularLauncherInstalled && historyIs({bufferExpired, heavyBuffer, baseArmor, moduleInstalled}),
            "new session did not accept its first installation notification");
}

} // namespace eventCases

static void checkEvents()
{
    eventCases::EventSequence sequence;
    sequence.checkFirstOutpost();
    sequence.checkStaleIdentity();
    sequence.checkRuneAndBase();
    sequence.checkDuplicates();
    sequence.checkEliminationAndAssembly();
    sequence.checkArmorAndModules();
    sequence.checkRoundChange();
    sequence.checkSessionReset();
}

static void checkRespawnStatus()
{
    Source source;
    application::ClientSession session(source);
    session.configureIdentity(3, "test", domain::OperatorSeat::Infantry);
    session.start();
    const auto &sample = session.basicState().robotRespawn;
    domain::RobotRespawnData report;
    report.is_pending_respawn = true;
    report.total_respawn_progress = 10;
    report.current_respawn_progress = 10;
    report.can_free_respawn = true;
    report.gold_cost_for_respawn = 0;
    report.can_pay_for_respawn = false;
    domain::RobotStaticData identity;
    identity.robot_id = 3;
    identity.alive_state = 2;
    source.send(report);
    require(!sample.value, "respawn accepted before static identity");
    source.send(identity, 3000);
    source.send(report);
    require(!sample.value, "stale identity bound a respawn report");
    source.send(identity);
    source.send(report, 3000);
    require(sample.stale, "queued old respawn was treated as fresh");
    source.send(report);
    require(sample.value && !sample.stale && sample.value->gold_cost_for_respawn == 0
            && sample.value->can_pay_for_respawn == false
            && session.basicState().robotStatic.value->alive_state == 2,
            "complete progress changed life state or lost explicit zero");
    source.send(domain::RobotRespawnData{});
    require(sample.value && !sample.value->can_pay_for_respawn && !sample.value->total_respawn_progress,
            "empty respawn did not replace previous values");
    source.send(report);
    identity.alive_state.reset();
    source.send(identity);
    require(sample.value && !session.basicState().robotStatic.value->alive_state,
            "missing life state falsely confirmed a respawn");
    identity.alive_state = 1;
    source.send(identity);
    require(!sample.value, "observed return to life retained old respawn data");
    domain::GameData game;
    game.current_round = 1;
    source.send(game);
    source.send(report);
    game.current_round = 2;
    source.send(game);
    require(!sample.value, "round change retained respawn data");
    source.send(report);
    identity.robot_id = 103;
    source.send(identity);
    source.send(report);
    require(!sample.value, "mismatched identity retained respawn data");
    identity.robot_id = 3;
    source.send(identity);
    source.send(report);
    source.connectionChanged(domain::ConnectionState::RetryWaiting, "lost");
    source.connectionChanged(domain::ConnectionState::Connected, "reconnected");
    source.send(report);
    require(!sample.value, "reconnect reused the old respawn sample or identity");
    source.send(identity);
    source.send(report);
    session.stop();
    session.start();
    require(!sample.value, "session restart retained respawn data");
}

static void checkReadOnlySeat()
{
    using domain::ConnectionState;
    using domain::OperatorSeat;
    Source source;
    application::ClientSession session(source);
    session.configureIdentity(3, "local");
    require(session.seat() == OperatorSeat::Unspecified && !session.requestBusinessAction()
                && session.actionFeedback().contains(QStringLiteral("未指定")),
            "a robot ID must not select a seat");

    session.configureIdentity(1, "local", OperatorSeat::Infantry);
    require(session.seat() == OperatorSeat::Infantry && session.robotId() == 1
                && session.actionFeedback().isEmpty(), "seat must be independent of the robot");
    const auto denied = [&] {
        require(!session.requestBusinessAction() && session.actionFeedback().contains(QStringLiteral("只读")),
                "read-only request must be denied with a reason");
    };
    denied();
    session.start();
    require(session.actionFeedback().isEmpty(), "request crossed into a started session");
    session.configureIdentity(103, "other");
    require(session.seat() == OperatorSeat::Infantry && session.robotId() == 1,
            "live receive identity changed");
    for (auto phase : {ConnectionState::Connected, ConnectionState::RetryWaiting,
                       ConnectionState::Connecting, ConnectionState::Subscribing,
                       ConnectionState::Connected}) {
        emit source.connectionChanged(phase, "test phase");
        emit source.diagnosticReceived("receive diagnostic");
        denied();
        denied();
        require(session.connectionState() == phase && session.active()
                    && session.diagnostic() == "receive diagnostic",
                "a denied intent disturbed reception");
    }
    session.stop();
    require(!session.active() && session.actionFeedback().isEmpty() && source.starts == 1,
            "stop did not clear feedback or rejection started another connection");
    denied();
    session.stop();
    require(session.actionFeedback().isEmpty(), "repeated stop left offline feedback behind");
}

static void checkReentrantTransitions(Source &source, application::ClientSession &session,
                                      const domain::GameData &game, const domain::RobotDynamicData &dynamic)
{
    const auto &state = session.basicState();
    const auto beforeStarts = source.starts;
    QObject::connect(&session, &application::ClientSession::basicStateChanged, &session, [&] {
        session.stop();
        session.start();
    }, Qt::SingleShotConnection);
    session.start();
    require(source.starts == beforeStarts + 1 && session.active()
                && session.connectionState() == domain::ConnectionState::Connected,
            "replaced start opened the data source twice");
    emit source.connectionChanged(domain::ConnectionState::RetryWaiting, "retry before stop");
    QObject::connect(&session, &application::ClientSession::basicStateChanged, &session, [&] {
        session.start();
        source.send(game);
    }, Qt::SingleShotConnection);
    session.stop();
    require(source.starts == beforeStarts + 2 && session.active() && state.game.value
                && session.connectionState() == domain::ConnectionState::Connected,
            "finishing stop overwrote the new session");
    for (int i = 0; i < 100; ++i) {
        session.stop();
        source.send(dynamic);
        require(!session.basicState().robotDynamic.value, "stopped callback applied");
        session.start();
        require(!session.basicState().robotStatic.value, "identity crossed sessions");
    }
    session.stop();
}

static void checkSessionTransitions()
{
    Source source;
    application::ClientSession session(source);
    session.configureIdentity(103, "test");
    session.start();
    domain::RobotDynamicData dynamic;
    dynamic.current_health = 321;
    source.send(dynamic);
    require(!session.basicState().robotDynamic.value, "unbound dynamic accepted");
    domain::RobotStaticData identity;
    identity.robot_id = 103;
    identity.robot_type = 3;
    source.send(identity);
    source.send(dynamic);
    require(session.basicState().robotDynamic.value->current_health == 321, "HP not applied");
    domain::GameData game;
    game.stage_countdown_sec = -3;
    source.send(game);
    require(session.basicState().robotDynamic.value->current_health == 321, "other topic erased HP");
    game.stage_countdown_sec = 42;
    game.red_score = 0;
    source.send(game);
    require(session.basicState().game.value->stage_countdown_sec == 42, "correction refused");
    dynamic.current_health = 0;
    source.send(dynamic);
    require(session.basicState().robotDynamic.value->current_health == 0, "zero lost");
    source.send(domain::RobotDynamicData{});
    require(!session.basicState().robotDynamic.value->current_health, "missing optional retains old HP");
    dynamic.current_health = 321;
    source.send(dynamic);
    QEventLoop loop;
    QTimer::singleShot(1300, &loop, &QEventLoop::quit);
    loop.exec();
    require(session.basicState().robotDynamic.stale && !session.basicState().robotStatic.stale,
            "freshness must be per-topic");
    source.send(dynamic);
    require(!session.basicState().robotDynamic.stale, "fresh packet did not recover");
    source.send(dynamic, 1100);
    require(session.basicState().robotDynamic.stale, "queued old sample was made fresh");

    source.send(domain::GlobalUnitData{});
    source.send(domain::LogisticsData{});
    source.send(dynamic);
    const auto &state = session.basicState();
    require(state.game.value && state.units.value && state.logistics.value
                && state.robotStatic.value && state.robotDynamic.value, "five-topic setup failed");
    emit source.connectionChanged(domain::ConnectionState::RetryWaiting, "lost");
    require(session.active() && !state.game.value && !state.units.value && !state.logistics.value
                && !state.robotStatic.value && !state.robotDynamic.value,
            "retry must clear all topics and keep the session stoppable");
    for (auto phase : {domain::ConnectionState::RetryWaiting, domain::ConnectionState::Connecting,
                       domain::ConnectionState::Subscribing}) {
        emit source.connectionChanged(phase, "recovering");
        source.send(game);
        source.send(identity);
        source.send(dynamic);
        require(!state.game.value && !state.robotStatic.value && !state.robotDynamic.value,
                "message accepted before restored subscriptions");
    }
    emit source.connectionChanged(domain::ConnectionState::Connected, "ready again");
    source.send(domain::GlobalUnitData{});
    source.send(domain::LogisticsData{});
    source.send(dynamic);
    require(!state.units.value && !state.logistics.value && !state.robotDynamic.value,
            "identity from the lost connection was reused");
    source.send(identity);
    require(!state.robotDynamic.value, "pre-identity HP was replayed");
    source.send(dynamic);
    require(state.robotDynamic.value && !state.robotDynamic.stale
                && state.robotDynamic.value->current_health == 321, "fresh recovery failed");
    identity.robot_id = 3;
    source.send(identity);
    require(!session.basicState().robotDynamic.value && !session.diagnostic().isEmpty(),
            "wrong robot retained own HP");
    emit source.connectionChanged(domain::ConnectionState::RetryWaiting, "lost again");
    session.stop();
    emit source.connectionChanged(domain::ConnectionState::Connected, "late callback");
    source.send(identity);
    source.send(game);
    require(!session.active() && session.connectionState() == domain::ConnectionState::Disconnected
                && !state.game.value && !state.robotStatic.value, "stopped retry accepted callbacks");
    checkReentrantTransitions(source, session, game, dynamic);
}

static void checkConfiguration()
{
    QTemporaryDir directory;
    const auto load = [&](const QByteArray &json) {
        const auto path = directory.filePath("config.json");
        QFile file(path);
        require(file.open(QIODevice::WriteOnly), "temporary config open failed");
        require(file.write(json) == json.size(), "temporary config write failed");
        file.close();
        return config::loadConfig(path);
    };
    require(load(R"({"mode":"simulation"})").config->mqtt.host == "127.0.0.1", "simulation host");
    require(load(R"({"mode":"official"})").config->mqtt.host == "192.168.12.1", "official host");
    require(bool(load(R"({"mode":"preview"})").config), "preview mode rejected");
    for (const auto json : {R"({"mode":"official","mqtt":{"robotId":3}})",
                            R"({"mode":"simulation","seat":"unspecified","mqtt":{"robotId":103}})"}) {
        const auto result = load(json);
        require(result.config && result.config->seat == domain::OperatorSeat::Unspecified,
                "unspecified seat compatibility");
    }
    const auto infantry = load(R"({"mode":"simulation","seat":"infantry","mqtt":{"robotId":1}})");
    require(infantry.config && infantry.config->seat == domain::OperatorSeat::Infantry
                && infantry.config->mqtt.robotId == 1, "seat was derived from the robot ID");
    for (const auto json : {R"({"mode":"official","seat":"Infantry"})",
                            R"({"mode":"official","seat":"pilot"})",
                            R"({"mode":"simulation","seat":null})",
                            R"({"mode":"simulation","seat":3})",
                            R"({"mode":"simulation","seat":""})"}) {
        const auto result = load(json);
        require(!result.config && result.error.contains("seat"), "invalid seat silently accepted");
    }
    for (const auto &json : {R"({"mode":"simulation","mqtt":{"port":0}})",
                            R"({"mode":"simulation","mqtt":{"robotId":102}})",
                            R"({"mode":"simulation","mqtt":{"port":1.5}})",
                            R"({"mode":"simulation","mqtt":{"host":"tcp://bad"}})",
                            R"({"mode":"simulation","mqtt":{"unexpected":1}})",
                            R"({"mode":"simulation","mqtt":{"connectTimeoutMs":0}})"})
        require(!load(json).config, "invalid config accepted");
}

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        checkReadOnlySeat();
        checkHeatSamples();
        checkExperienceSamples();
        checkCurrentHealth();
        checkLastProjectileFireRate();
        checkDynamicCounts();
        checkCombatSamples();
        checkInjuryLifetime();
        checkRespawnStatus();
        checkMechanismTimers();
        checkEvents();
        checkSessionTransitions();
        checkConfiguration();
        std::cout << "PASS: state identity, correction, optional/zero, freshness, retry reset, "
                     "reentrant stop/start, 100 stops, config, independent read-only seat and rejected requests\n";
        return 0;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
