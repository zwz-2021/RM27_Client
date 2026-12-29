#include "ClientViewModel.h"

#include "DisplayText.h"
#include "SentryModeText.h"
#include "domain/SentryEffect.h"
#include "domain/SentryTiming.h"

#include <utility>

namespace rm27::presentation {

namespace {

QString sentrySelectionLabel(domain::SentrySelectionWindow window)
{
    using Window = domain::SentrySelectionWindow;
    switch (window) {
    case Window::NotStarted: return QStringLiteral("尚未开始");
    case Window::Preparation: return QStringLiteral("准备期，须在自检前选择");
    case Window::Closed: return QStringLiteral("已截止");
    case Window::Unknown: return QStringLiteral("时段未知");
    }
    Q_UNREACHABLE();
}

QString postureLabel(const domain::SentryStatusSync &report)
{
    using Posture = domain::SentryPosture;
    const auto posture = report.posture();
    if (!posture) {
        return report.posture_id ? QStringLiteral("未知值 %1").arg(*report.posture_id) : QStringLiteral("未提供");
    }
    switch (*posture) {
    case Posture::Attack: return QStringLiteral("进攻");
    case Posture::Defense: return QStringLiteral("防御");
    case Posture::Movement: return QStringLiteral("移动");
    }
    Q_UNREACHABLE();
}

QString flagLabel(std::optional<bool> flag)
{
    return flag ? number(flag) : QStringLiteral("未提供");
}

QString heatEffect(domain::SentryEffect::Heat heat)
{
    using Heat = domain::SentryEffect::Heat;
    switch (heat) {
    case Heat::NoHeat: return QStringLiteral("热量保持为 0");
    case Heat::TripleGain: return QStringLiteral("3 倍热量冷却增益");
    case Heat::DoubleGain: return QStringLiteral("2 倍热量冷却增益");
    case Heat::OneThird: return QStringLiteral("冷却速率降至 1/3");
    }
    Q_UNREACHABLE();
}

QString powerEffect(domain::SentryEffect::Power power)
{
    using Power = domain::SentryEffect::Power;
    switch (power) {
    case Power::Half: return QStringLiteral("底盘功率上限降至 1/2");
    case Power::Limit200W: return QStringLiteral("底盘功率上限提高到 200 W");
    case Power::Gain150: return QStringLiteral("1.5 倍底盘功率增益");
    case Power::Gain120: return QStringLiteral("1.2 倍底盘功率增益");
    }
    Q_UNREACHABLE();
}

} // namespace

QString ClientViewModel::sentryEffectText() const
{
    if (!commanderSeat() || !session_.receivesSentryStatus() || !seatIdentityIssue().isEmpty()) {
        return {};
    }
    const auto *report = fresh(session_.basicState().sentryStatus);
    if (!report) {
        return {};
    }

    // 表 5-28 只解释单项姿态。两个标志冲突时保留实收值，不任选其中一项。
    const auto effect = domain::sentryEffect(*report);
    if (!effect) {
        if (report->is_powered == true && report->is_weakened == true) {
            return QStringLiteral("弱化和强化同时上报，姿态效果待确认。");
        }
        return QStringLiteral("姿态未知或标志不全，暂不能判读效果。");
    }
    const auto defense = effect->defensePercent < 0
        ? QStringLiteral("易伤 %1%").arg(-effect->defensePercent)
        : QStringLiteral("防御增益 %1%").arg(effect->defensePercent);
    return QStringLiteral("姿态效果 · %1，%2，%3。")
        .arg(defense, powerEffect(effect->power), heatEffect(effect->heat));
}

void ClientViewModel::refreshSentryReading()
{
    refreshSentryQuotes();

    QVariantMap next;
    if (commanderSeat() && session_.receivesSentryStatus()) {
        const auto &sample = session_.basicState().sentryStatus;
        const auto issue = seatIdentityIssue();
        const auto generation = session_.draftGeneration();
        // 过期样本仅供诊断。收到新包但未填某个标志时，单独提示该项未提供。
        const auto *raw = issue.isEmpty() ? fresh(sample) : nullptr;
        // 同步没有累计或切换时间，阈值仅用于对照，不能按收包时间启动倒计时。
        using Timing = domain::SentryTiming;
        next = {
            {QStringLiteral("hasReport"), raw != nullptr},
            {QStringLiteral("weakenedAfterSeconds"), Timing::weakenedAfterMs / 1000},
            {QStringLiteral("poweredLimitSeconds"), Timing::poweredLimitMs / 1000},
            {QStringLiteral("cooldownSeconds"), Timing::cooldownSeconds},
            {QStringLiteral("localPostureCooldown"), generation && session_.sentryPostureRequestCoolingDown()},
            {QStringLiteral("freshness"), issue.isEmpty() ? status(sample) : issue},
            {QStringLiteral("attention"), !issue.isEmpty() || sample.stale},
            {QStringLiteral("selectionWindow"), sentrySelectionLabel(session_.sentrySelectionWindow())},
            {QStringLiteral("modeReport"), sentryModeFields(session_.sentryModeReport())},
            {QStringLiteral("modeSelectionError"), session_.sentryModeSelectionError(generation)},
            {QStringLiteral("interventionError"), session_.sentryInterventionError(generation)},
            {QStringLiteral("posture"), raw ? postureLabel(*raw) : missing},
            {QStringLiteral("weakened"), raw ? flagLabel(raw->is_weakened) : missing},
            {QStringLiteral("powered"), raw ? flagLabel(raw->is_powered) : missing}
        };
        if (const auto policy = session_.sentryIntervention()) {
            if (policy->stock && policy->stock->health) {
                next.insert(QStringLiteral("health"), *policy->stock->health);
            }
            if (policy->balance) {
                next.insert(QStringLiteral("balance"), *policy->balance);
            }
            if (const auto price = policy->heal.price()) {
                next.insert(QStringLiteral("healBaseCoins"), *price);
            }
            next.insert(QStringLiteral("healDelaySeconds"), domain::RemoteHeal::delaySeconds);
        }
    }
    if (next != sentryReading_) {
        sentryReading_ = std::move(next);
        emit sentryReadingChanged();
    }
}

} // namespace rm27::presentation
