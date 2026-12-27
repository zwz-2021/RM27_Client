#include "ClientViewModel.h"

#include "DisplayText.h"
#include "domain/SentryIntervention.h"

#include <utility>

namespace rm27::presentation {

namespace {

namespace command = domain::sentryCommand;
using Policy = domain::SentryIntervention;

QString commandName(std::uint32_t id)
{
    switch (id) {
    case 0: return QStringLiteral("无效指令");
    case command::ordinaryAmmo: return QStringLiteral("补血点补弹");
    case 2: return QStringLiteral("未定义指令");
    case command::remoteAmmo: return QStringLiteral("远程补弹");
    case command::remoteHeal: return QStringLiteral("远程回血");
    case command::respawn: return QStringLiteral("确认复活");
    case command::paidRespawn: return QStringLiteral("确认花费金币复活");
    case command::attack: return QStringLiteral("进攻姿态");
    case command::defense: return QStringLiteral("防御姿态");
    case command::movement: return QStringLiteral("移动姿态");
    case command::poweredAttack: return QStringLiteral("强化进攻姿态");
    case command::poweredDefense: return QStringLiteral("强化防御姿态");
    case command::poweredMovement: return QStringLiteral("强化移动姿态");
    default: return QStringLiteral("未知指令");
    }
}

QString sentryCommandLabel(std::uint32_t id)
{
    return QStringLiteral("%1 · %2").arg(id).arg(commandName(id));
}

QString postureComparison(Policy::Comparison result)
{
    using Comparison = Policy::Comparison;
    switch (result) {
    case Comparison::Matches: return QStringLiteral("当前姿态和强化标记已相符，不代表指令已执行。");
    case Comparison::DifferentPosture: return QStringLiteral("与当前姿态不同。");
    case Comparison::DifferentPower: return QStringLiteral("姿态相同，强化标记不同。");
    case Comparison::Unknown: return QStringLiteral("缺少可判读的最新姿态或强化信息。");
    }
    Q_UNREACHABLE();
}

QVariantMap sentryResultItem(const domain::SentryCtrlResult &report)
{
    // §2.2.31～32 两个字段独立可选。结果明确为 0 才是成功，缺失时保持未知。
    const auto command = report.command_id ? sentryCommandLabel(*report.command_id) : QStringLiteral("未提供");
    auto result = QStringLiteral("未提供 · 未知");
    auto outcome = QStringLiteral("unknown");
    if (report.result_code) {
        const auto code = *report.result_code;
        result = QStringLiteral("%1 · %2").arg(code).arg(code == 0 ? QStringLiteral("成功") : QStringLiteral("失败"));
        outcome = code == 0 ? QStringLiteral("success") : QStringLiteral("failure");
    }
    return {{QStringLiteral("command"), command}, {QStringLiteral("result"), result},
            {QStringLiteral("outcome"), outcome}};
}

} // namespace

QVariantList ClientViewModel::sentryCommands() const
{
    QVariantList commands;
    for (const auto id : domain::sentryCommands) {
        const auto detail = Policy::switchesPosture(id)
            ? QStringLiteral("姿态切换冷却 %1 秒，剩余时间未知。").arg(Policy::postureCooldownSeconds)
            : QStringLiteral("操作本身的费用和条件需另核。");
        commands.append(QVariantMap{{QStringLiteral("label"), sentryCommandLabel(id)},
                                    {QStringLiteral("id"), id}, {QStringLiteral("detail"), detail}});
    }
    return commands;
}

QVariantMap ClientViewModel::sentryPostureChecks() const
{
    const auto policy = session_.sentryIntervention();
    if (!policy) {
        return {};
    }
    QVariantMap result;
    for (const auto id : domain::sentryCommands) {
        if (Policy::switchesPosture(id)) {
            const auto detail = postureComparison(policy->comparePosture(id));
            result.insert(QString::number(id), sentryCommandLabel(id) + QStringLiteral(" · ") + detail);
        }
    }
    return result;
}

void ClientViewModel::refreshSentryResultReading()
{
    QVariantMap next;
    if (commanderSeat() && session_.receivesSentryCtrlResult()) {
        const auto &results = session_.basicState().sentryResults;
        const auto issue = seatIdentityIssue();
        QVariantList items;
        for (auto it = results.history.crbegin(); it != results.history.crend(); ++it) {
            items.append(sentryResultItem(*it));
        }
        next = {{QStringLiteral("freshness"), issue.isEmpty() ? status(results.latest) : issue},
                {QStringLiteral("attention"), !issue.isEmpty()},
                {QStringLiteral("count"), QString::number(results.count)},
                {QStringLiteral("items"), items}};
    }
    if (next == sentryResultReading_) {
        return;
    }
    sentryResultReading_ = std::move(next);
    emit sentryResultReadingChanged();
}

} // namespace rm27::presentation
