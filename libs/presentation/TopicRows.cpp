#include "ClientViewModel.h"

#include "DisplayText.h"

#include <utility>

namespace rm27::presentation {

QString ClientViewModel::customByteSummary() const
{
    const auto &sample = session_.basicState().customByteBlock;
    const auto *block = fresh(sample);
    if (!block) {
        return status(sample);
    }
    // §2.2.20 长度只计二进制内容，一个值为 0 的字节不能按空字符串处理。
    if (!block->data) {
        return QStringLiteral("未提供数据字段");
    }
    const auto contentBytes = block->data->size();
    return contentBytes ? QStringLiteral("%1 字节").arg(contentBytes) : QStringLiteral("0 字节（空）");
}

void ClientViewModel::refreshOverviewRows()
{
    auto modules = buildModuleRows();
    auto topics = buildTopicRows(TopicDetail::Overview);
    const bool modulesChanged = modules != moduleRows_;
    const bool topicsChanged = topics != visibleTopicRows_;

    // 两组列表先一起替换。任一信号触发的读取都应看到同一次同步的结果。
    if (modulesChanged) {
        moduleRows_ = std::move(modules);
    }
    if (topicsChanged) {
        visibleTopicRows_ = std::move(topics);
    }
    if (modulesChanged) {
        emit moduleRowsChanged();
    }
    if (topicsChanged) {
        emit visibleTopicRowsChanged();
    }
}

QVariantList ClientViewModel::topicStates() const
{
    return buildTopicRows(TopicDetail::Diagnostics);
}

QVariantList ClientViewModel::buildTopicRows(TopicDetail detail) const
{
    const auto topicEntry = [detail](const QString &topic, const auto &sample) {
        QVariantMap row{
            {QStringLiteral("topic"), topic},
            {QStringLiteral("state"), status(sample)},
            {QStringLiteral("received"), sample.value.has_value()},
            {QStringLiteral("stale"), sample.stale}
        };
        if (detail == TopicDetail::Diagnostics) {
            row.insert(QStringLiteral("receivedAtMs"), static_cast<qlonglong>(sample.receivedAtMs));
        }
        return row;
    };

    // 保持界面和导出的顺序一致。分席报文沿用会话的实际接收范围。
    const auto &state = session_.basicState();
    QVariantList entries{
        topicEntry(QStringLiteral("GameStatus"), state.game),
        topicEntry(QStringLiteral("GlobalUnitStatus"), state.units),
        topicEntry(QStringLiteral("GlobalLogisticsStatus"), state.logistics),
        topicEntry(QStringLiteral("GlobalSpecialMechanism"), state.globalSpecialMechanism),
        topicEntry(QStringLiteral("Event"), state.event),
        topicEntry(QStringLiteral("RobotStaticStatus"), state.robotStatic),
        topicEntry(QStringLiteral("RobotDynamicStatus"), state.robotDynamic),
        topicEntry(QStringLiteral("RobotModuleStatus"), state.robotModule),
        topicEntry(QStringLiteral("RobotInjuryStat"), state.robotInjury),
        topicEntry(QStringLiteral("RobotRespawnStatus"), state.robotRespawn)
    };
    if (session_.receivesRuneStatus()) {
        entries.append(topicEntry(QStringLiteral("RuneStatusSync"), state.rune));
    }
    if (session_.receivesPerformanceSelection()) {
        entries.append(topicEntry(QStringLiteral("RobotPerformanceSelectionSync"), state.performanceSelection));
    }
    if (domain::isHeavySeat(session_.seat(), session_.robotId())) {
        entries.append(topicEntry(QStringLiteral("Buff"), state.lastBuff));
    }
    if (session_.receivesTechCoreMotionState()) {
        entries.append(topicEntry(QStringLiteral("TechCoreMotionStateSync"), state.techCoreMotionState));
    }
    if (domain::isOperatorSeat(session_.seat(), session_.robotId())) {
        entries.append(topicEntry(QStringLiteral("PenaltyInfo"), state.penaltyInfo));
        entries.append(topicEntry(QStringLiteral("CustomByteBlock"), state.customByteBlock));
    }
    if (session_.receivesOwnPosition()) {
        entries.append(topicEntry(QStringLiteral("RobotPosition"), state.robotPosition.sample));
    }
    if (session_.receivesSentryPosition()) {
        entries.append(topicEntry(QStringLiteral("RobotPosition"), state.sentryPosition.sample));
    }
    if (session_.receivesSentryStatus()) {
        entries.append(topicEntry(QStringLiteral("SentryStatusSync"), state.sentryStatus));
    }
    if (session_.receivesSentryCtrlResult()) {
        entries.append(topicEntry(QStringLiteral("SentryCtrlResult"), state.sentryResults.latest));
    }
    if (session_.receivesDartStatus()) {
        entries.append(topicEntry(QStringLiteral("DartSelectTargetStatusSync"), state.dartStatus));
    }
    return entries;
}

} // namespace rm27::presentation
