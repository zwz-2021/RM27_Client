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

QStringList ClientViewModel::dartTargets() const
{
    return dartTargetLabels().mid(1);
}

QString ClientViewModel::dartNotices() const
{
    if (!commanderSeat() || !session_.receivesDartStatus() || !session_.draftGeneration()) return {};
    const auto receiver = domain::identifyRobot(static_cast<std::uint32_t>(session_.robotId()));
    if (!receiver) return {};
    const auto &state = session_.basicState();
    QStringList lines;
    if (const auto &hit = state.lastDartHit) {
        const bool own = hit->team == receiver->team;
        const auto team = hit->team == domain::Team::Red ? QStringLiteral("红方") : QStringLiteral("蓝方");
        lines.append(QStringLiteral("最近命中 · %1（%2）命中%3")
            .arg(own ? QStringLiteral("己方") : QStringLiteral("对方"), team,
                 dartTargetLabels().value(static_cast<int>(hit->target))));
        // A hit has no opening ID. Never turn it into a target change permission.
        if (own && hit->target == domain::DartHitTarget::Outpost)
            lines.last() += QStringLiteral(" · 无法关联本次开闸，改选资格未知");
    }
    if (state.receivedOpponentDartGateOpened) {
        const auto other = receiver->team == domain::Team::Red ? QStringLiteral("蓝方") : QStringLiteral("红方");
        lines.append(QStringLiteral("曾收到对方（%1）开闸通知，当前门态以各自同步为准").arg(other));
    }
    return lines.join(QLatin1Char('\n'));
}

QString ClientViewModel::checkDartTarget(int target) const
{
    using Change = domain::DartTargetChange;
    switch (session_.dartTargetChange(target)) {
    case Change::Unchanged: return QStringLiteral("与当前目标相同，无需改选。");
    case Change::BeforeOpening: return QStringLiteral("闸门关闭。规则允许在开闸前选定目标，剩余机会未知。");
    case Change::Opening: return QStringLiteral("闸门开启中，开闸前的选择时段已过。");
    case Change::OutpostHitRequired:
        return QStringLiteral("本次开闸须已命中前哨站且尚未改选，限改一次。当前资格未知。");
    case Change::Locked: return QStringLiteral("闸门已开启且当前为基地目标，本次不能改选。");
    case Change::Unknown: break;
    }
    return QStringLiteral("缺少有效的目标或闸门状态，改选条件未知。");
}

static QString describeDartWindow(domain::DartLimits limits)
{
    using Phase = domain::DartLimits::Phase;
    using Gate = domain::DartLimits::Gate;
    QString phase;
    switch (limits.phase) {
    case Phase::Unknown: phase = QStringLiteral("比赛条件未知。"); break;
    case Phase::OutsideMatch: phase = QStringLiteral("非比赛阶段，不能开闸或发射。"); break;
    case Phase::Paused: phase = QStringLiteral("比赛暂停，暂停操作。"); break;
    case Phase::BeforeFirstGrant: phase = QStringLiteral("尚未产生首次开闸机会。"); break;
    case Phase::GrantReached: break;
    }
    switch (limits.gate) {
    case Gate::Closed:
        if (limits.phase == Phase::GrantReached)
            phase += QStringLiteral("实际可用次数未知，首次关闸后冷却 %1 秒，剩余未知。")
                         .arg(limits.firstCloseCooldown);
        return phase + QStringLiteral("闸门关闭，不能发射。");
    case Gate::Opening: return phase + QStringLiteral("闸门开启中，不能重复开闸，禁止发射。");
    case Gate::Open:
        return phase + QStringLiteral("已开闸，不能重复开闸。完全开启后发射窗 %1 秒、检测窗 %2 秒，剩余时间未知。")
                           .arg(limits.launchWindow).arg(limits.detectionWindow);
    case Gate::Unknown: return phase + QStringLiteral("闸门状态未知，无法确认开闸和发射条件。");
    }
    return phase;
}

static QString describeDartLimits(domain::DartLimits limits)
{
    using Movement = domain::DartLimits::Movement;
    const auto window = describeDartWindow(limits);
    switch (limits.movement) {
    case Movement::MustStop:
        return window + QStringLiteral("命中须等检测模块完成移动并静止。完成状态未知，请看裁判系统选手端。");
    case Movement::NotRequired:
        return window + QStringLiteral("当前目标无移动完成要求。");
    case Movement::UnknownTarget:
        return window + QStringLiteral("目标待确认，移动条件未知。");
    }
    return window;
}

void ClientViewModel::refreshDartReading()
{
    const auto limits = commanderSeat() ? describeDartLimits(session_.dartLimits()) : QString{};
    if (limits != dartLimitsText_) {
        dartLimitsText_ = limits;
        emit dartLimitsChanged();
    }
    QVariantMap next;
    if (commanderSeat() && session_.receivesDartStatus()) {
        const auto &targets = dartTargetLabels();
        static const QStringList gates{QStringLiteral("关闭"), QStringLiteral("开启中"), QStringLiteral("已开启")};
        const auto &sample = session_.basicState().dartStatus;
        const auto generated = session_.dartOpportunitiesGenerated();
        const auto issue = seatIdentityIssue();
        const auto *raw = issue.isEmpty() ? fresh(sample) : nullptr;
        next = {{QStringLiteral("freshness"), issue.isEmpty() ? status(sample) : issue},
                {QStringLiteral("attention"), !issue.isEmpty() || sample.stale},
                {QStringLiteral("target"), raw ? reportedName(raw->target_id, targets) : missing},
                {QStringLiteral("gate"), raw ? reportedName(raw->open, gates) : missing},
                {QStringLiteral("generated"), generated ? QStringLiteral("累计产生 %1 次").arg(*generated)
                                                       : QStringLiteral("累计产生未知")}};
    }
    if (next == dartReading_) return;
    dartReading_ = std::move(next);
    emit dartReadingChanged();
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
