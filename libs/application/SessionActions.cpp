#include "ClientSession.h"

#include "SampleFreshness.h"
#include "domain/MatchClock.h"

namespace rm27::application {
namespace {

HeavyControlState controlStage(const domain::GameData &game)
{
    using State = HeavyControlState;
    if (!game.current_stage) {
        return State::MissingStage;
    }
    switch (*game.current_stage) {
    case domain::beforeMatchStage: return State::BeforeMatch;
    case domain::preparationStage: return State::Preparation;
    case domain::selfCheckStage: return State::SelfCheck;
    case domain::countdownStage: return State::Countdown;
    case domain::competitionStage: break;
    case domain::finalStage: return State::Settlement;
    default: return State::UnknownStage;
    }

    // 正局号和明确未暂停必须来自这一包，缺失时不能沿用上一包。
    if (!game.current_round.value_or(0)) {
        return State::MissingRound;
    }
    if (!game.is_paused) {
        return State::MissingPause;
    }
    return *game.is_paused ? State::Paused : State::MatchInProgress;
}

} // namespace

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
    const auto unavailable = basicState_.game.value ? State::ExpiredGame : State::MissingGame;
    const auto stage = game ? controlStage(*game) : unavailable;
    if (stage == State::Countdown) {
        return stage;
    }
    if (!freshIdentity(basicState_.robotStatic, robotId_, nowMs)) {
        const auto &identity = basicState_.robotStatic.value;
        const bool matches = identity && identity->robot_id == static_cast<std::uint32_t>(robotId_);
        return matches ? State::ExpiredIdentity : State::MissingIdentity;
    }
    return stage;
}

QString ClientSession::businessActionPrerequisiteError() const
{
    using domain::OperatorSeat;
    // 先检查席位，步兵无论是否连上服务器都只读。
    if (seat_ == OperatorSeat::Infantry) {
        return QStringLiteral("步兵席只读，请在官方操作端执行赛事操作。");
    }
    if (seat_ != OperatorSeat::Heavy && seat_ != OperatorSeat::Commander) {
        return QStringLiteral("尚未指定操作席位，当前只允许接收数据。");
    }

    const auto seat = seat_ == OperatorSeat::Heavy ? QStringLiteral("重装席") : QStringLiteral("指挥席");
    if (!domain::isOperatorSeat(seat_, robotId_)) {
        return seat + QStringLiteral("与配置的机器人编号不符，无法操作。");
    }
    if (active_ && connectionState_ == domain::ConnectionState::Subscribing) {
        return seat + QStringLiteral("正在订阅，请等订阅就绪后再操作。");
    }
    if (!active_ || connectionState_ != domain::ConnectionState::Connected) {
        return seat + QStringLiteral("未连接，无法操作。请先连接数据源。");
    }

    if (rejectedRobotId()) {
        return seat + QStringLiteral("收到的身份与本席不符，无法操作。");
    }
    if (!basicState_.robotStatic.value) {
        return seat + QStringLiteral("尚未收到完整的机器人身份，无法操作。");
    }
    if (!freshIdentity(basicState_.robotStatic, robotId_, receiveClock_.elapsed())) {
        return seat + QStringLiteral("机器人身份已过期，请等待新的身份数据。");
    }
    return {};
}

void ClientSession::discardOperatorDrafts()
{
    if (!domain::isOperatorSeat(seat_, robotId_)) {
        return;
    }
    ++draftGeneration_;
    emit operatorDraftsDiscarded();
}

quint64 ClientSession::draftGeneration() const
{
    if (!domain::isOperatorSeat(seat_, robotId_) || !confirmedReadTimeMs()) {
        return 0;
    }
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
    if (actionFeedback_ == detail) {
        return;
    }
    actionFeedback_ = detail;
    emit actionFeedbackChanged();
}

} // namespace rm27::application
