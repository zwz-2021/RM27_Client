#include "ClientViewModel.h"

namespace rm27::presentation {
namespace {

struct Label {
    QString code;
    QString text;
};

Label describeDelivery(application::CommandDelivery delivery)
{
    using Delivery = application::CommandDelivery;
    switch (delivery) {
    case Delivery::Submitted: return {QStringLiteral("submitted"), QStringLiteral("已提交，等待 MQTT 回执")};
    case Delivery::Acknowledged: return {QStringLiteral("acknowledged"), QStringLiteral("MQTT 已确认")};
    case Delivery::Failed: return {QStringLiteral("failed"), QStringLiteral("MQTT 传输失败")};
    case Delivery::Idle: return {};
    }
    return {};
}

Label describeObservation(application::CommandObservation observation)
{
    using Observation = application::CommandObservation;
    switch (observation) {
    case Observation::Waiting: return {QStringLiteral("waiting"), QStringLiteral("等待业务同步")};
    case Observation::Observed: return {QStringLiteral("observed"), QStringLiteral("已观察到同步")};
    case Observation::Confirmed: return {QStringLiteral("confirmed"), QStringLiteral("操作已确认")};
    case Observation::Rejected: return {QStringLiteral("rejected"), QStringLiteral("操作被拒绝")};
    case Observation::Unknown: return {QStringLiteral("unknown"), QStringLiteral("结果未知")};
    case Observation::None: return {};
    }
    return {};
}

QVariantMap commandRow(const application::CommandStatus &command)
{
    const auto delivery = describeDelivery(command.delivery);
    const auto observation = describeObservation(command.observation);
    auto detail = command.detail.isEmpty() ? observation.text : command.detail;
    if (command.delayRemainingSeconds > 0) {
        detail = QStringLiteral("距最早生效约 %1 秒，仍须等待同步").arg(command.delayRemainingSeconds);
    }
    QVariantMap row{
        {QStringLiteral("requestId"), QString::number(command.requestId)},
        {QStringLiteral("delivery"), delivery.code},
        {QStringLiteral("observation"), observation.code},
        {QStringLiteral("delayRemainingSeconds"), command.delayRemainingSeconds},
        {QStringLiteral("detail"), command.detail},
        {QStringLiteral("text"), QStringLiteral("%1 · %2").arg(delivery.text, detail)}
    };
    if (command.commandId) {
        row.insert(QStringLiteral("commandId"), command.commandId);
    }
    if (command.resultCode) {
        row.insert(QStringLiteral("resultCode"), *command.resultCode);
    }
    return row;
}

} // namespace

QVariantMap ClientViewModel::commandStates() const
{
    QVariantMap states;
    for (const auto &spec : domain::operationSpecs) {
        const auto command = session_.commandStatus(spec.action);
        if (command.requestId) {
            states.insert(QString::fromLatin1(spec.key), commandRow(command));
        }
    }
    return states;
}

QVariantMap ClientViewModel::sentryCommandStates() const
{
    QVariantMap states;
    for (const auto id : domain::sentryCommands) {
        const auto command = session_.commandStatus(domain::Operation::SentryControl, id);
        if (command.requestId) {
            states.insert(QString::number(id), commandRow(command));
        }
    }
    return states;
}

} // namespace rm27::presentation
