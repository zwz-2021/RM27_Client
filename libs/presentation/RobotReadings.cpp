#include "ClientViewModel.h"

#include "ReadingFields.h"
#include "domain/ShotHeat.h"

namespace rm27::presentation {

QVariantMap ClientViewModel::staticReading() const
{
    auto result = readingFields(session_.basicState().robotStatic, [](QVariantMap &fields, const auto &robot) {
        addField(fields, QStringLiteral("connectionState"), robot.connection_state);
        addField(fields, QStringLiteral("fieldState"), robot.field_state);
        addField(fields, QStringLiteral("aliveState"), robot.alive_state);
        // 明细与原摘要共用枚举和小数格式，缺字段保持空键。
        if (robot.connection_state) {
            fields.insert(QStringLiteral("connectionText"), enumeration(robot.connection_state, robotConnectionNames));
        }
        if (robot.field_state) {
            fields.insert(QStringLiteral("fieldText"), enumeration(robot.field_state, robotFieldNames));
        }
        if (robot.alive_state) {
            fields.insert(QStringLiteral("aliveText"), enumeration(robot.alive_state, robotLifeNames));
        }
        if (robot.performance_system_shooter) {
            fields.insert(QStringLiteral("shooterText"), enumeration(robot.performance_system_shooter, shooterNames));
        }
        if (robot.performance_system_chassis) {
            fields.insert(QStringLiteral("chassisText"), enumeration(robot.performance_system_chassis, chassisNames));
        }
        if (robot.heat_cooldown_rate) {
            fields.insert(QStringLiteral("cooldownText"), float32Text(robot.heat_cooldown_rate));
        }
        fields.insert(QStringLiteral("reportsDeath"), robot.reportsDeath());
        fields.insert(QStringLiteral("reportsAlive"), robot.reportsAlive());
        addField(fields, QStringLiteral("robotId"), robot.robot_id);
        addField(fields, QStringLiteral("robotType"), robot.robot_type);
        addField(fields, QStringLiteral("performanceSystemShooter"), robot.performance_system_shooter);
        addField(fields, QStringLiteral("performanceSystemChassis"), robot.performance_system_chassis);
        addField(fields, QStringLiteral("level"), robot.level);
        addField(fields, QStringLiteral("maxHealth"), robot.max_health);
        addField(fields, QStringLiteral("maxHeat"), robot.max_heat);
        addField(fields, QStringLiteral("heatCooldownRate"), robot.heat_cooldown_rate);
        addField(fields, QStringLiteral("maxPowerWatts"), robot.max_power);
        addField(fields, QStringLiteral("maxBufferEnergyJoules"), robot.max_buffer_energy);
        addField(fields, QStringLiteral("maxChassisEnergy"), robot.max_chassis_energy);
        fields.insert(QStringLiteral("typeMismatch"), robot.hasTypeMismatch());
    });
    // 被拒报文不作为已接收的本机身份。缺编号与实收编号不同，须分别提示。
    result.insert(QStringLiteral("identityRejected"), session_.identityRejected());
    addField(result, QStringLiteral("rejectedRobotId"), session_.rejectedRobotId());
    return result;
}

QVariantMap ClientViewModel::dynamicReading() const
{
    return readingFields(session_.basicState().robotDynamic, [this](QVariantMap &fields, const auto &robot) {
        fields.insert(QStringLiteral("currentLife"), session_.hasCurrentLifeDynamic());
        addField(fields, QStringLiteral("currentHealth"), robot.current_health);
        addField(fields, QStringLiteral("currentHeat"), robot.current_heat);
        if (robot.current_heat) {
            fields.insert(QStringLiteral("currentHeatText"), float32Text(robot.current_heat, true));
        }
        if (const auto heat = session_.groundHeat()) {
            const auto relation = heat->relation();
            if (relation != domain::ShotHeat::Relation::Unknown) {
                fields.insert(QStringLiteral("heatAboveLimit"), relation == domain::ShotHeat::Relation::AboveLimit);
            }
        }
        addField(fields, QStringLiteral("lastProjectileFireRate"), robot.last_projectile_fire_rate);
        if (robot.last_projectile_fire_rate) {
            fields.insert(QStringLiteral("lastFireRateText"), float32Text(robot.last_projectile_fire_rate));
        }
        addField(fields, QStringLiteral("reserved"), robot.reserved);
        addField(fields, QStringLiteral("currentBufferEnergyJoules"), robot.current_buffer_energy);
        addField(fields, QStringLiteral("currentExperience"), robot.current_experience);
        addField(fields, QStringLiteral("experienceForUpgrade"), robot.experience_for_upgrade);
        addField(fields, QStringLiteral("totalProjectilesFired"), robot.total_projectiles_fired);
        addField(fields, QStringLiteral("remainingAmmo"), robot.remaining_ammo);
        addField(fields, QStringLiteral("isOutOfCombat"), robot.is_out_of_combat);
        addField(fields, QStringLiteral("outOfCombatCountdownSec"), robot.out_of_combat_countdown);
        addField(fields, QStringLiteral("canRemoteHeal"), robot.can_remote_heal);
        addField(fields, QStringLiteral("canRemoteAmmo"), robot.can_remote_ammo);
    });
}

QVariantMap ClientViewModel::injuryReading() const
{
    return readingFields(session_.basicState().robotInjury, [](QVariantMap &fields, const auto &injury) {
        // §2.2.8 每包是本次存活的累计快照，不从各类损伤反算总值。
        addField(fields, QStringLiteral("totalDamage"), injury.total_damage);
        addField(fields, QStringLiteral("collisionDamage"), injury.collision_damage);
        addField(fields, QStringLiteral("smallProjectileDamage"), injury.small_projectile_damage);
        addField(fields, QStringLiteral("largeProjectileDamage"), injury.large_projectile_damage);
        addField(fields, QStringLiteral("dartSplashDamage"), injury.dart_splash_damage);
        addField(fields, QStringLiteral("moduleOfflineDamage"), injury.module_offline_damage);
        addField(fields, QStringLiteral("offlineDamage"), injury.offline_damage);
        addField(fields, QStringLiteral("penaltyDamage"), injury.penalty_damage);
        addField(fields, QStringLiteral("serverKillDamage"), injury.server_kill_damage);
        addField(fields, QStringLiteral("killerId"), injury.killer_id);
        if (injury.killer_id) {
            fields.insert(QStringLiteral("killerText"), killerIdText(injury.killer_id));
        }
    });
}

QVariantMap ClientViewModel::respawnReading() const
{
    return readingFields(session_.basicState().robotRespawn, [](QVariantMap &fields, const auto &report) {
        // 免费、付费与进度都是独立字段。是否能请求由会话另行核验。
        addField(fields, QStringLiteral("isPendingRespawn"), report.is_pending_respawn);
        addField(fields, QStringLiteral("totalRespawnProgress"), report.total_respawn_progress);
        addField(fields, QStringLiteral("currentRespawnProgress"), report.current_respawn_progress);
        addField(fields, QStringLiteral("canFreeRespawn"), report.can_free_respawn);
        addField(fields, QStringLiteral("goldCostForRespawn"), report.gold_cost_for_respawn);
        addField(fields, QStringLiteral("canPayForRespawn"), report.can_pay_for_respawn);
    });
}

} // namespace rm27::presentation
