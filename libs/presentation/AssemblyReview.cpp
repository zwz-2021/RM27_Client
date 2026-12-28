#include "ClientViewModel.h"

#include "DecimalInput.h"
#include "domain/AssemblyProtection.h"
#include "domain/AssemblyTiming.h"

namespace rm27::presentation {

QVariantMap ClientViewModel::assemblyProtectionReview() const
{
    const auto record = session_.assemblyProtection();
    QVariantMap values{
        {QStringLiteral("limitMs"), domain::assemblyProtectionLimitMs},
        {QStringLiteral("known"), record.has_value()}
    };
    if (!record) {
        return values;
    }

    // 只展示最后一次核对的时刻和余额，UI 刷新不能据此自行走时。
    const auto last = record->lastObservation();
    values.insert(QStringLiteral("elapsedMs"), last.elapsedMs);
    values.insert(QStringLiteral("highestSuccess"), last.highestSuccess);
    values.insert(QStringLiteral("assembling"), last.assembling);
    values.insert(QStringLiteral("zoneActive"), last.zoneActive);
    values.insert(QStringLiteral("usedMs"), record->usedMs());
    values.insert(QStringLiteral("remainingMs"), record->remainingMs());
    return values;
}

QString ClientViewModel::recordAssemblyProtection(const QString &context, const QString &elapsedMs,
                                                  int highestSuccess, bool assembling, bool zoneActive,
                                                  const QString &baselineUsedMs)
{
    const auto time = decimalInput(elapsedMs);
    if (!time || highestSuccess < 0 || highestSuccess > static_cast<int>(domain::maxAssemblyDifficulty)) {
        return QStringLiteral("请填写本局比赛已用毫秒，并明确是否已成功及最高难度。");
    }

    std::optional<qint64> usedMs;
    if (!baselineUsedMs.trimmed().isEmpty()) {
        usedMs = decimalInput(baselineUsedMs);
        if (!usedMs) {
            return QStringLiteral("基准已用时间须填非负整数毫秒。");
        }
    }
    const domain::AssemblyObservation at{*time, static_cast<unsigned>(highestSuccess), assembling, zoneActive};
    return session_.recordAssemblyProtection(context.toULongLong(), at, usedMs);
}

QString ClientViewModel::clearAssemblyProtection(const QString &context)
{
    return session_.clearAssemblyProtection(context.toULongLong());
}

namespace {

std::optional<domain::AssemblyInterval> intervalFor(const QString &key)
{
    using Rule = domain::AssemblyInterval;
    if (key == QStringLiteral("retry")) {
        return Rule::Retry;
    }
    if (key == QStringLiteral("missingCard")) {
        return Rule::MissingCard;
    }
    if (key == QStringLiteral("withdrawal")) {
        return Rule::Withdrawal;
    }
    if (key == QStringLiteral("dualCore")) {
        return Rule::DualCore;
    }
    if (key == QStringLiteral("pairedStep")) {
        return Rule::PairedStep;
    }
    return std::nullopt;
}

QString intervalState(domain::AssemblyTimingState state)
{
    using State = domain::AssemblyTimingState;
    switch (state) {
    case State::Waiting: return QStringLiteral("waiting");
    case State::RetryDelayOver: return QStringLiteral("retryDelayOver");
    case State::BeforeDeadline: return QStringLiteral("beforeDeadline");
    case State::DeadlineReached: return QStringLiteral("deadlineReached");
    case State::InTime: return QStringLiteral("inTime");
    case State::Late: return QStringLiteral("late");
    case State::Exempt: return QStringLiteral("exempt");
    }
    Q_UNREACHABLE();
}

QString intervalText(domain::AssemblyInterval rule, const domain::AssemblyTiming &result)
{
    using State = domain::AssemblyTimingState;
    const bool missingCard = rule == domain::AssemblyInterval::MissingCard;
    switch (result.state) {
    case State::Waiting:
        return QStringLiteral("确认未通过，仍需等待 %1 毫秒。").arg(result.remainingMs());
    case State::RetryDelayOver:
        return QStringLiteral("确认重试间隔已满，仍需核对本次装配状态。");
    case State::BeforeDeadline:
        return (missingCard ? QStringLiteral("连续缺卡距离失败判定还有 %1 毫秒。")
                            : QStringLiteral("战亡撤离窗口还剩 %1 毫秒。抓取后战亡须手动取消装配。"))
            .arg(result.remainingMs());
    case State::DeadlineReached:
        return missingCard ? QStringLiteral("连续缺卡达到失败退出及回收条件，请核对实际结果。")
                           : QStringLiteral("战亡撤离窗口已到期，请核对科技核心回收状态。");
    case State::Exempt:
        return QStringLiteral("步骤 1 和 4 免核对同一步间隔，仍受四级总窗约束。");
    case State::InTime:
        return QStringLiteral("本项满足时间要求，尚余 %1 毫秒。").arg(result.remainingMs());
    case State::Late:
        return QStringLiteral("本项超时 %1 毫秒。").arg(result.intervalMs - *result.limitMs);
    }
    Q_UNREACHABLE();
}

} // namespace

QVariantMap ClientViewModel::reviewAssemblyTiming(const QString &context, const QString &rule,
                                                  const QString &firstMs, const QString &secondMs, int step) const
{
    const auto generation = session_.draftGeneration();
    if (!heavySeat() || !generation || context.toULongLong() != generation) {
        return {{QStringLiteral("error"), QStringLiteral("请在当前重装席重新核对时刻。")}};
    }
    const auto interval = intervalFor(rule);
    const auto first = decimalInput(firstMs);
    const auto second = decimalInput(secondMs);
    if (!interval || !first || !second) {
        return {{QStringLiteral("error"), QStringLiteral("请选择核对项并填写两个比赛时刻（整数毫秒）。")}};
    }
    const auto result = domain::assemblyTiming(*interval, *first, *second, step);
    if (!result) {
        return {{QStringLiteral("error"), QStringLiteral("请核对本局时间范围、先后顺序或协同步骤编号。")}};
    }

    QVariantMap reading{
        {QStringLiteral("state"), intervalState(result->state)},
        {QStringLiteral("intervalMs"), result->intervalMs},
        {QStringLiteral("text"), intervalText(*interval, *result)},
        {QStringLiteral("exempt"), !result->limitMs.has_value()}
    };
    if (result->limitMs) {
        reading.insert(QStringLiteral("limitMs"), *result->limitMs);
        reading.insert(QStringLiteral("remainingMs"), result->remainingMs());
    }
    return reading;
}

} // namespace rm27::presentation
