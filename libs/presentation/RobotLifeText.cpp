#include "ClientViewModel.h"

#include "DisplayText.h"

#include <array>

namespace rm27::presentation {

namespace {

const domain::RobotRespawnData *freshRespawn(const domain::BasicState &state)
{
    return fresh(state.robotStatic) ? fresh(state.robotRespawn) : nullptr;
}

} // namespace

QString ClientViewModel::injuryStatusText() const
{
    const auto &state = session_.basicState();
    return robotSampleStatus(state, state.robotInjury);
}

QString ClientViewModel::injurySummary() const
{
    const auto &state = session_.basicState();
    const auto *data = fresh(state.robotInjury);
    if (!data || !fresh(state.robotStatic)) {
        return {};
    }
    const QString killer = data->killer_id == 0 ? QStringLiteral("未检测到（0）") : number(data->killer_id);
    return QStringList{
        QStringLiteral("累计受伤 %1  ·  击杀者 ID %2").arg(number(data->total_damage), killer),
        QStringLiteral("撞击 %1  ·  17mm 弹丸 %2  ·  42mm 弹丸 %3  ·  飞镖溅射 %4")
            .arg(number(data->collision_damage), number(data->small_projectile_damage),
                 number(data->large_projectile_damage), number(data->dart_splash_damage)),
        QStringLiteral("模块离线 %1  ·  异常离线 %2  ·  判罚 %3  ·  服务器强制战亡 %4")
            .arg(number(data->module_offline_damage), number(data->offline_damage),
                 number(data->penalty_damage), number(data->server_kill_damage))
    }.join(QLatin1Char('\n'));
}

QString ClientViewModel::respawnStatusText() const
{
    const auto &state = session_.basicState();
    return robotSampleStatus(state, state.robotRespawn);
}

QString ClientViewModel::respawnSummary() const
{
    const auto *data = freshRespawn(session_.basicState());
    if (!data) {
        return {};
    }
    return QStringLiteral("待复活 %1  ·  读条进度 %2 / %3\n免费复活 %4  ·  付费复活 %5  ·  所需金币 %6")
        .arg(number(data->is_pending_respawn), number(data->current_respawn_progress),
             number(data->total_respawn_progress), number(data->can_free_respawn),
             number(data->can_pay_for_respawn), number(data->gold_cost_for_respawn));
}

double ClientViewModel::respawnProgressRatio() const
{
    const auto *data = freshRespawn(session_.basicState());
    if (!data || !data->current_respawn_progress || data->total_respawn_progress.value_or(0) == 0) {
        return -1;
    }
    return static_cast<double>(*data->current_respawn_progress) / *data->total_respawn_progress;
}

QString ClientViewModel::respawnLife() const
{
    const auto *identity = fresh(session_.basicState().robotStatic);
    if (!identity) {
        return QStringLiteral("等待本机器人静态状态");
    }
    QString detail = QStringLiteral("静态存活状态：") + enumeration(identity->alive_state,
        {QStringLiteral("未知"), QStringLiteral("存活"), QStringLiteral("战亡")});
    // 读条与存活状态独立同步，满进度也须等待明确存活。
    if (!identity->reportsAlive() && respawnProgressRatio() >= 1) {
        detail += QStringLiteral("  ·  读条已满，等待静态状态确认存活");
    }
    return detail;
}

QString ClientViewModel::operatorPenaltyNotice() const
{
    if (preview() || !domain::isOperatorSeat(session_.seat(), session_.robotId())
        || !session_.draftGeneration()) {
        return {};
    }
    // 判罚没有机器人编号，保留时长和原始数量，不能据此推定复活资格。
    const auto &penalty = session_.basicState().penaltyInfo.value;
    if (!penalty) {
        return {};
    }
    static const std::array<QString, 6> names{
        QStringLiteral("黄牌"), QStringLiteral("双方黄牌"), QStringLiteral("红牌"),
        QStringLiteral("超功率"), QStringLiteral("超热"), QStringLiteral("超射速")};
    const auto type = penalty->penalty_type.value_or(0);
    if (!type || type > names.size()) {
        return {};
    }
    const auto &title = names[type - 1];
    const auto duration = penalty->penalty_effect_sec
        ? QStringLiteral("%1 秒").arg(*penalty->penalty_effect_sec) : QStringLiteral("—");
    const auto summary = QStringLiteral("效果时长 %1 · 当前判罚数量 %2")
        .arg(duration, number(penalty->total_penalty_num));
    return QStringLiteral("最近判罚 · %1（%2） · %3 · 对象未知，复活资格以裁判系统同步为准。")
        .arg(title, number(penalty->penalty_type), summary);
}

} // namespace rm27::presentation
