#include "ClientSession.h"

#include "SampleFreshness.h"
#include "domain/MatchClock.h"
#include "protocol/BasicCodec.h"

#include <QPointer>
#include <QStringList>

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
    if (permissionsExpired_) {
        return QStringLiteral("本机设置已更改或无法读取，已停发。请断开并重选后核对许可。");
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

QString ClientSession::submitOperation(domain::Operation action, const protocol::EncodeResult &packet,
                                       quint64 requestId)
{
    // 不依赖定时刷新。确认到实际交付间登记也可能被其他实例撤销。
    refreshPermissions();
    if (const auto error = operationAccessError(action); !error.isEmpty()) {
        return error;
    }
    if (!packet.error.isEmpty()) {
        return packet.error;
    }
    if (!protocol::uplinkContractFor(packet.topic)) {
        return QStringLiteral("消息不在终端上行清单内。");
    }
    return source_.submitUplink({robotId_, action, packet.topic, packet.payload, requestId});
}

void ClientSession::submitHeavyControl(const QByteArray &data)
{
    // 排队期间可能跨过身份或比赛状态的有效期。调度器取样后仍按交付时刻复核。
    const auto error = heavyControlState() == HeavyControlState::MatchInProgress
        ? submitOperation(domain::Operation::CustomControl, protocol::encodeCustomControl(data))
        : QStringLiteral("当前重装身份或比赛阶段不允许发送控制数据。");
    emit heavyControlSubmitted(error, data);
}

QString ClientSession::sendHeavyControlOnce(quint64 generation, const QByteArray &data)
{
    const auto error = operationAccessError(domain::Operation::CustomControl);
    if (!error.isEmpty()) {
        return error;
    }
    if (!generation || generation != draftGeneration()
        || heavyControlState() != HeavyControlState::MatchInProgress) {
        return QStringLiteral("输入已失效，请核对身份和比赛状态后重新输入。");
    }
    if (data.size() > domain::customControlMaxDataBytes) {
        return QStringLiteral("控制数据不能超过 %1 字节。").arg(domain::customControlMaxDataBytes);
    }
    auto &input = heavyControlInput_;
    if (input.enabled_ || input.available_) {
        return QStringLiteral("已有控制器占用输入，请先停用。");
    }

    // 手动输入只在这次点击中有效。与设备共用焦点、采集凭据和限频，不能延迟到下一帧。
    const QPointer<ClientSession> alive(this);
    QString result = QStringLiteral("窗口未聚焦、输入失效或发送过快，本次已丢弃。");
    QObject observer;
    connect(this, &ClientSession::heavyControlSubmitted, &observer,
            [&result](const QString &failure) { result = failure; });
    input.setSourceAvailable(true);
    input.setEnabled(true);
    if (const auto ticket = input.beginSample()) {
        input.submit(*ticket, data);
    }
    if (alive) {
        input.setEnabled(false);
        input.setSourceAvailable(false);
    }
    return result;
}

void ClientSession::discardOperatorDrafts()
{
    if (!domain::isOperatorSeat(seat_, robotId_)) {
        return;
    }
    draftGeneration_ = nextLocalId();
    emit operatorDraftsDiscarded();
}

quint64 ClientSession::draftGeneration() const
{
    if (!domain::isOperatorSeat(seat_, robotId_) || !confirmedReadTimeMs()) {
        return 0;
    }
    return draftGeneration_;
}

QString ClientSession::operationAccessError(domain::Operation action) const
{
    const auto error = businessActionPrerequisiteError();
    if (!error.isEmpty()) {
        return error;
    }
    const auto *spec = domain::operationSpec(action);
    if (!spec || spec->seat != seat_) {
        return QStringLiteral("当前席位不支持这项操作。");
    }
    if (!hasOperationGrant(action)) {
        return QStringLiteral("本席未配置“%1”许可，请先核对实际授权。").arg(QString::fromUtf8(spec->title));
    }
    if (spec->protocolGap) {
        return QStringLiteral("%1已登记，尚不能发送。%2。")
            .arg(QString::fromUtf8(spec->title), QString::fromUtf8(spec->protocolGap));
    }
    return {};
}

bool ClientSession::requestBusinessAction()
{
    const auto error = businessActionPrerequisiteError();
    if (!error.isEmpty()) {
        setActionFeedback(error);
        return false;
    }

    // F6 只查清单。重复按键不构成确认，也不复用上一次操作的参数。
    QStringList names;
    QStringList pending;
    for (const auto &spec : domain::operationSpecs) {
        if (!hasOperationGrant(spec.action)) {
            continue;
        }
        const auto title = QString::fromUtf8(spec.title);
        if (spec.protocolGap) {
            pending.append(QStringLiteral("%1（%2）").arg(title, QString::fromUtf8(spec.protocolGap)));
        } else {
            names.append(title);
        }
    }
    const auto seat = seat_ == domain::OperatorSeat::Heavy ? QStringLiteral("重装席") : QStringLiteral("指挥席");
    QString detail;
    if (!names.isEmpty()) {
        detail = QStringLiteral("本机许可清单：%1。请在对应入口核对条件后操作。").arg(names.join(QStringLiteral("、")));
    }
    if (!pending.isEmpty()) {
        detail += QStringLiteral("已登记但不能发送：%1。").arg(pending.join(QStringLiteral("、")));
    }
    if (detail.isEmpty()) {
        detail = QStringLiteral("未配置操作许可，发送尚未开放。");
    }
    setActionFeedback(seat + detail);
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
