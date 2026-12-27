#include "ClientViewModel.h"

#include "DisplayText.h"

namespace rm27::presentation {

namespace {

template<class T>
QString withUnit(const std::optional<T> &value, const QString &unit)
{
    return value ? number(value) + unit : missing;
}

QString staticTypeWarning(const domain::RobotStaticData &robot)
{
    return robot.hasTypeMismatch() ? QStringLiteral("\nID 与类型不一致，按报文 ID 解释。") : QString{};
}

} // namespace

QString ClientViewModel::healthText() const
{
    const auto *value = fresh(session_.basicState().robotDynamic);
    return value ? number(value->current_health) : missing;
}

QString ClientViewModel::dynamicStatusText() const
{
    return status(session_.basicState().robotDynamic);
}

QString ClientViewModel::dynamicSummary() const
{
    const auto &sample = session_.basicState().robotDynamic;
    const auto *value = fresh(sample);
    if (!value) {
        return unavailable(sample);
    }
    return QStringLiteral("当前热量 %1  ·  剩余允许发弹量 %2\n"
                          "上次弹丸射速 %3  ·  当前缓冲能量 %4\n"
                          "当前经验 %5  ·  距下级仍需 %6  ·  累计发弹 %7\n"
                          "脱战 %8  ·  脱战倒计时 %9\n"
                          "可远程回血 %10  ·  可远程补弹 %11")
        .arg(number(value->current_heat), number(value->remaining_ammo),
             float32Text(value->last_projectile_fire_rate), withUnit(value->current_buffer_energy, QStringLiteral(" J")),
             number(value->current_experience), number(value->experience_for_upgrade),
             number(value->total_projectiles_fired), number(value->is_out_of_combat),
             withUnit(value->out_of_combat_countdown, QStringLiteral(" 秒")))
        .arg(number(value->can_remote_heal), number(value->can_remote_ammo));
}

QString ClientViewModel::robotIdentityText() const
{
    const auto *value = fresh(session_.basicState().robotStatic);
    if (!value) {
        return missing;
    }
    return QStringLiteral("ID %1 · %2").arg(number(value->robot_id), roleName(value->role()));
}

QString ClientViewModel::staticSummary() const
{
    const auto &sample = session_.basicState().robotStatic;
    const auto *value = fresh(sample);
    if (!value) {
        return unavailable(sample);
    }
    // 最大底盘能量没有已确认的单位，显示原值。类型冲突时仍按报文 ID 解释。
    return QStringLiteral("机器人连接 %1  ·  在场 %2  ·  存活 %3\n"
                          "血量上限 %4  ·  等级 %5  ·  类型原值 %6\n"
                          "热量上限 %7  ·  每秒冷却 %8\n"
                          "最大功率 %9  ·  最大缓冲能量 %10  ·  最大底盘能量 %11\n"
                          "发射性能 %12  ·  底盘性能 %13")
        .arg(enumeration(value->connection_state, {QStringLiteral("未连接"), QStringLiteral("连接")}),
             enumeration(value->field_state, {QStringLiteral("上场"), QStringLiteral("未上场")}),
             enumeration(value->alive_state, {QStringLiteral("未知"), QStringLiteral("存活"), QStringLiteral("战亡")}),
             withUnit(value->max_health, QStringLiteral(" 点")),
             number(value->level), number(value->robot_type),
             number(value->max_heat), float32Text(value->heat_cooldown_rate),
             withUnit(value->max_power, QStringLiteral(" W")))
        .arg(withUnit(value->max_buffer_energy, QStringLiteral(" J")), number(value->max_chassis_energy),
             enumeration(value->performance_system_shooter, {QStringLiteral("未知值 0"), QStringLiteral("冷却"), QStringLiteral("爆发")}),
             enumeration(value->performance_system_chassis, {QStringLiteral("未知值 0"), QStringLiteral("血量"), QStringLiteral("功率")}))
        + staticTypeWarning(*value);
}

QString ClientViewModel::groundHeatText() const
{
    const auto heat = session_.groundHeat();
    if (!heat) {
        return {};
    }
    const auto values = QStringLiteral("射击热量 %1 / 上限 %2 · ")
        .arg(float32Text(heat->current)).arg(heat->limit);
    using Relation = domain::ShotHeat::Relation;
    switch (heat->relation()) {
    case Relation::AboveLimit:
        return values + QStringLiteral("高于上限，判罚和图传以实际接收为准");
    case Relation::PositiveWithinLimit:
        return values + QStringLiteral("未超上限，尚未回零");
    case Relation::Zero:
        return values + QStringLiteral("当前为零，解锁以裁判系统为准");
    case Relation::Unknown:
        return values + QStringLiteral("暂不判定是否超限");
    }
    return {};
}

} // namespace rm27::presentation
