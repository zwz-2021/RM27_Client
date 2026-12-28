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

CommandStatus ClientSession::commandStatus(domain::Operation action) const
{
    if (!domain::operationSpec(action) || !confirmedReadTimeMs()) {
        return {};
    }
    return commands_[static_cast<std::size_t>(action)];
}

void ClientSession::notifyCommands()
{
    // 换局和身份清理可能还在更新整批读数，通知排回主线程，界面再按当前身份取值。
    QMetaObject::invokeMethod(this, &ClientSession::commandsChanged, Qt::QueuedConnection);
}

QString ClientSession::submitCommand(domain::Operation action, const protocol::EncodeResult &packet)
{
    // 请求号只在本地关联 PUBACK，换连接也不复用。同步失败不覆盖上一次有效提交。
    const auto requestId = ++lastRequestId_;
    const auto error = submitOperation(action, packet, requestId);
    if (!error.isEmpty()) {
        return error;
    }
    auto &command = commands_[static_cast<std::size_t>(action)];
    command = {requestId, receiveClock_.elapsed(), CommandDelivery::Submitted,
               CommandObservation::Waiting, {}};
    notifyCommands();
    return {};
}

void ClientSession::acceptCommandReceipt(quint64 requestId, const QString &error)
{
    for (const auto &spec : domain::operationSpecs) {
        auto &command = commands_[static_cast<std::size_t>(spec.action)];
        if (command.requestId != requestId || command.delivery != CommandDelivery::Submitted) {
            continue;
        }
        if (spec.action == domain::Operation::MapClick) {
            finishMapClickInterval();
        }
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

void ClientSession::observeCommand(domain::Operation action, qint64 receivedAtMs, const QString &detail)
{
    auto &command = commands_[static_cast<std::size_t>(action)];
    if (command.observation != CommandObservation::Waiting || receivedAtMs < command.submittedAtMs
        || sampleExpired(command.submittedAtMs, receivedAtMs, observationTimeoutMs)) {
        return;
    }
    command.observation = CommandObservation::Observed;
    command.detail = detail;
    notifyCommands();
}

void ClientSession::expireCommands(qint64 nowMs)
{
    bool changed = false;
    for (auto &command : commands_) {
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
    bool changed = false;
    for (const auto &spec : domain::operationSpecs) {
        auto &command = commands_[static_cast<std::size_t>(spec.action)];
        if (!command.requestId) {
            continue;
        }
        if (spec.action == domain::Operation::MapClick && command.delivery == CommandDelivery::Submitted) {
            finishMapClickInterval();
        }
        command = {};
        changed = true;
    }
    lastMapClick_.reset();
    if (changed) {
        notifyCommands();
    }
}

} // namespace rm27::application
