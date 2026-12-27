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
