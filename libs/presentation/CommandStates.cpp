#include "ClientViewModel.h"

#include "FieldReadings.h"
#include "SentryModeText.h"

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

QString assemblyActionLabel(domain::AssemblyAction action)
{
    using Action = domain::AssemblyAction;
    switch (action) {
    case Action::Start: return QStringLiteral("开始装配");
    case Action::Confirm: return QStringLiteral("确认装配");
    case Action::Cancel: return QStringLiteral("取消装配");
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
        {QStringLiteral("deliveryText"), delivery.text},
        {QStringLiteral("observationText"), observation.text},
        {QStringLiteral("businessText"), detail},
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
            auto row = commandRow(command);
            if (spec.action == domain::Operation::Assembly) {
                if (const auto request = session_.lastAssemblyRequest()) {
                    row.insert(QStringLiteral("operation"), static_cast<int>(request->action));
                    row.insert(QStringLiteral("operationText"), assemblyActionLabel(request->action));
                    row.insert(QStringLiteral("difficulty"), request->difficulty);
                }
            } else if (spec.action == domain::Operation::MapClick) {
                if (const auto request = session_.lastMapClickRequest()) {
                    row.insert(QStringLiteral("parameters"), mapClickParameters(*request));
                }
            } else if (spec.action == domain::Operation::SentryMode) {
                const auto requested = session_.requestedSentryMode();
                row.insert(QStringLiteral("mode"), sentryModeKey(requested));
                row.insert(QStringLiteral("modeLabel"), sentryModeLabel(requested));
            }
            states.insert(QString::fromLatin1(spec.key), row);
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
