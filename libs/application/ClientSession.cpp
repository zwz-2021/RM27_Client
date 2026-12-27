#include "ClientSession.h"

#include "SampleFreshness.h"

namespace rm27::application {

ClientSession::ClientSession(IDataSource &source, QObject *parent)
    : QObject(parent), source_(source)
{
    qRegisterMetaType<domain::ClientSnapshot>();
    qRegisterMetaType<domain::ConnectionState>();
    qRegisterMetaType<domain::BasicMessage>();
    constexpr int freshnessPollMs = 250;
    freshnessTimer_.setInterval(freshnessPollMs);
    connect(&freshnessTimer_, &QTimer::timeout, this, &ClientSession::refreshFreshness);
    connect(&source_, &IDataSource::connectionChanged, this, &ClientSession::acceptConnectionState);
    connect(&source_, &IDataSource::basicMessageReceived, this, &ClientSession::acceptBasicMessage);
    connect(&source_, &IDataSource::snapshotReceived, this, &ClientSession::acceptSnapshot);
    connect(&source_, &IDataSource::diagnosticReceived, this, [this](const QString &detail) {
        if (active_) {
            setDiagnostic(detail);
        }
    });
}

void ClientSession::acceptConnectionState(domain::ConnectionState state, const QString &detail)
{
    if (!active_) {
        return;
    }
    connectionState_ = state;
    connectionDetail_ = detail;
    using State = domain::ConnectionState;
    switch (state) {
    case State::RetryWaiting:
        // 仍在同一次启动中，但下一条连接必须重新取得身份、报文和操作条件。
        clearSessionData();
        break;
    case State::Unavailable:
    case State::Disconnected:
        active_ = false;
        freshnessTimer_.stop();
        clearSessionData();
        break;
    case State::Connecting:
        heavyControlInput_.clear();
        setActionFeedback({});
        break;
    case State::Subscribing:
        heavyControlInput_.clear();
        break;
    case State::Connected:
        break;
    }
    emit stateChanged();
}

void ClientSession::acceptSnapshot(const domain::ClientSnapshot &snapshot)
{
    if (!active_ || connectionState_ != domain::ConnectionState::Connected) {
        return;
    }
    snapshot_ = snapshot;
    hasSnapshot_ = true;
    emit snapshotChanged();
}

ClientSession::~ClientSession()
{
    stop();
}

void ClientSession::start()
{
    if (active_) {
        return;
    }
    receiveClock_.start();
    freshnessTimer_.start();
    active_ = true;
    connectionState_ = domain::ConnectionState::Connecting;
    connectionDetail_ = QStringLiteral("正在启动数据源……");
    const auto generation = clearSessionData();
    emit stateChanged();
    // 同步槽可能已停止或重启会话，旧的启动请求不能再调用数据源。
    if (active_ && generation == dataGeneration_) {
        source_.start();
    }
}

void ClientSession::stop()
{
    if (!active_ && connectionState_ == domain::ConnectionState::Disconnected
        && !hasSnapshot_) {
        setActionFeedback({});
        return;
    }

    // 先关闭接收入口，避免 stop() 期间的数据回写。
    active_ = false;
    freshnessTimer_.stop();
    connectionState_ = domain::ConnectionState::Disconnected;
    connectionDetail_ = QStringLiteral("数据源已停止。");
    heavyControlInput_.clear();
    source_.stop();
    clearSessionData();
    emit stateChanged();
}

quint64 ClientSession::clearSessionData()
{
    const auto generation = ++dataGeneration_;
    heavyControlInput_.clear();
    // 先清完所有状态，再通知同步槽，避免观察到新连接与旧读数混在一起。
    const bool notifySnapshot = hasSnapshot_;
    const bool notifyDiagnostic = !diagnostic_.isEmpty();
    const bool notifyAction = !actionFeedback_.isEmpty();
    hasSnapshot_ = false;
    snapshot_ = {};
    basicState_ = {};
    lastKnownRound_.reset();
    staticFromCurrentRound_ = false;
    inControlCountdown_ = false;
    observedDead_ = false;
    identityRejected_ = false;
    rejectedRobotId_.reset();
    diagnostic_.clear();
    actionFeedback_.clear();
    emit basicStateChanged();
    if (notifySnapshot) {
        emit snapshotChanged();
    }
    if (notifyDiagnostic) {
        emit diagnosticChanged();
    }
    if (notifyAction) {
        emit actionFeedbackChanged();
    }
    return generation;
}

void ClientSession::configureIdentity(int robotId, const QString &description, domain::OperatorSeat seat)
{
    if (active_) {
        return;
    }
    if (robotId_ == robotId && sourceDescription_ == description && seat_ == seat) {
        return;
    }
    heavyControlInput_.clear();
    robotId_ = robotId;
    sourceDescription_ = description;
    seat_ = seat;
    setActionFeedback({});
    emit identityChanged();
}

const domain::GameData *ClientSession::freshGameForIdentity() const
{
    if (!active_ || connectionState_ != domain::ConnectionState::Connected) return nullptr;

    // Recheck both timestamps when read, even between freshness timer ticks.
    const auto now = receiveClock_.elapsed();
    if (!freshIdentity(basicState_.robotStatic, robotId_, now)) return nullptr;
    return freshGame(basicState_, now);
}

std::optional<unsigned> ClientSession::assemblyDifficultyTimeLimit() const
{
    if (!domain::isHeavySeat(seat_, robotId_)) return std::nullopt;
    return domain::assemblyDifficultyTimeLimit(freshGameForIdentity());
}

std::optional<domain::BaseLogistics> ClientSession::baseLogistics() const
{
    if (!active_ || connectionState_ != domain::ConnectionState::Connected) return std::nullopt;
    const auto now = receiveClock_.elapsed();
    if (!freshIdentity(basicState_.robotStatic, robotId_, now)) return std::nullopt;
    const auto *units = freshSample(basicState_.units, now, slowSampleMs);
    return units ? domain::BaseLogistics::fromHealth(units->base_health) : std::nullopt;
}

bool ClientSession::hasCurrentLifeDynamic() const
{
    return dynamicLifeGeneration_ != 0 && dynamicLifeGeneration_ == lifeGeneration_;
}

std::optional<domain::ShotHeat> ClientSession::groundHeat() const
{
    const bool groundSeat = domain::isInfantryFieldSeat(seat_, robotId_) || domain::isHeavySeat(seat_, robotId_);
    if (!active_ || connectionState_ != domain::ConnectionState::Connected || !groundSeat || !hasCurrentLifeDynamic()) {
        return std::nullopt;
    }

    // 静态 1 Hz、动态 10 Hz。以同一个时刻分别检查时效，不能用旧存活期的当前热量。
    const auto nowMs = receiveClock_.elapsed();
    if (!freshIdentity(basicState_.robotStatic, robotId_, nowMs)) {
        return std::nullopt;
    }
    const auto &limit = basicState_.robotStatic.value->max_heat;
    const auto *dynamic = freshSample(basicState_.robotDynamic, nowMs, fastSampleMs);
    if (!limit || !dynamic || !dynamic->current_heat) {
        return std::nullopt;
    }
    return domain::ShotHeat{*dynamic->current_heat, *limit};
}

std::optional<domain::HeavyResources> ClientSession::heavyResources() const
{
    if (!active_ || connectionState_ != domain::ConnectionState::Connected
        || !domain::isHeavySeat(seat_, robotId_)) return std::nullopt;
    const auto now = receiveClock_.elapsed();
    if (!freshIdentity(basicState_.robotStatic, robotId_, now)) return std::nullopt;

    domain::HeavyResources resources;
    const auto &robot = *basicState_.robotStatic.value;
    const auto *game = freshGame(basicState_, now);
    resources.common = domain::resourceBlock(game, robot);
    if (staticFromCurrentRound_)
        resources.expectedRespawnPrice = domain::heavyRespawnPrice(game, robot.level);
    if (game && game->current_stage == 4) resources.heal.remainingSeconds = game->stage_countdown_sec;
    if (const auto *units = freshSample(basicState_.units, now, slowSampleMs)) {
        resources.heal.baseHealth = units->base_health;
        if (const auto base = domain::BaseLogistics::fromHealth(units->base_health))
            resources.baseRespawnBoost = base->acceleratesRespawn();
    }
    resources.life = robot.alive_state;
    resources.maxHealth = robot.max_health;
    if (hasCurrentLifeDynamic()) {
        if (const auto *dynamic = freshSample(basicState_.robotDynamic, now, fastSampleMs))
            resources.dynamic = *dynamic;
        else
            resources.staleDynamic = basicState_.robotDynamic.value.has_value();
    }
    if (const auto *respawn = freshSample(basicState_.robotRespawn, now, slowSampleMs))
        resources.respawn = *respawn;
    else
        resources.staleRespawn = basicState_.robotRespawn.value.has_value();
    if (const auto *logistics = freshSample(basicState_.logistics, now, slowSampleMs))
        resources.balance = logistics->remaining_economy;
    return resources;
}

std::optional<ClientSession::AssemblyProgress> ClientSession::assemblyProgress() const
{
    if (!active_ || connectionState_ != domain::ConnectionState::Connected
        || !domain::isHeavySeat(seat_, robotId_)) {
        return std::nullopt;
    }

    // 只采一次时钟。即使定时器暂未触发，各项也按此时刻核对身份和时效。
    const auto nowMs = receiveClock_.elapsed();
    if (!freshIdentity(basicState_.robotStatic, robotId_, nowMs)) {
        return std::nullopt;
    }
    domain::AssemblyInputs inputs;
    inputs.game = freshGame(basicState_, nowMs);
    inputs.logistics = freshSample(basicState_.logistics, nowMs, slowSampleMs);
    inputs.core = freshSample(basicState_.techCoreMotionState, nowMs, slowSampleMs);
    inputs.modules = freshSample(basicState_.robotModule, nowMs, slowSampleMs);
    inputs.moduleStale = basicState_.robotModule.value && !inputs.modules;
    inputs.installationNotice = basicState_.receivedModularLauncherInstalled;
    if (staticFromCurrentRound_) {
        inputs.reportedLevel = basicState_.robotStatic.value->level;
    }
    return domain::readAssemblyProgress(inputs);
}

std::optional<ClientSession::AssemblyPrerequisites> ClientSession::assemblyPrerequisites() const
{
    const auto progress = assemblyProgress();
    if (!progress) {
        return std::nullopt;
    }
    return progress->prerequisites;
}

std::optional<domain::AssemblyPrerequisite> ClientSession::assemblyPrerequisite(std::uint32_t targetDifficulty) const
{
    const auto levels = assemblyPrerequisites();
    if (!levels) {
        return std::nullopt;
    }
    if (!domain::validAssemblyDifficulty(targetDifficulty)) {
        return domain::AssemblyPrerequisite::Unknown;
    }
    return (*levels)[targetDifficulty - 1];
}

std::optional<domain::SentryIntervention> ClientSession::sentryIntervention() const
{
    if (!active_ || connectionState_ != domain::ConnectionState::Connected
        || !domain::isCommanderSeat(seat_, robotId_)) return std::nullopt;
    const auto now = receiveClock_.elapsed();
    if (!freshIdentity(basicState_.robotStatic, robotId_, now)) return std::nullopt;
    domain::SentryIntervention intervention;
    if (const auto *posture = freshSample(basicState_.sentryStatus, now, slowSampleMs))
        intervention.postureReport = *posture;
    const auto &units = basicState_.units;
    if (const auto *report = freshSample(units, now, slowSampleMs))
        intervention.stock = domain::SentryIntervention::Stock::fromReport(*report);
    else
        intervention.stockStale = units.value.has_value();
    const auto *game = freshGame(basicState_, now);
    intervention.supplyIfUnclaimed = domain::sentrySupplyIfUnclaimed(game);
    if (game && game->current_stage == 4)
        intervention.heal.remainingSeconds = game->stage_countdown_sec;
    if (const auto *logistics = freshSample(basicState_.logistics, now, slowSampleMs))
        intervention.balance = logistics->remaining_economy;
    return intervention;
}

domain::SentrySelectionWindow ClientSession::sentrySelectionWindow() const
{
    if (!domain::isCommanderSeat(seat_, robotId_)) return domain::SentrySelectionWindow::Unknown;
    return domain::sentrySelectionWindow(freshGameForIdentity());
}

domain::DartLimits ClientSession::dartLimits() const
{
    const auto now = receiveClock_.elapsed();
    if (!active_ || connectionState_ != domain::ConnectionState::Connected || !receivesDartStatus()
        || !freshIdentity(basicState_.robotStatic, robotId_, now)) return {};
    return domain::dartLimits(freshGame(basicState_, now), freshSample(basicState_.dartStatus, now, slowSampleMs));
}

domain::DartTargetChange ClientSession::dartTargetChange(std::uint32_t target) const
{
    const auto now = receiveClock_.elapsed();
    if (!active_ || connectionState_ != domain::ConnectionState::Connected || !receivesDartStatus()
        || !freshIdentity(basicState_.robotStatic, robotId_, now)) return domain::DartTargetChange::Unknown;
    return domain::dartTargetChange(freshSample(basicState_.dartStatus, now, slowSampleMs), target);
}

std::optional<unsigned> ClientSession::dartOpportunitiesGenerated() const
{
    if (!receivesDartStatus()) return std::nullopt;
    return domain::dartOpportunitiesGenerated(freshGameForIdentity());
}

HeavyControlState ClientSession::heavyControlState() const
{
    using State = HeavyControlState;
    if (!domain::isHeavySeat(seat_, robotId_)) {
        return State::SeatDenied;
    }
    if (!active_) {
        return State::Stopped;
    }
    if (connectionState_ != domain::ConnectionState::Connected) {
        return State::WaitingForConnection;
    }

    // 规则 §6.5 五秒倒计时全场禁控，刚连接尚无身份时也要优先提示。不能等下次过期定时器。
    const auto nowMs = receiveClock_.elapsed();
    const auto *game = freshGame(basicState_, nowMs);
    if (game && game->current_stage == domain::countdownStage) {
        return State::Countdown;
    }
    if (!freshIdentity(basicState_.robotStatic, robotId_, nowMs)) {
        const auto &identity = basicState_.robotStatic.value;
        const bool matches = identity && identity->robot_id == static_cast<std::uint32_t>(robotId_);
        return matches ? State::ExpiredIdentity : State::MissingIdentity;
    }
    if (!game) {
        return basicState_.game.value ? State::ExpiredGame : State::MissingGame;
    }
    if (!game->current_stage) {
        return State::MissingStage;
    }
    switch (*game->current_stage) {
    case 0: return State::BeforeMatch;
    case 1: return State::Preparation;
    case 2: return State::SelfCheck;
    case domain::competitionStage: break;
    case domain::finalStage: return State::Settlement;
    default: return State::UnknownStage;
    }

    // 正局号和明确未暂停必须来自这一包，缺失时不能沿用上一包。
    if (!game->current_round.value_or(0)) {
        return State::MissingRound;
    }
    if (!game->is_paused) {
        return State::MissingPause;
    }
    return *game->is_paused ? State::Paused : State::MatchInProgress;
}

QString ClientSession::businessActionPrerequisiteError() const
{
    using domain::OperatorSeat;
    if (seat_ == OperatorSeat::Infantry)
        return QStringLiteral("步兵席只读，请在官方操作端执行赛事操作。");
    if (seat_ != OperatorSeat::Heavy && seat_ != OperatorSeat::Commander)
        return QStringLiteral("尚未指定操作席位，当前只允许接收数据。");

    const auto seat = seat_ == OperatorSeat::Heavy ? QStringLiteral("重装席") : QStringLiteral("指挥席");
    if (!domain::isHeavySeat(seat_, robotId_) && !domain::isCommanderSeat(seat_, robotId_))
        return seat + QStringLiteral("与配置的机器人编号不符，无法操作。");
    if (active_ && connectionState_ == domain::ConnectionState::Subscribing)
        return seat + QStringLiteral("正在订阅，请等订阅就绪后再操作。");
    if (!active_ || connectionState_ != domain::ConnectionState::Connected)
        return seat + QStringLiteral("未连接，无法操作。请先连接数据源。");

    // Mismatched packets clear the accepted identity. A missing ID is not a mismatch.
    if (rejectedRobotId_)
        return seat + QStringLiteral("收到的身份与本席不符，无法操作。");
    if (!basicState_.robotStatic.value)
        return seat + QStringLiteral("尚未收到完整的机器人身份，无法操作。");
    if (!freshIdentity(basicState_.robotStatic, robotId_, receiveClock_.elapsed()))
        return seat + QStringLiteral("机器人身份已过期，请等待新的身份数据。");
    return {};
}

void ClientSession::discardOperatorDrafts()
{
    if (!domain::isCommanderSeat(seat_, robotId_) && !domain::isHeavySeat(seat_, robotId_)) return;
    ++draftGeneration_;
    emit operatorDraftsDiscarded();
}

quint64 ClientSession::draftGeneration() const
{
    if (!active_ || connectionState_ != domain::ConnectionState::Connected
        || (!domain::isCommanderSeat(seat_, robotId_) && !domain::isHeavySeat(seat_, robotId_))
        || !freshIdentity(basicState_.robotStatic, robotId_, receiveClock_.elapsed())) return 0;
    return draftGeneration_;
}

bool ClientSession::requestBusinessAction()
{
    auto reason = businessActionPrerequisiteError();
    if (reason.isEmpty()) {
        reason = seat_ == domain::OperatorSeat::Heavy
            ? QStringLiteral("重装席暂只接收数据，控制器和赛事操作尚未开放。")
            : QStringLiteral("指挥席暂只接收数据，地图标记和赛事操作尚未开放。");
    }
    setActionFeedback(reason);
    return false;
}

void ClientSession::setActionFeedback(const QString &detail)
{
    if (actionFeedback_ == detail) return;
    actionFeedback_ = detail;
    emit actionFeedbackChanged();
}

void ClientSession::setDiagnostic(const QString &detail)
{
    if (diagnostic_ == detail) return;
    diagnostic_ = detail;
    emit diagnosticChanged();
}

} // namespace rm27::application
