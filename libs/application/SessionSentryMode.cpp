#include "ClientSession.h"

#include "protocol/BasicCodec.h"

namespace rm27::application {

domain::SentryControlMode ClientSession::requestedSentryMode() const
{
    return confirmedReadTimeMs() ? requestedSentryMode_ : domain::SentryControlMode::Unverified;
}

domain::SentryModeReport ClientSession::sentryModeReport() const
{
    using State = domain::SentryModeReport::State;
    domain::SentryModeReport report;
    if (!domain::isCommanderSeat(seat_, robotId_)) {
        return report;
    }
    if (subscriptionReply(QStringLiteral("RobotPerformanceSelectionSync")).state == SubscriptionReply::State::Denied) {
        report.state = State::Denied;
        return report;
    }
    const auto nowMs = confirmedReadTimeMs();
    if (!nowMs) {
        return report;
    }

    const auto &sample = basicState_.performanceSelection;
    const auto *selection = freshSample(sample, *nowMs, slowSampleMs);
    if (!selection) {
        report.state = sample.value ? State::Expired : State::Waiting;
        return report;
    }

    // 收到时无法核实局号的样本不能因稍后补到的 GameStatus 自动变成本局反馈。
    const auto *game = freshGame(basicState_, *nowMs);
    report.state = State::Received;
    report.code = selection->sentry_control;
    report.sameRound = game && game->current_round.value_or(0)
        && game->current_round == basicState_.performanceSelectionRound;
    report.includesPerformance = selection->shooter || selection->chassis;
    return report;
}

QString ClientSession::sentryModeSelectionError(quint64 generation) const
{
    constexpr auto action = domain::Operation::SentryMode;
    if (const auto error = commandPrerequisiteError(action, generation); !error.isEmpty()) {
        return error;
    }
    const auto previous = commandStatus(action);
    if (previous.delivery == CommandDelivery::Submitted || previous.observation == CommandObservation::Waiting) {
        return QStringLiteral("上次方式选择还在等待反馈，请勿重复提交。");
    }
    return {};
}

QString ClientSession::checkSentryMode(quint64 generation, quint64 previousRequestId,
                                       domain::SentryControlMode mode) const
{
    if (const auto error = sentryModeSelectionError(generation); !error.isEmpty()) {
        return error;
    }
    if (!domain::sentryControlCode(mode)) {
        return QStringLiteral("请主动选择自动或半自动控制方式。");
    }
    if (commandStatus(domain::Operation::SentryMode).requestId != previousRequestId) {
        return QStringLiteral("本机已提交其他选择，请重新核对。");
    }
    return {};
}

QString ClientSession::selectSentryMode(quint64 generation, quint64 previousRequestId,
                                        domain::SentryControlMode mode)
{
    const auto error = checkSentryMode(generation, previousRequestId, mode);
    if (!error.isEmpty()) {
        return error;
    }

    // P-007 与两季兼容约定。指挥席保持空中身份，只填字段 3，不替地面机器人填性能。
    // 正式服务器对该身份的接受和反馈归属由现场核对。请求不能直接参与干预计价。
    domain::RobotPerformanceSelectionCommand request;
    request.sentry_control = domain::sentryControlCode(mode);
    constexpr auto action = domain::Operation::SentryMode;
    const auto result = submitCommand(action, protocol::encodePerformanceCommand(request));
    if (!result.isEmpty()) {
        return result;
    }
    requestedSentryMode_ = mode;
    if (sentryModeReport().state == domain::SentryModeReport::State::Denied) {
        markResultUnknown(action, receiveClock_.elapsed(),
                          QStringLiteral("方式同步被拒订，结果未知，请在官方端核实。"));
    }
    return {};
}

void ClientSession::observeSentryMode(qint64 receivedAtMs)
{
    // 1 Hz 周期同步可能先到上一份选择。缺项、冲突或归属不清时继续等，超时统一记为未知。
    if (requestedSentryMode_ == domain::SentryControlMode::Unverified
        || sentryModeReport().comparableMode() != requestedSentryMode_) {
        return;
    }
    // §2.2.24 没有请求号、操作人或结果码。只记录观察到相符，不写入成功结果。
    observeCommand(domain::Operation::SentryMode, receivedAtMs,
                   QStringLiteral("实收方式相符，本机请求是否生效仍未知。"));
}

} // namespace rm27::application
