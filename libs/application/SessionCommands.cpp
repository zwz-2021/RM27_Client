#include "ClientSession.h"

#include "protocol/BasicCodec.h"

namespace rm27::application {
namespace {

// 客户端提示期限，不是裁判系统的判定时限。超时后只保留未知结果，不自动重发。
constexpr qint64 observationTimeoutMs = 3000;
constexpr qint64 msPerSecond = 1000;

int effectDelaySeconds(domain::Operation action)
{
    using Action = domain::Operation;
    switch (action) {
    case Action::RemoteHeal: return domain::RemoteHeal::delaySeconds;
    case Action::RemoteAmmo17mm:
    case Action::RemoteAmmo42mm: return domain::RemoteAmmo::delaySeconds;
    default: return 0;
    }
}

qint64 earliestEffectMs(domain::Operation action, const CommandStatus &command)
{
    return command.submittedAtMs + effectDelaySeconds(action) * msPerSecond;
}

} // namespace

QString ClientSession::commandPrerequisiteError(domain::Operation action, quint64 generation) const
{
    const auto error = operationAccessError(action);
    if (!error.isEmpty()) {
        return error;
    }
    if (!generation || generation != draftGeneration()) {
        return QStringLiteral("本次输入已失效，请重新核对。");
    }
    const auto *game = freshGameForIdentity();
    if (!game || !game->current_round.value_or(0) || !game->current_stage) {
        return QStringLiteral("请等待本局有效的比赛状态。");
    }
    if (game->is_paused.value_or(true)) {
        return QStringLiteral("比赛暂停或未提供暂停状态。");
    }
    if (action == domain::Operation::SentryMode) {
        // §5.7.2 只有方式选择走赛前窗口。赛中哨兵干预仍由比赛阶段和独立许可约束。
        using Window = domain::SentrySelectionWindow;
        switch (domain::sentrySelectionWindow(game)) {
        case Window::Preparation: return {};
        case Window::NotStarted: return QStringLiteral("三分钟准备阶段尚未开始。");
        case Window::Closed: return QStringLiteral("已进入自检或后续阶段，哨兵方式选择已截止。");
        case Window::Unknown: return QStringLiteral("无法核实哨兵方式选择时段。");
        }
    }
    if (*game->current_stage != domain::competitionStage) {
        return QStringLiteral("这项操作需要在比赛进行中提交。");
    }
    return {};
}

CommandStatus ClientSession::commandStatus(domain::Operation action, std::optional<quint32> commandId) const
{
    if (!domain::operationSpec(action) || !confirmedReadTimeMs()) {
        return {};
    }
    CommandStatus latest;
    for (const auto &[key, command] : commands_) {
        if (key.first == action && (!commandId || *commandId == key.second)
            && command.requestId > latest.requestId) {
            latest = command;
        }
    }
    return latest;
}

void ClientSession::notifyCommands()
{
    // 换局和身份清理可能还在更新整批读数，通知排回主线程，界面再按当前身份取值。
    QMetaObject::invokeMethod(this, &ClientSession::commandsChanged, Qt::QueuedConnection);
}

QString ClientSession::submitCommand(domain::Operation action, const protocol::EncodeResult &packet,
                                     quint32 commandId)
{
    if (!packet.error.isEmpty()) {
        return packet.error;
    }
    const auto *contract = protocol::uplinkContractFor(packet.topic);
    const auto last = lastSubmission_.find(packet.topic);
    if (contract && contract->frequencyHz > 0 && last != lastSubmission_.end()) {
        constexpr auto secondNs = std::chrono::nanoseconds(std::chrono::seconds(1)).count();
        const auto hz = contract->frequencyHz;
        const auto interval = std::chrono::nanoseconds((secondNs + hz - 1) / hz);
        if (CommandClock::now() - last->second < interval) {
            return QStringLiteral("%1 最高 %2 Hz，请稍后重新确认。").arg(packet.topic).arg(hz);
        }
    }

    // 请求号只在本地关联 PUBACK，换连接也不复用。同步失败不覆盖上一次有效提交。
    const auto requestId = ++lastRequestId_;
    const auto error = submitOperation(action, packet, requestId);
    if (!error.isEmpty()) {
        return error;
    }
    lastSubmission_[packet.topic] = CommandClock::now();
    auto &command = commands_[{action, commandId}];
    command = {requestId, receiveClock_.elapsed(), CommandDelivery::Submitted,
               CommandObservation::Waiting, {}, packet.topic, commandId, {}, effectDelaySeconds(action)};
    notifyCommands();
    return {};
}

void ClientSession::finishCommandTransport(domain::Operation action, const CommandStatus &command)
{
    // 等待回执或清理旧连接的时间也计入占用，不能借重连或切换参数抢发下一包。
    lastSubmission_[command.topic] = CommandClock::now();
    if (action == domain::Operation::MapClick) {
        finishMapClickInterval();
    }
}

void ClientSession::acceptCommandReceipt(quint64 requestId, const QString &error)
{
    for (auto &[key, command] : commands_) {
        if (command.requestId != requestId || command.delivery != CommandDelivery::Submitted) {
            continue;
        }
        finishCommandTransport(key.first, command);
        if (error.isEmpty()) {
            command.delivery = CommandDelivery::Acknowledged;
            if (key.first == domain::Operation::DartLaunch) {
                // §2.2.29 没有发射回执。事件 9 也无法绑定到这次确认，不等待一个不存在的结果包。
                command.observation = CommandObservation::Unknown;
                command.detail = QStringLiteral("发射结果未知，请在官方端核实。不会自动重发。");
            }
        } else {
            command.delivery = CommandDelivery::Failed;
            command.delayRemainingSeconds = 0;
            command.observation = CommandObservation::Unknown;
            command.detail = error;
        }
        notifyCommands();
        return;
    }
}

CommandStatus *ClientSession::pendingObservation(domain::Operation action, qint64 receivedAtMs, quint32 commandId)
{
    const auto found = commands_.find({action, commandId});
    if (found == commands_.end()) {
        return nullptr;
    }
    auto &command = found->second;
    // §5.3.1、§5.4.2 远程兑换成功后才计六秒，本地提交仅给出最早可能的生效时刻。
    const auto earliestMs = earliestEffectMs(action, command);
    if (command.observation != CommandObservation::Waiting || receivedAtMs < earliestMs
        || sampleExpired(earliestMs, receivedAtMs, observationTimeoutMs)) {
        return nullptr;
    }
    return &command;
}

void ClientSession::observeCommand(domain::Operation action, qint64 receivedAtMs, const QString &detail,
                                   quint32 commandId, std::optional<quint32> resultCode)
{
    if (auto *command = pendingObservation(action, receivedAtMs, commandId)) {
        command->delayRemainingSeconds = 0;
        command->observation = CommandObservation::Observed;
        command->resultCode = resultCode;
        command->detail = detail;
        notifyCommands();
    }
}

void ClientSession::markResultUnknown(domain::Operation action, qint64 receivedAtMs, const QString &reason)
{
    // 无编号的通知单独留在实收记录中，不能把原码记为本次命令的结果。
    if (auto *command = pendingObservation(action, receivedAtMs, 0)) {
        command->observation = CommandObservation::Unknown;
        command->detail = reason;
        notifyCommands();
    }
}

void ClientSession::stopHealOnDeath(qint64 receivedAtMs)
{
    constexpr auto action = domain::Operation::RemoteHeal;
    const auto found = commands_.find({action, 0});
    if (found == commands_.end()) {
        return;
    }
    auto &command = found->second;
    if (command.observation != CommandObservation::Waiting || receivedAtMs < command.submittedAtMs) {
        return;
    }
    // 战亡同步可能晚于服务器判定。只结束本次生命的观察，不能从到账前的 PUBACK 推断扣费。
    command.detail = receivedAtMs < earliestEffectMs(action, command)
        ? QStringLiteral("等待期内已同步战亡。若本次回血已受理，按规则失效且不退金币，扣费待核。")
        : QStringLiteral("已同步战亡，停止关联上一生命的回血，生效与扣费待核。");
    command.delayRemainingSeconds = 0;
    command.observation = CommandObservation::Unknown;
    notifyCommands();
}

void ClientSession::expireCommands(qint64 nowMs)
{
    bool changed = false;
    for (auto &[key, command] : commands_) {
        if (command.observation != CommandObservation::Waiting) {
            continue;
        }
        const auto earliestMs = earliestEffectMs(key.first, command);
        const auto remaining = qMax<qint64>(0, earliestMs - nowMs);
        const auto seconds = static_cast<int>((remaining + msPerSecond - 1) / msPerSecond);
        if (seconds != command.delayRemainingSeconds) {
            command.delayRemainingSeconds = seconds;
            changed = true;
        }
        if (sampleExpired(earliestMs, nowMs, observationTimeoutMs)) {
            command.observation = CommandObservation::Unknown;
            command.detail = QStringLiteral("等待同步超时，结果未知，请核对实收状态。");
            changed = true;
        }
    }
    if (changed) {
        notifyCommands();
    }
}

void ClientSession::clearCommands()
{
    lastAssembly_.reset();
    lastAssemblyConfirmMs_.reset();
    requestedSentryMode_ = domain::SentryControlMode::Unverified;
    pendingAmmo_.reset();
    lastDartRetargetSeconds_.reset();
    if (commands_.empty()) {
        return;
    }
    for (const auto &[key, command] : commands_) {
        if (command.delivery == CommandDelivery::Submitted) {
            finishCommandTransport(key.first, command);
        }
    }
    commands_.clear();
    lastMapClick_.reset();
    notifyCommands();
}

} // namespace rm27::application
