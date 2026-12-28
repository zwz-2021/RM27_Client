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

QString ClientSession::checkSentryMode(quint64 generation, quint64 previousRequestId,
                                       domain::SentryControlMode mode) const
{
    constexpr auto action = domain::Operation::SentryMode;
    if (const auto error = commandPrerequisiteError(action, generation); !error.isEmpty()) {
        return error;
    }
    if (!domain::sentryControlCode(mode)) {
        return QStringLiteral("请主动选择自动或半自动控制方式。");
    }
    const auto previous = commandStatus(action);
    if (previous.requestId != previousRequestId) {
        return QStringLiteral("本机已提交其他选择，请重新核对。");
    }
    if (previous.delivery == CommandDelivery::Submitted || previous.observation == CommandObservation::Waiting) {
        return QStringLiteral("上次方式选择还在等待反馈，请勿重复提交。");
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
    const auto result = submitCommand(domain::Operation::SentryMode, protocol::encodePerformanceCommand(request));
    if (result.isEmpty()) {
        requestedSentryMode_ = mode;
    }
    return result;
}

} // namespace rm27::application
