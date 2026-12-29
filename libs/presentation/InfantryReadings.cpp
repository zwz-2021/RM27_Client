#include "ClientViewModel.h"

#include "DisplayText.h"

#include <utility>

namespace rm27::presentation {

namespace {

QString runeStatusText(const domain::RuneReading &reading)
{
    using State = domain::RuneStatus;
    switch (reading.status()) {
    case State::Missing: return QStringLiteral("未提供");
    case State::Inactive: return QStringLiteral("未激活");
    case State::Activated: return QStringLiteral("已激活");
    case State::Unknown: return QStringLiteral("未知（%1）").arg(*reading.raw().rune_status);
    case State::Activating:
        const auto size = reading.activatingSize();
        if (!size) {
            return QStringLiteral("正在激活 · 大小待定");
        }
        return *size == domain::RuneSize::Small ? QStringLiteral("正在激活 · 小机关")
                                                : QStringLiteral("正在激活 · 大机关");
    }
    Q_UNREACHABLE();
}

QString runeAverageText(const domain::RuneReading &reading)
{
    using State = domain::RuneAverage;
    const auto value = float32Text(reading.raw().average_rings, true);
    switch (reading.averageState()) {
    case State::Missing: return QStringLiteral("未提供");
    case State::NotApplicable: return QStringLiteral("原值 %1 · 不适用").arg(value);
    case State::Unexpected: return QStringLiteral("原值 %1 · 与状态不符").arg(value);
    case State::Unconfirmed: return QStringLiteral("原值 %1 · 待核对").arg(value);
    case State::Zero: return QStringLiteral("原值 %1 · 暂无有效成绩").arg(value);
    case State::OutOfRange: return QStringLiteral("原值 %1 · 超出范围").arg(value);
    case State::Valid: return QStringLiteral("%1 环").arg(value);
    }
    Q_UNREACHABLE();
}

QString activatedArmsText(const domain::RuneReading &reading, bool invalidArms)
{
    const auto count = reading.raw().activated_arms;
    if (!count) {
        return QStringLiteral("未提供");
    }
    auto text = QStringLiteral("%1 个").arg(*count);
    if (invalidArms) {
        text += QStringLiteral(" · 超出范围");
    }
    return text;
}

} // namespace

void ClientViewModel::refreshPerformanceReading()
{
    QVariantMap next;
    if (infantrySeat() && session_.receivesPerformanceSelection()) {
        // §2.2.24 只展示服务器下发的选择。步兵客户端不提交性能，也不代填默认选项。
        const auto &sample = session_.basicState().performanceSelection;
        const auto *choice = fresh(sample);
        next = {
            {QStringLiteral("freshness"), status(sample)},
            {QStringLiteral("stale"), sample.stale},
            {QStringLiteral("available"), choice != nullptr},
            {QStringLiteral("chassis"), choice ? reportedName(choice->chassis, chassisNames) : missing},
            {QStringLiteral("shooter"), choice ? reportedName(choice->shooter, shooterNames) : missing}
        };
    }
    if (next == performanceReading_) {
        return;
    }
    performanceReading_ = std::move(next);
    emit performanceReadingChanged();
}

void ClientViewModel::refreshRuneReading()
{
    QVariantMap next;
    if (infantrySeat() && session_.receivesRuneStatus()) {
        const auto &sample = session_.basicState().rune;
        const auto *reading = fresh(sample);
        const bool invalidArms = reading && reading->armsState() == domain::RuneArms::OutOfRange;
        // 阶段和成绩适用性由 RuneReading 判读。显示原值不代表成绩有效。
        next = {
            {QStringLiteral("freshness"), status(sample)},
            {QStringLiteral("stale"), sample.stale},
            {QStringLiteral("available"), reading != nullptr},
            {QStringLiteral("status"), reading ? runeStatusText(*reading) : missing},
            {QStringLiteral("arms"), reading ? activatedArmsText(*reading, invalidArms) : missing},
            {QStringLiteral("invalidArms"), invalidArms},
            {QStringLiteral("average"), reading ? runeAverageText(*reading) : missing},
            {QStringLiteral("validScore"), reading && reading->validAverage().has_value()}
        };
        if (reading) {
            // 紧凑条只显示适用的平均成绩，原值和不适用原因保留在明细。
            const auto size = reading->activatingSize();
            next.insert(QStringLiteral("scoreApplicable"), size == domain::RuneSize::Large);
            next.insert(QStringLiteral("sizeKnown"), size.has_value());
            if (reading->raw().activated_arms) {
                next.insert(QStringLiteral("armCount"), *reading->raw().activated_arms);
            }
        }
    }
    if (next == runeReading_) {
        return;
    }
    runeReading_ = std::move(next);
    emit runeReadingChanged();
}

} // namespace rm27::presentation
