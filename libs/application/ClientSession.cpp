#include "ClientSession.h"
#include "domain/MapClickContent.h"
#include "domain/MapClickRecipients.h"
#include <algorithm>
#include <cmath>
#include <type_traits>

namespace rm27::application {

namespace {
// Local freshness windows, independent of the protocol's publication rates.
constexpr qint64 fastSampleMs = 1000;
constexpr qint64 slowSampleMs = 3000;

template<class T>
bool refreshAge(domain::BasicSample<T> &sample, qint64 now, qint64 timeout)
{
    const bool stale = sample.value && sample.receivedAtMs <= now - timeout;
    if (stale == sample.stale) return false;
    sample.stale = stale;
    return true;
}

template<class T>
const T *freshSample(const domain::BasicSample<T> &sample, qint64 elapsed, qint64 timeout)
{
    return sample.value && !sample.stale && sample.receivedAtMs > elapsed - timeout
        ? &*sample.value : nullptr;
}

bool freshIdentity(const domain::BasicSample<domain::RobotStaticData> &identity, int robotId, qint64 elapsed)
{
    const auto *robot = freshSample(identity, elapsed, slowSampleMs);
    return robot && robot->robot_id == static_cast<std::uint32_t>(robotId);
}

const domain::GameData *freshGame(const domain::BasicState &state, qint64 elapsed)
{
    return freshSample(state.game, elapsed, fastSampleMs);
}

// Check the old clock before replacing it. The event loop can be busy long
// enough for the clock or the previous rune sample to expire between ticks.
bool refreshRune(domain::BasicState &state, qint64 elapsed)
{
    auto &sample = state.rune;
    if (!sample.value) return false;
    const auto phase = sample.value->phase();
    const bool expired = sample.receivedAtMs <= elapsed - slowSampleMs;
    const bool changed = expired != sample.stale;
    sample.stale = expired;
    sample.value->observeGame(expired ? nullptr : freshGame(state, elapsed));
    return changed || sample.value->phase() != phase;
}

void acceptPosition(domain::PositionReading &reading, const domain::RobotPosition &report,
                    std::uint32_t owner, qint64 receivedAt, bool stale)
{
    using Reason = domain::PositionReading::Rejection;
    reading.rejectedOwner = report.robot_id;
    if (!report.hasFiniteValues()) reading.rejection = Reason::NonFinite;
    else if (!report.robot_id) reading.rejection = Reason::MissingOwner;
    else if (*report.robot_id == owner) {
        reading = {};
        reading.sample = {report, stale, receivedAt};
    } else {
        reading.rejection = domain::identifyRobot(*report.robot_id) ? Reason::OtherRobot : Reason::UnknownOwner;
    }
}

bool refreshBuff(domain::BuffReading &reading, qint64 elapsed)
{
    const bool changed = refreshAge(reading.sample, elapsed, slowSampleMs);
    std::optional<std::uint32_t> estimate;
    if (const auto &report = reading.sample.value; report && report->buff_left_time.value_or(0) > 0) {
        const auto duration = *report->buff_left_time;
        const auto seconds = (elapsed - reading.sample.receivedAtMs) / 1000;
        estimate = seconds >= duration ? 0u : duration - static_cast<std::uint32_t>(seconds);
    }
    if (estimate == reading.remainingSeconds) return changed;
    reading.remainingSeconds = estimate;
    return true;
}

bool refreshSeatReadings(domain::BasicState &state, qint64 elapsed)
{
    bool changed = refreshRune(state, elapsed);
    changed |= refreshAge(state.techCoreMotionState, elapsed, slowSampleMs);
    changed |= refreshAge(state.performanceSelection, elapsed, slowSampleMs);
    changed |= refreshAge(state.lastBuff, elapsed, slowSampleMs);
    for (auto &reading : state.buffs.byType) changed |= refreshBuff(reading, elapsed);
    changed |= refreshBuff(state.buffs.other, elapsed);
    changed |= refreshAge(state.robotPosition.sample, elapsed, slowSampleMs);
    changed |= refreshAge(state.sentryPosition.sample, elapsed, slowSampleMs);
    changed |= refreshAge(state.sentryStatus, elapsed, slowSampleMs);
    changed |= refreshAge(state.dartStatus, elapsed, slowSampleMs);
    changed |= refreshAge(state.customByteBlock, elapsed, fastSampleMs);
    return changed;
}

}

ClientSession::ClientSession(IDataSource &source, QObject *parent)
    : QObject(parent), source_(source)
{
    qRegisterMetaType<domain::ClientSnapshot>();
    qRegisterMetaType<domain::ConnectionState>();
    qRegisterMetaType<domain::BasicMessage>();
    freshnessTimer_.setInterval(250);
    connect(&freshnessTimer_, &QTimer::timeout, this, &ClientSession::refreshFreshness);
    connect(&source_, &IDataSource::basicMessageReceived,
            this, &ClientSession::acceptBasicMessage);
    connect(&source_, &IDataSource::diagnosticReceived, this, [this](const QString &detail) {
        if (active_) setDiagnostic(detail);
    });

    connect(&source_, &IDataSource::connectionChanged, this,
            [this](domain::ConnectionState state, const QString &detail) {
        if (!active_) {
            return;
        }
        connectionState_ = state;
        if (state != domain::ConnectionState::Connected) heavyControlInput_.clear();
        connectionDetail_ = detail;
        if (state == domain::ConnectionState::RetryWaiting) {
            // The operator's session stays active, but the failed connection's
            // identity, data and packet diagnostics do not cross to its successor.
            clearSessionData();
        } else if (state == domain::ConnectionState::Unavailable
            || state == domain::ConnectionState::Disconnected) {
            active_ = false;
            freshnessTimer_.stop();
            clearSessionData();
        } else if (state == domain::ConnectionState::Connecting) {
            setActionFeedback({});
        }
        emit stateChanged();
    });
    connect(&source_, &IDataSource::snapshotReceived, this,
            [this](const domain::ClientSnapshot &snapshot) {
        if (!active_ || connectionState_ != domain::ConnectionState::Connected) {
            return;
        }
        snapshot_ = snapshot;
        hasSnapshot_ = true;
        emit snapshotChanged();
    });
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
    // A direct signal handler can stop or replace this start before it returns.
    if (active_ && generation == dataGeneration_) source_.start();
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
    // Finish every state change before notifying synchronous observers.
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
    if (notifySnapshot) emit snapshotChanged();
    if (notifyDiagnostic) emit diagnosticChanged();
    if (notifyAction) emit actionFeedbackChanged();
    return generation;
}

void ClientSession::configureIdentity(int robotId, const QString &description, domain::OperatorSeat seat)
{
    if (active_) return;
    if (robotId_ == robotId && sourceDescription_ == description && seat_ == seat) return;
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

std::optional<domain::ShotHeat> ClientSession::groundHeat() const
{
    if (!active_ || connectionState_ != domain::ConnectionState::Connected
        || (!domain::isInfantryFieldSeat(seat_, robotId_) && !domain::isHeavySeat(seat_, robotId_))
        || !dynamicLifeGeneration_ || dynamicLifeGeneration_ != lifeGeneration_) return std::nullopt;
    const auto now = receiveClock_.elapsed();
    if (!freshIdentity(basicState_.robotStatic, robotId_, now)) return std::nullopt;
    const auto &limit = basicState_.robotStatic.value->max_heat;
    const auto *dynamic = freshSample(basicState_.robotDynamic, now, fastSampleMs);
    if (!limit || !dynamic || !dynamic->current_heat) return std::nullopt;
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
    if (dynamicLifeGeneration_ && dynamicLifeGeneration_ == lifeGeneration_) {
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
        || !domain::isHeavySeat(seat_, robotId_)) return std::nullopt;

    // Check identity, clock and logistics at the same instant, even between timer ticks.
    const auto now = receiveClock_.elapsed();
    if (!freshIdentity(basicState_.robotStatic, robotId_, now)) return std::nullopt;
    const auto *logistics = freshSample(basicState_.logistics, now, slowSampleMs);
    AssemblyProgress progress{};
    progress.timeLimit = domain::assemblyDifficultyTimeLimit(freshGame(basicState_, now));
    if (const auto *core = freshSample(basicState_.techCoreMotionState, now, slowSampleMs))
        progress.change = domain::assemblyChangeLimits(*core);
    for (std::uint32_t i = 0; i < progress.prerequisites.size(); ++i)
        progress.prerequisites[i] = domain::assemblyPrerequisite(i + 1, logistics);
    progress.levelFourCompletion = domain::assemblyLevelFourCompletion(logistics);
    progress.upgrade = domain::assemblyUpgrade(logistics,
        staticFromCurrentRound_ ? basicState_.robotStatic.value->level : std::nullopt);
    const auto &modules = basicState_.robotModule;
    const auto *freshModules = freshSample(modules, now, slowSampleMs);
    progress.launcher = domain::launcherCheck(logistics, freshModules, modules.value && !freshModules,
                                              basicState_.receivedModularLauncherInstalled);
    return progress;
}

std::optional<ClientSession::AssemblyPrerequisites> ClientSession::assemblyPrerequisites() const
{
    const auto progress = assemblyProgress();
    if (!progress) return std::nullopt;
    return progress->prerequisites;
}

std::optional<domain::AssemblyPrerequisite> ClientSession::assemblyPrerequisite(std::uint32_t targetDifficulty) const
{
    const auto levels = assemblyPrerequisites();
    if (!levels) return std::nullopt;
    if (targetDifficulty < 1 || targetDifficulty > levels->size()) return domain::AssemblyPrerequisite::Unknown;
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
    if (!domain::isHeavySeat(seat_, robotId_)) return State::SeatDenied;
    if (!active_) return State::Stopped;
    if (connectionState_ != domain::ConnectionState::Connected) return State::WaitingForConnection;

    // Recheck arrival times even if the Qt freshness timer hasn't run yet.
    const auto now = receiveClock_.elapsed();
    const auto *game = freshGame(basicState_, now);
    // Rule 6.5 applies to the whole field, including a newly connected seat.
    if (game && game->current_stage == 3u) return State::Countdown;
    if (!freshIdentity(basicState_.robotStatic, robotId_, now)) {
        const auto &identity = basicState_.robotStatic.value;
        return identity && identity->robot_id == static_cast<std::uint32_t>(robotId_)
            ? State::ExpiredIdentity : State::MissingIdentity;
    }
    if (!game) return basicState_.game.value ? State::ExpiredGame : State::MissingGame;
    if (!game->current_stage) return State::MissingStage;
    switch (*game->current_stage) {
    case 0: return State::BeforeMatch;
    case 1: return State::Preparation;
    case 2: return State::SelfCheck;
    case 4: break;
    case 5: return State::Settlement;
    default: return State::UnknownStage;
    }

    // Only positive round numbers and an explicit unpaused flag substantiate
    // a running match. Do not borrow fields from the previous GameStatus.
    if (!game->current_round.value_or(0)) return State::MissingRound;
    if (!game->is_paused) return State::MissingPause;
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

ClientSession::MapDraft ClientSession::checkMapDraft(
    quint64 generation, domain::MapClickCmd draft, const std::vector<std::uint32_t> &recipients) const
{
    if (!domain::isCommanderSeat(seat_, robotId_)) return QStringLiteral("仅指挥席可核对标记草稿。");
    const auto reason = businessActionPrerequisiteError();
    if (!reason.isEmpty()) return reason;
    if (!generation || generation != draftGeneration_) return QStringLiteral("原输入已失效，请重新填写。");
    const auto team = domain::identifyRobot(robotId_)->team;

    // The editor supplies ordered decimal IDs. Never carry a previous list
    // into broadcast mode or assume which unused fields a server requires.
    draft.robot_id.reset();
    if (draft.is_send_all == 0u) {
        auto list = domain::makeMapClickRecipients(team, recipients);
        if (const auto *issue = std::get_if<domain::MapClickRecipientIssue>(&list)) {
            using Issue = domain::MapClickRecipientIssue;
            switch (*issue) {
            case Issue::EmptySelection: return QStringLiteral("请填写己方接收编号。");
            case Issue::TooMany: return QStringLiteral("最多指定 7 个接收编号。");
            case Issue::OtherTeam: return QStringLiteral("接收列表中有对方编号，请改用己方编号。");
            case Issue::ReservedId: return QStringLiteral("接收列表中有保留编号。");
            default: return QStringLiteral("接收列表中有无法识别的编号。");
            }
        }
        draft.robot_id = std::get<std::string>(std::move(list));
    } else if (draft.is_send_all != 1u && draft.is_send_all != 2u) {
        return QStringLiteral("请选择标记范围。");
    }
    if (domain::mapClickStyleProblem(draft))
        return draft.mode == 4u ? QStringLiteral("图标限单个大写字母 C–L、N、O 或 Q–Z。")
                                : QStringLiteral("请选择标记类型。");
    if (const auto issue = domain::mapClickTargetProblem(draft, team)) {
        using Issue = domain::MapClickTargetIssue;
        switch (*issue) {
        case Issue::OutsideField: return QStringLiteral("坐标超出场地范围。");
        case Issue::MissingCoordinate:
        case Issue::NonFiniteCoordinate: return QStringLiteral("请填写有效的 X 和 Y 米值。");
        case Issue::OwnTeam: return QStringLiteral("目标为己方，请填写对方编号。");
        case Issue::UnknownOpponent:
        case Issue::MissingOpponent:
        case Issue::ReservedOpponent: return QStringLiteral("请填写有效的对方编号。");
        default: return QStringLiteral("请选择标记目标。");
        }
    }
    return draft;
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

void ClientSession::acceptBasicMessage(const domain::BasicMessage &message, qint64 ageMs)
{
    if (!active_ || connectionState_ != domain::ConnectionState::Connected) return;
    const auto generation = dataGeneration_;
    ageMs = qMax<qint64>(0, ageMs);
    const auto elapsed = receiveClock_.elapsed();
    const auto now = elapsed - ageMs;
    const auto &identity = basicState_.robotStatic;
    const bool identityReady = freshIdentity(identity, robotId_, elapsed);
    auto &results = basicState_.sentryResults;
    auto &rune = basicState_.rune;
    bool readingsChanged = identityReady ? refreshSeatReadings(basicState_, elapsed)
                                         : basicState_.clearSeatReadings();
    if (!identityReady && domain::isHeavySeat(seat_, robotId_))
        readingsChanged |= basicState_.robotModule.clear();
    // The allied base is receiver-relative for all seats.
    if (!identityReady) readingsChanged |= basicState_.units.clear();
    // A queued message can detect the expired identity before the timer.
    // Report that reason in the same update that drops the readings.
    if (!identityReady && (domain::isCommanderSeat(seat_, robotId_) || domain::isHeavySeat(seat_, robotId_)))
        readingsChanged |= refreshAge(basicState_.robotStatic, elapsed, slowSampleMs);

    // These 1 Hz reports carry no owner. Replace the entire reading, even for
    // a zero-byte packet, and keep the original arrival time across queuing.
    const auto acceptSeatSample = [&](auto &reading, const auto &report, bool applicable) {
        const bool accepted = identityReady && applicable;
        if (accepted) reading = {report, ageMs >= slowSampleMs, now};
        if ((accepted || readingsChanged) && generation == dataGeneration_) emit basicStateChanged();
    };
    if (const auto *bytes = std::get_if<domain::CustomByteBlock>(&message)) {
        if (identityReady && domain::isOperatorSeat(seat_, robotId_)
            && (!bytes->data || bytes->data->size() <= domain::CustomByteBlock::maxDataBytes)) {
            auto &slot = basicState_.customByteBlock;
            const bool stale = ageMs >= fastSampleMs;
            // Keep every replacement, but a 50 Hz stream of equal-length frames
            // must not force the complete workbench to redraw.
            const auto length = [](const domain::CustomByteBlock &block) -> std::optional<std::size_t> {
                if (!block.data) return std::nullopt;
                return block.data->size();
            };
            readingsChanged |= !slot.value || slot.stale != stale
                || (!stale && length(*slot.value) != length(*bytes));
            slot = {*bytes, stale, now};
        }
        if (readingsChanged && generation == dataGeneration_) emit basicStateChanged();
        return;
    }
    if (const auto *buff = std::get_if<domain::Buff>(&message)) {
        const bool accepted = identityReady && domain::isHeavySeat(seat_, robotId_)
            && buff->robot_id == identity.value->robot_id;
        if (accepted) {
            basicState_.lastBuff = {*buff, ageMs >= slowSampleMs, now};
            auto &reading = basicState_.buffs.select(buff->buff_type.value_or(0));
            reading.sample = basicState_.lastBuff;
            refreshBuff(reading, elapsed);
        }
        if ((accepted || readingsChanged) && generation == dataGeneration_) emit basicStateChanged();
        return;
    }
    if (const auto *sample = std::get_if<domain::TechCoreMotionStateSync>(&message))
        return acceptSeatSample(basicState_.techCoreMotionState, *sample, receivesTechCoreMotionState());
    if (const auto *sample = std::get_if<domain::RobotPerformanceSelectionSync>(&message))
        return acceptSeatSample(basicState_.performanceSelection, *sample, receivesPerformanceSelection());
    if (const auto *report = std::get_if<domain::RobotPosition>(&message)) {
        const bool sentry = receivesSentryPosition();
        const bool accepted = identityReady && (sentry || receivesOwnPosition());
        if (accepted) {
            // §2.2.13 and P-007. A commander is not the owner of the sentry's coordinates.
            const auto owner = sentry ? (robotId_ == 6 ? 7u : 107u) : *identity.value->robot_id;
            auto &reading = sentry ? basicState_.sentryPosition : basicState_.robotPosition;
            acceptPosition(reading, *report, owner, now, ageMs >= slowSampleMs);
        }
        if ((accepted || readingsChanged) && generation == dataGeneration_) emit basicStateChanged();
        return;
    }
    if (const auto *sample = std::get_if<domain::SentryStatusSync>(&message))
        return acceptSeatSample(basicState_.sentryStatus, *sample, receivesSentryStatus());
    if (const auto *sample = std::get_if<domain::DartSelectTargetStatusSync>(&message))
        return acceptSeatSample(basicState_.dartStatus, *sample, receivesDartStatus());
    if (const auto *result = std::get_if<domain::SentryCtrlResult>(&message)) {
        const bool accepted = identityReady && receivesSentryCtrlResult();
        // Silence is normal after a trigger. Do not refresh the posture or
        // infer that this terminal requested the operation.
        if (accepted) results.append(*result, now);
        if ((accepted || readingsChanged) && generation == dataGeneration_) emit basicStateChanged();
        return;
    }
    if (const auto *sample = std::get_if<domain::RuneStatusSync>(&message)) {
        bool accepted = false;
        if (identityReady && receivesRuneStatus()) {
            if (sample->average_rings && !std::isfinite(*sample->average_rings)) {
                setDiagnostic(QStringLiteral("已丢弃 RuneStatusSync 坏包，平均环数必须为有限数值。"));
            } else {
                const bool stale = ageMs >= slowSampleMs;
                const auto *game = stale ? nullptr : freshGame(basicState_, elapsed);
                const auto *previous = rune.value && !rune.stale ? &*rune.value : nullptr;
                rune = {domain::RuneReading{*sample, game, previous}, stale, now};
                accepted = true;
            }
        }
        if ((accepted || readingsChanged) && generation == dataGeneration_) emit basicStateChanged();
        return;
    }
    // A typed source can bypass the wire decoder. Reject the whole sample here too.
    if (const auto *dynamic = std::get_if<domain::RobotDynamicData>(&message);
        identityReady && dynamic && dynamic->last_projectile_fire_rate
        && !std::isfinite(*dynamic->last_projectile_fire_rate)) {
        setDiagnostic(QStringLiteral("已丢弃 RobotDynamicStatus 坏包，上一次弹丸射速必须为有限数值。"));
        if (readingsChanged && generation == dataGeneration_) emit basicStateChanged();
        return;
    }
    std::visit([&](const auto &data) {
        using T = std::decay_t<decltype(data)>;
        const qint64 threshold = std::is_same_v<T, domain::GameData>
            || std::is_same_v<T, domain::RobotDynamicData> ? fastSampleMs : slowSampleMs;
        const auto save = [&](auto &sample) { sample = {data, ageMs >= threshold, now}; };
        // A replacement must not bridge a stale gap while the refresh timer
        // is delayed. Check the old samples before overwriting either one.
        if constexpr (std::is_same_v<T, domain::GameData> || std::is_same_v<T, domain::RobotStaticData>) {
            // The focus probe can synchronously stop or replace this connection.
            // Never write the previous connection's report into its successor.
            heavyControlInput_.revalidate();
            if (generation != dataGeneration_) return;
        }
        if constexpr (std::is_same_v<T, domain::GameData>) {
            bool roundChanged = false;
            // The round number starts at one. A missing field in a partial
            // sample carries no evidence that the previous round has ended.
            if (data.current_round && *data.current_round > 0) {
                if (lastKnownRound_ && lastKnownRound_ != data.current_round) {
                    roundChanged = true;
                    // The previous ID can still match, but its level belongs to the old round.
                    staticFromCurrentRound_ = false;
                    // §2.2.12 has no round number. Wait for a new installation permission.
                    if (domain::isHeavySeat(seat_, robotId_)) basicState_.robotModule.clear();
                    ++draftGeneration_;
                    ++lifeGeneration_;
                    heavyControlInput_.clear();
                    basicState_.clearSeatReadings();
                    // Logistics carries no round number. A previous success must not carry over.
                    basicState_.units.clear();
                    basicState_.logistics.clear();
                    basicState_.globalSpecialMechanism = {};
                    basicState_.clearEvents();
                    basicState_.robotInjury = {};
                    basicState_.robotRespawn = {};
                    observedDead_ = false;
                }
                lastKnownRound_ = data.current_round;
            }
            // Rule §6.5. Invalidate trial inputs on both edges of the control
            // restriction. Neither a partial report nor an unknown stage ends it.
            if (roundChanged) inControlCountdown_ = false;
            if (data.current_stage && *data.current_stage <= 5) {
                const bool countdown = *data.current_stage == 3;
                if (!roundChanged && countdown != inControlCountdown_
                    && domain::isOperatorSeat(seat_, robotId_)) ++draftGeneration_;
                inControlCountdown_ = countdown;
            }
            save(basicState_.game);
            heavyControlInput_.revalidate();
            if (generation != dataGeneration_) return;
            refreshRune(basicState_, elapsed);
            if (roundChanged) clearEventDiagnostic();
        } else if constexpr (std::is_same_v<T, domain::RobotStaticData>) {
            // Dynamic/global messages have no robot ID. Bind them only after a
            // matching static identity in this session, never infer identity from HP.
            if (data.robot_id != static_cast<std::uint32_t>(robotId_)) {
                heavyControlInput_.clear();
                basicState_.clearSeatReadings();
                identityRejected_ = true;
                rejectedRobotId_ = data.robot_id;
                basicState_.units = {};
                basicState_.logistics = {};
                basicState_.globalSpecialMechanism = {};
                basicState_.clearEvents();
                basicState_.robotDynamic = {};
                basicState_.robotModule = {};
                basicState_.robotInjury = {};
                basicState_.robotRespawn = {};
                observedDead_ = false;
                basicState_.robotStatic = {};
                setDiagnostic(QStringLiteral("静态身份未提供或不匹配：配置机器人 %1，收到 %2；等待身份一致的数据。")
                    .arg(robotId_).arg(data.robot_id ? QString::number(*data.robot_id) : QStringLiteral("未提供")));
            } else {
                identityRejected_ = false;
                rejectedRobotId_.reset();
                if (data.alive_state != 1 || data.connection_state != 1 || data.field_state != 0)
                    dynamicLifeGeneration_ = 0;
                if (data.alive_state == 2) observedDead_ = true;
                if (data.alive_state == 1 && observedDead_) {
                    basicState_.robotInjury = {};
                    basicState_.robotRespawn = {};
                    observedDead_ = false;
                }
                // An expired identity may be replaced before the next freshness tick.
                if (!identityReady) {
                    ++draftGeneration_;
                    ++lifeGeneration_;
                }
                save(basicState_.robotStatic);
                staticFromCurrentRound_ = true;
                heavyControlInput_.revalidate();
                if (generation != dataGeneration_) return;
                if (identity.stale) {
                    basicState_.clearSeatReadings();
                }
                if (diagnostic_.startsWith(QStringLiteral("静态身份"))) setDiagnostic({});
            }
        } else if (identityReady) {
            if constexpr (std::is_same_v<T, domain::EventData>) {
                acceptEvent(data, now);
            }
            if constexpr (std::is_same_v<T, domain::PenaltyInfo>) {
                if (domain::isOperatorSeat(seat_, robotId_))
                    basicState_.penaltyInfo = {data, false, now};
            }
            if constexpr (std::is_same_v<T, domain::GlobalUnitData>) save(basicState_.units);
            if constexpr (std::is_same_v<T, domain::LogisticsData>) save(basicState_.logistics);
            if constexpr (std::is_same_v<T, domain::GlobalSpecialMechanismData>) save(basicState_.globalSpecialMechanism);
            if constexpr (std::is_same_v<T, domain::RobotDynamicData>) {
                save(basicState_.robotDynamic);
                // Keep the independent readout. Never carry a permission
                // across a round change, identity gap or a new life.
                const auto &robot = *identity.value;
                dynamicLifeGeneration_ = robot.alive_state == 1 && robot.connection_state == 1
                    && robot.field_state == 0 ? lifeGeneration_ : 0;
            }
            if constexpr (std::is_same_v<T, domain::RobotModuleData>) save(basicState_.robotModule);
            if constexpr (std::is_same_v<T, domain::RobotInjuryData>) save(basicState_.robotInjury);
            if constexpr (std::is_same_v<T, domain::RobotRespawnData>) save(basicState_.robotRespawn);
        }
    }, message);
    if (generation == dataGeneration_) emit basicStateChanged();
}

void ClientSession::acceptEvent(const domain::EventData &event, qint64 receivedAtMs)
{
    // Triggered reports describe an occurrence and have no periodic expiry.
    basicState_.event = {event, false, receivedAtMs};
    const auto destroyedTeam = event.destroyedOutpostTeam();
    if (const auto elimination = event.elimination()) {
        basicState_.lastElimination = elimination;
    } else if (const auto assembly = event.assemblyResult()) {
        basicState_.lastAssemblyResult = assembly;
    } else if (event.isHeavyBufferEntry()) {
        basicState_.receivedHeavyBufferEntry = true;
    } else if (event.isModularLauncherInstalled()) {
        basicState_.receivedModularLauncherInstalled = true;
    } else if (destroyedTeam) {
        basicState_.lastDestroyedOutpost = destroyedTeam;
    } else if (const auto hit = event.dartHit()) {
        basicState_.lastDartHit = hit;
    } else if (event.isOpponentDartGateOpened()) {
        basicState_.receivedOpponentDartGateOpened = true;
    } else if (event.isOwnBaseAttacked()) {
        // Event 11 has no damage amount, timestamp or matching health sample.
        basicState_.receivedOwnBaseAttacked = true;
    } else if (event.isOpponentOutpostStop()) {
        basicState_.receivedOpponentOutpostStop = true;
    } else if (event.isOpponentBaseArmorOpen()) {
        basicState_.receivedOpponentBaseArmorOpen = true;
    } else if (const auto result = event.largeRuneResult()) {
        basicState_.lastLargeRuneResult = result;
    } else if (const auto rune = event.activatedRune()) {
        basicState_.lastActivatedRune = rune;
    } else if (event.positionControl()) {
        if (event.isOutpostChange()) {
            basicState_.lastOutpostEvent = event;
        } else {
            basicState_.lastBaseEvent = event;
        }
    } else {
        const auto id = event.event_id ? QString::number(*event.event_id) : QStringLiteral("未提供");
        const auto reason = event.event_id >= 1 && event.event_id <= 16
            ? QStringLiteral("当前工作台尚未展示") : QStringLiteral("未知编号");
        QString param = QStringLiteral("未提供");
        if (event.param) {
            // Keep the complete raw value in BasicState and bound only the UI preview.
            constexpr size_t previewLimit = 96;
            const auto &raw = *event.param;
            size_t length = std::min(raw.size(), previewLimit);
            if (length < raw.size()) {
                while (length && (static_cast<unsigned char>(raw[length]) & 0xc0u) == 0x80u) --length;
            }
            param = QString::fromUtf8(raw.data(), static_cast<qsizetype>(length));
            if (length < raw.size()) param += QStringLiteral("…（共 %1 字节）").arg(raw.size());
        }
        setDiagnostic(QStringLiteral("Event %1（%2），参数：%3").arg(id, reason, param));
        return;
    }
    basicState_.appendEvent(event);
    clearEventDiagnostic();
}

void ClientSession::clearEventDiagnostic()
{
    if (diagnostic_.startsWith(QStringLiteral("Event "))
        || diagnostic_.startsWith(QStringLiteral("已丢弃 Event 坏包"))) setDiagnostic({});
}

void ClientSession::refreshFreshness()
{
    if (!active_) return;
    const auto generation = dataGeneration_;
    const auto now = receiveClock_.elapsed();
    bool changed = false;
    const auto refresh = [&](auto &sample, qint64 timeout) {
        changed |= refreshAge(sample, now, timeout);
    };
    refresh(basicState_.game, fastSampleMs);
    refresh(basicState_.units, slowSampleMs);
    refresh(basicState_.logistics, slowSampleMs);
    refresh(basicState_.globalSpecialMechanism, slowSampleMs);
    refresh(basicState_.robotStatic, slowSampleMs);
    heavyControlInput_.revalidate();
    if (generation != dataGeneration_) return; // The new session has its own clock.
    refresh(basicState_.robotDynamic, fastSampleMs);
    refresh(basicState_.robotModule, slowSampleMs);
    refresh(basicState_.robotInjury, slowSampleMs);
    refresh(basicState_.robotRespawn, slowSampleMs);
    if (basicState_.robotStatic.stale) {
        changed |= basicState_.clearSeatReadings();
        changed |= basicState_.units.clear();
    } else {
        changed |= refreshSeatReadings(basicState_, now);
    }
    if (changed) emit basicStateChanged();
}

} // namespace rm27::application
