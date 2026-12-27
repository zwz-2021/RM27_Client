#pragma once

#include "HeavyControlInput.h"
#include "IDataSource.h"
#include "domain/AssemblyPrerequisite.h"
#include "domain/DartConditions.h"
#include "domain/HeavyResources.h"
#include "domain/ShotHeat.h"
#include "domain/BaseLogistics.h"
#include "domain/SentryIntervention.h"
#include "domain/MapClickCmd.h"
#include "domain/MatchClock.h"
#include <variant>
#include <vector>
#include "domain/PositionAccess.h"
#include <QElapsedTimer>
#include <QTimer>

namespace rm27::application {

// Match-phase prerequisites only. No state grants permission to transmit.
enum class HeavyControlState {
    SeatDenied, Stopped, WaitingForConnection,
    MissingIdentity, ExpiredIdentity, MissingGame, ExpiredGame,
    MissingStage, UnknownStage, BeforeMatch, Preparation, SelfCheck, Countdown, Settlement,
    MissingRound, MissingPause, Paused, MatchInProgress
};

// 统一保存会话状态；不创建网络连接，也不暴露 QML 属性。
// 数据源由应用组合根持有，生命周期必须长于 ClientSession。
class ClientSession : public QObject {
    Q_OBJECT

public:
    explicit ClientSession(IDataSource &source, QObject *parent = nullptr);
    ~ClientSession() override;

    domain::ConnectionState connectionState() const { return connectionState_; }
    const QString &connectionDetail() const { return connectionDetail_; }
    const domain::ClientSnapshot &snapshot() const { return snapshot_; }
    bool hasSnapshot() const { return hasSnapshot_; }
    bool active() const { return active_; }
    const domain::BasicState &basicState() const { return basicState_; }
    bool identityRejected() const { return identityRejected_; }
    std::optional<std::uint32_t> rejectedRobotId() const { return rejectedRobotId_; }
    int robotId() const { return robotId_; }
    domain::OperatorSeat seat() const { return seat_; }
    bool receivesTechCoreMotionState() const { return domain::receivesTechCoreMotionState(seat_, robotId_); }
    bool receivesPerformanceSelection() const { return domain::receivesPerformanceSelection(seat_, robotId_); }
    bool receivesOwnPosition() const { return domain::receivesOwnPosition(seat_, robotId_); }
    bool receivesSentryPosition() const { return domain::receivesSentryPosition(seat_, robotId_); }
    bool receivesSentryStatus() const { return domain::receivesSentryStatus(seat_, robotId_); }
    bool receivesSentryCtrlResult() const { return domain::receivesSentryCtrlResult(seat_, robotId_); }
    bool receivesDartStatus() const { return domain::receivesDartStatus(seat_, robotId_); }
    // Rules table 5-11 only. Never use this limit to authorize an assembly.
    std::optional<unsigned> assemblyDifficultyTimeLimit() const;
    // A live heavy identity can have unknown success data. No other seat gets a reading.
    using AssemblyProgress = domain::AssemblyProgress;
    using AssemblyPrerequisites = AssemblyProgress::Prerequisites;
    std::optional<AssemblyProgress> assemblyProgress() const;
    std::optional<domain::HeavyResources> heavyResources() const;
    // 会话线程返回热量和上限的副本。缺少任一新鲜值、身份无效或跨存活期返回空。
    std::optional<domain::ShotHeat> groundHeat() const;
    std::optional<domain::BaseLogistics> baseLogistics() const;
    std::optional<AssemblyPrerequisites> assemblyPrerequisites() const;
    std::optional<domain::AssemblyPrerequisite> assemblyPrerequisite(std::uint32_t targetDifficulty) const;
    domain::SentrySelectionWindow sentrySelectionWindow() const;
    std::optional<domain::SentryIntervention> sentryIntervention() const;
    std::optional<unsigned> dartOpportunitiesGenerated() const;
    domain::DartTargetChange dartTargetChange(std::uint32_t target) const;
    domain::DartLimits dartLimits() const;
    bool receivesRuneStatus() const { return domain::receivesRuneStatus(seat_, robotId_); }
    const QString &actionFeedback() const { return actionFeedback_; }
    QString diagnostic() const { return diagnostic_; }
    QString sourceDescription() const { return sourceDescription_; }
    // Only the composition root configures identity, while the session is stopped.
    void configureIdentity(int robotId, const QString &sourceDescription,
                           domain::OperatorSeat seat = domain::OperatorSeat::Unspecified);

    void start();
    void stop();
    HeavyControlState heavyControlState() const;
    HeavyControlInput &heavyControlInput() { return heavyControlInput_; }
    bool requestBusinessAction();
    // Local drafts expire on focus loss as well as a seat or round change.
    // Their generation is never an MQTT request or permission to send.
    quint64 draftGeneration() const;
    void discardOperatorDrafts();
    using MapDraft = std::variant<domain::MapClickCmd, QString>;
    MapDraft checkMapDraft(quint64 generation, domain::MapClickCmd draft,
                           const std::vector<std::uint32_t> &recipients) const;

signals:
    void stateChanged();
    void snapshotChanged();
    void basicStateChanged();
    void operatorDraftsDiscarded();
    void diagnosticChanged();
    void identityChanged();
    void actionFeedbackChanged();

private:
    bool hasCurrentLifeDynamic() const;
    quint64 clearSessionData();
    void acceptEvent(const domain::EventData &event, qint64 receivedAtMs);
    void clearEventDiagnostic();
    void acceptBasicMessage(const domain::BasicMessage &message, qint64 ageMs);
    const domain::GameData *freshGameForIdentity() const;
    void refreshFreshness();
    void setDiagnostic(const QString &detail);
    // Empty only means the common prerequisites hold. Each operation still needs permission.
    QString businessActionPrerequisiteError() const;
    void setActionFeedback(const QString &detail);

    IDataSource &source_;
    HeavyControlInput heavyControlInput_{*this};
    domain::ConnectionState connectionState_ = domain::ConnectionState::Disconnected;
    QString connectionDetail_ = QStringLiteral("数据源尚未启动。");
    domain::ClientSnapshot snapshot_;
    bool hasSnapshot_ = false;
    bool active_ = false;
    quint64 dataGeneration_ = 0;
    quint64 draftGeneration_ = 0;
    // Losing window focus must not reset received heat or remote supply status.
    quint64 lifeGeneration_ = 0;
    quint64 dynamicLifeGeneration_ = 0;
    domain::BasicState basicState_;
    std::optional<std::uint32_t> lastKnownRound_;
    bool inControlCountdown_ = false;
    bool staticFromCurrentRound_ = false;
    bool observedDead_ = false;
    bool identityRejected_ = false;
    std::optional<std::uint32_t> rejectedRobotId_;
    int robotId_ = 1;
    domain::OperatorSeat seat_ = domain::OperatorSeat::Unspecified;
    QString actionFeedback_;
    QString sourceDescription_;
    QString diagnostic_;
    QElapsedTimer receiveClock_;
    QTimer freshnessTimer_;
};

} // namespace rm27::application
