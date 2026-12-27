#include "ClientViewModel.h"

#include "DisplayText.h"

#include <QStringList>
#include <algorithm>
#include <utility>

namespace rm27::presentation {

void ClientViewModel::setDiagnosticSnapshotSaver(std::function<void()> save)
{
    saveSnapshot_ = std::move(save);
}

void ClientViewModel::saveDiagnosticSnapshot()
{
    if (snapshotSaving_) return;
    if (!saveSnapshot_) {
        finishDiagnosticSnapshotSave(false, QStringLiteral("诊断保存入口不可用。"));
        return;
    }
    snapshotSaving_ = true;
    snapshotSaveFeedback_ = QStringLiteral("正在保存本次采样……");
    emit snapshotSaveChanged();
    saveSnapshot_();
}

void ClientViewModel::finishDiagnosticSnapshotSave(bool success, const QString &detail)
{
    snapshotSaving_ = false;
    snapshotSaveFeedback_ = (success ? QStringLiteral("已保存诊断快照：\n") : QStringLiteral("保存失败：\n")) + detail;
    emit snapshotSaveChanged();
}

ClientViewModel::ClientViewModel(application::ClientSession &session,
                               std::optional<domain::RunMode> mode,
                               QString startupError, QString logPath, QObject *parent, bool simulationPreview)
    : QObject(parent), session_(session), mode_(mode), simulationPreview_(simulationPreview),
      startupError_(std::move(startupError)), logPath_(std::move(logPath))
{
    connect(&session_, &application::ClientSession::stateChanged,
            this, &ClientViewModel::stateChanged);
    connect(&session_, &application::ClientSession::snapshotChanged,
            this, &ClientViewModel::snapshotChanged);
    connect(&session_, &application::ClientSession::basicStateChanged,
            this, &ClientViewModel::basicStateChanged);
    // 先刷新模块行，再让自检和外部观察者读取，避免拿到上次身份的模块。
    connect(this, &ClientViewModel::topicStatesChanged, this, &ClientViewModel::refreshOverviewRows);
    refreshOverviewRows();
    connect(this, &ClientViewModel::identityChanged, this, &ClientViewModel::topicStatesChanged);
    connect(this, &ClientViewModel::basicStateChanged, this, &ClientViewModel::topicStatesChanged);
    connect(&session_, &application::ClientSession::diagnosticChanged,
            this, &ClientViewModel::diagnosticChanged);
    connect(&session_, &application::ClientSession::identityChanged,
            this, &ClientViewModel::identityChanged);
    connect(&session_, &application::ClientSession::actionFeedbackChanged,
            this, &ClientViewModel::actionFeedbackChanged);
    constexpr int packetAgeRefreshMs = 200;
    udpPacketAgeRefresh_.setInterval(packetAgeRefreshMs);
    connect(&udpPacketAgeRefresh_, &QTimer::timeout, this, &ClientViewModel::udpPacketAgeChanged);
    bindOperatorState();

    // 身份或报文变化时重新判读，并在首屏加载前按当前会话初始化一次。
    const auto bindReading = [this](void (ClientViewModel::*refresh)()) {
        connect(this, &ClientViewModel::basicStateChanged, this, refresh);
        connect(this, &ClientViewModel::identityChanged, this, refresh);
        (this->*refresh)();
    };
    bindReading(&ClientViewModel::refreshPerformanceReading);
    bindReading(&ClientViewModel::refreshTechCoreReading);
    bindReading(&ClientViewModel::refreshSentryReading);
    bindReading(&ClientViewModel::refreshDartReading);
    bindReading(&ClientViewModel::refreshSentryResultReading);
    bindReading(&ClientViewModel::refreshRuneReading);

    connect(this, &ClientViewModel::stateChanged, this, &ClientViewModel::refreshSelfCheck);
    connect(this, &ClientViewModel::basicStateChanged, this, &ClientViewModel::refreshSelfCheck);
    connect(this, &ClientViewModel::identityChanged, this, &ClientViewModel::refreshSelfCheck);
    connect(this, &ClientViewModel::udpChanged, this, &ClientViewModel::refreshSelfCheck);
    connect(this, &ClientViewModel::udpPacketAgeChanged, this, &ClientViewModel::refreshSelfCheck);
    refreshSelfCheck();
}

static QString positionSummary(const QString &title, const domain::PositionReading &reading)
{
    using Reason = domain::PositionReading::Rejection;
    auto text = title + status(reading.sample);
    if (const auto *raw = fresh(reading.sample)) {
        text += QStringLiteral(" · X %1 m  Y %2 m  Z %3 m  朝向 %4")
                    .arg(float32Text(raw->x), float32Text(raw->y), float32Text(raw->z),
                         raw->yaw ? float32Text(raw->yaw) + QStringLiteral("°") : missing);
        if (raw->outsideField()) text += QStringLiteral(" · 超出场地");
    }
    switch (reading.rejection) {
    case Reason::None: break;
    case Reason::MissingOwner: text += QStringLiteral(" · 已忽略缺少归属的位置"); break;
    case Reason::UnknownOwner: text += QStringLiteral(" · 已忽略未知编号 %1").arg(number(reading.rejectedOwner)); break;
    case Reason::OtherRobot: text += QStringLiteral(" · 已忽略其他机器人 %1").arg(number(reading.rejectedOwner)); break;
    case Reason::NonFinite: text += QStringLiteral(" · 已忽略非有限坐标或朝向"); break;
    }
    return text;
}

QString ClientViewModel::sentryPositionText() const
{
    if (!session_.receivesSentryPosition()) return {};
    const auto &state = session_.basicState();
    const auto issue = seatIdentityIssue();
    const auto title = QStringLiteral("己方哨兵 %1 · ").arg(session_.robotId() == 6 ? 7 : 107);
    if (!issue.isEmpty()) return title + issue;
    if (!state.robotStatic.value) return title + QStringLiteral("等待指挥席身份");
    return positionSummary(title, state.sentryPosition);
}

QString ClientViewModel::customByteSummary() const
{
    const auto &slot = session_.basicState().customByteBlock;
    if (!slot.value || slot.stale) return status(slot);
    const auto &data = slot.value->data;
    if (!data) return QStringLiteral("未提供数据字段");
    if (data->empty()) return QStringLiteral("0 字节（空）");
    return QStringLiteral("%1 字节").arg(data->size());
}

QString ClientViewModel::heavyPositionText() const
{
    if (!heavySeat() || !session_.receivesOwnPosition() || !session_.draftGeneration()) return {};
    return positionSummary(QStringLiteral("重装 %1 本机位置 · ").arg(session_.robotId()),
                           session_.basicState().robotPosition);
}

void ClientViewModel::refreshOverviewRows()
{
    auto modules = buildModuleRows();
    auto topics = buildTopicRows(false);
    const bool moduleChange = modules != moduleRows_;
    const bool topicChange = topics != visibleTopicRows_;
    if (moduleChange) moduleRows_ = std::move(modules);
    if (topicChange) visibleTopicRows_ = std::move(topics);
    if (moduleChange) emit moduleRowsChanged();
    if (topicChange) emit visibleTopicRowsChanged();
}

QVariantList ClientViewModel::topicStates() const
{
    // Diagnostic snapshots must still observe every sample's actual receipt time.
    return buildTopicRows(true);
}

QVariantList ClientViewModel::buildTopicRows(bool includeTiming) const
{
    const auto topicEntry = [includeTiming](const QString &topic, const auto &sample) {
        QVariantMap row{{QStringLiteral("topic"), topic}, {QStringLiteral("state"), status(sample)},
                        {QStringLiteral("received"), sample.value.has_value()},
                        {QStringLiteral("stale"), sample.stale}};
        if (includeTiming)
            row.insert(QStringLiteral("receivedAtMs"), static_cast<qlonglong>(sample.receivedAtMs));
        return row;
    };
    const auto &state = session_.basicState();
    QVariantList entries{topicEntry(QStringLiteral("GameStatus"), state.game),
            topicEntry(QStringLiteral("GlobalUnitStatus"), state.units),
            topicEntry(QStringLiteral("GlobalLogisticsStatus"), state.logistics),
            topicEntry(QStringLiteral("GlobalSpecialMechanism"), state.globalSpecialMechanism),
            topicEntry(QStringLiteral("Event"), state.event),
            topicEntry(QStringLiteral("RobotStaticStatus"), state.robotStatic),
            topicEntry(QStringLiteral("RobotDynamicStatus"), state.robotDynamic),
            topicEntry(QStringLiteral("RobotModuleStatus"), state.robotModule),
            topicEntry(QStringLiteral("RobotInjuryStat"), state.robotInjury),
            topicEntry(QStringLiteral("RobotRespawnStatus"), state.robotRespawn)};
    if (session_.receivesRuneStatus())
        entries.append(topicEntry(QStringLiteral("RuneStatusSync"), state.rune));
    if (session_.receivesPerformanceSelection())
        entries.append(topicEntry(QStringLiteral("RobotPerformanceSelectionSync"), state.performanceSelection));
    if (domain::isHeavySeat(session_.seat(), session_.robotId()))
        entries.append(topicEntry(QStringLiteral("Buff"), state.lastBuff));
    if (session_.receivesTechCoreMotionState())
        entries.append(topicEntry(QStringLiteral("TechCoreMotionStateSync"), state.techCoreMotionState));
    if (domain::isOperatorSeat(session_.seat(), session_.robotId())) {
        entries.append(topicEntry(QStringLiteral("PenaltyInfo"), state.penaltyInfo));
        entries.append(topicEntry(QStringLiteral("CustomByteBlock"), state.customByteBlock));
    }
    if (session_.receivesOwnPosition())
        entries.append(topicEntry(QStringLiteral("RobotPosition"), state.robotPosition.sample));
    if (session_.receivesSentryPosition())
        entries.append(topicEntry(QStringLiteral("RobotPosition"), state.sentryPosition.sample));
    if (session_.receivesSentryStatus())
        entries.append(topicEntry(QStringLiteral("SentryStatusSync"), state.sentryStatus));
    if (session_.receivesSentryCtrlResult())
        entries.append(topicEntry(QStringLiteral("SentryCtrlResult"), state.sentryResults.latest));
    if (session_.receivesDartStatus())
        entries.append(topicEntry(QStringLiteral("DartSelectTargetStatusSync"), state.dartStatus));
    return entries;
}

QVariantMap ClientViewModel::basicEvidence() const
{
    return {{QStringLiteral("mode"), modeText()}, {QStringLiteral("source"), sourceText()},
            {QStringLiteral("connection"), connectionText()}, {QStringLiteral("active"), active()},
            {QStringLiteral("health"), healthText()}, {QStringLiteral("dynamic"), dynamicSummary()},
            {QStringLiteral("identity"), robotIdentityText()}, {QStringLiteral("static"), staticSummary()},
            {QStringLiteral("game"), gameText()}, {QStringLiteral("gameSummary"), gameSummary()},
            {QStringLiteral("economy"), economyText()}, {QStringLiteral("logistics"), logisticsSummary()},
            {QStringLiteral("units"), unitsSummary()}, {QStringLiteral("topics"), topicStates()},
            {QStringLiteral("mechanismStatus"), mechanismStatusText()}, {QStringLiteral("mechanismSummary"), mechanismSummary()},
            {QStringLiteral("eliminationEventStatus"), eliminationEventStatus()},
            {QStringLiteral("eliminationEventSummary"), eliminationEventSummary()},
            {QStringLiteral("assemblyResultEventStatus"), assemblyResultEventStatus()},
            {QStringLiteral("assemblyResultEventSummary"), assemblyResultEventSummary()},
            {QStringLiteral("heavyBufferEventStatus"), heavyBufferEventStatus()},
            {QStringLiteral("heavyBufferEventSummary"), heavyBufferEventSummary()},
            {QStringLiteral("moduleInstalledEventStatus"), moduleInstalledEventStatus()},
            {QStringLiteral("moduleInstalledEventSummary"), moduleInstalledEventSummary()},
            {QStringLiteral("destroyedOutpostEventStatus"), destroyedOutpostEventStatus()},
            {QStringLiteral("destroyedOutpostEventSummary"), destroyedOutpostEventSummary()},
            {QStringLiteral("stoppedOutpostEventStatus"), stoppedOutpostEventStatus()},
            {QStringLiteral("stoppedOutpostEventSummary"), stoppedOutpostEventSummary()},
            {QStringLiteral("baseArmorEventStatus"), baseArmorEventStatus()},
            {QStringLiteral("baseArmorEventSummary"), baseArmorEventSummary()},
            {QStringLiteral("eventHistorySummary"), eventHistorySummary()},
            {QStringLiteral("outpostEventStatus"), outpostEventStatus()}, {QStringLiteral("outpostEventSummary"), outpostEventSummary()},
            {QStringLiteral("baseEventStatus"), baseEventStatus()}, {QStringLiteral("baseEventSummary"), baseEventSummary()},
            {QStringLiteral("runeEventStatus"), runeEventStatus()}, {QStringLiteral("runeEventSummary"), runeEventSummary()},
            {QStringLiteral("runeResultEventStatus"), runeResultEventStatus()}, {QStringLiteral("runeResultEventSummary"), runeResultEventSummary()},
            {QStringLiteral("diagnostic"), diagnosticText()},
            {QStringLiteral("injuryStatus"), injuryStatusText()}, {QStringLiteral("injurySummary"), injurySummary()},
            {QStringLiteral("respawnStatus"), respawnStatusText()}, {QStringLiteral("respawnSummary"), respawnSummary()},
            {QStringLiteral("respawnLife"), respawnLife()},
            {QStringLiteral("moduleStatus"), moduleStatusText()},
            {QStringLiteral("modulesSummary"), moduleSummary()}, {QStringLiteral("moduleRows"), moduleRows()},
            {QStringLiteral("selfCheck"), selfCheckRows()}, {QStringLiteral("selfCheckSummary"), selfCheckSummary()}};
}

} // namespace rm27::presentation
