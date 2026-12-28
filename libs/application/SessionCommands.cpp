#include "ClientSession.h"

#include "protocol/BasicCodec.h"

namespace rm27::application {
namespace {

// 客户端提示期限，不是裁判系统的判定时限。超时后只保留未知结果，不自动重发。
constexpr qint64 observationTimeoutMs = 3000;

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
               CommandObservation::Waiting, {}, packet.topic, commandId, {}};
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
        } else {
            command.delivery = CommandDelivery::Failed;
            command.observation = CommandObservation::Unknown;
            command.detail = error;
        }
        notifyCommands();
        return;
    }
}

void ClientSession::observeCommand(domain::Operation action, qint64 receivedAtMs, const QString &detail,
                                   quint32 commandId, std::optional<quint32> resultCode)
{
    const auto found = commands_.find({action, commandId});
    if (found == commands_.end()) {
        return;
    }
    auto &command = found->second;
    if (command.observation != CommandObservation::Waiting || receivedAtMs < command.submittedAtMs
        || sampleExpired(command.submittedAtMs, receivedAtMs, observationTimeoutMs)) {
        return;
    }
    command.observation = CommandObservation::Observed;
    command.resultCode = resultCode;
    command.detail = detail;
    notifyCommands();
}

void ClientSession::expireCommands(qint64 nowMs)
{
    bool changed = false;
    for (auto &[key, command] : commands_) {
        if (command.observation == CommandObservation::Waiting
            && sampleExpired(command.submittedAtMs, nowMs, observationTimeoutMs)) {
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
    pendingAmmo_.reset();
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
