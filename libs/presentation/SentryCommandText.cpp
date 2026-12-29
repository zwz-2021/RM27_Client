#include "ClientViewModel.h"

#include "DecimalInput.h"
#include "DisplayText.h"
#include "SentryModeText.h"
#include "domain/SentryIntervention.h"

#include <QRegularExpression>
#include <utility>

namespace rm27::presentation {

namespace {

namespace command = domain::sentryCommand;
using Policy = domain::SentryIntervention;

domain::SentryOrder sentryOrder(int commandId, const QString &verifiedMode, bool conditionsChecked)
{
    domain::SentryOrder order;
    order.commandId = static_cast<std::uint32_t>(commandId);
    order.externalConditionsChecked = conditionsChecked;
    order.verifiedMode = parseSentryMode(verifiedMode);
    return order;
}

QString readBaseCoins(domain::SentryOrder &order, const QString &baseCoins)
{
    if (!baseCoins.isEmpty()) {
        static const QRegularExpression digits(QStringLiteral("^[0-9]+$"));
        bool ok = false;
        const auto amount = baseCoins.toUInt(&ok);
        if (!ok || !digits.match(baseCoins).hasMatch()) {
            return QStringLiteral("请输入核对后的实际原价，单位为整金币。");
        }
        order.verifiedBaseCoins = amount;
    }
    return {};
}

std::optional<domain::SentryTiming> parseTiming(const QString &postureMs, const QString &poweredMs,
                                                const QString &sinceSwitchMs)
{
    domain::SentryTiming result{decimalInput(postureMs), decimalInput(poweredMs), decimalInput(sinceSwitchMs)};
    if ((!result.postureMs && !postureMs.trimmed().isEmpty())
        || (!result.poweredMs && !poweredMs.trimmed().isEmpty())
        || (!result.sinceSwitchMs && !sinceSwitchMs.trimmed().isEmpty()) || !result.valid()) {
        return std::nullopt;
    }
    return result;
}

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

QVariantMap ClientViewModel::reviewSentryMode(const QString &mode) const
{
    const auto selection = parseSentryMode(mode);
    const auto generation = session_.draftGeneration();
    const auto previous = session_.commandStatus(domain::Operation::SentryMode).requestId;
    const auto error = session_.checkSentryMode(generation, previous, selection);
    if (!error.isEmpty()) {
        return {{QStringLiteral("error"), error}};
    }
    return {
        {QStringLiteral("context"), QString::number(generation)},
        {QStringLiteral("previousId"), QString::number(previous)},
        {QStringLiteral("mode"), mode},
        {QStringLiteral("label"), sentryModeLabel(selection)}
    };
}

QString ClientViewModel::selectSentryMode(const QString &context, const QString &previousId, const QString &mode)
{
    const auto generation = context.toULongLong();
    const auto previous = previousId.toULongLong();
    if (!generation || context != QString::number(generation) || previousId != QString::number(previous)) {
        return QStringLiteral("请在当前指挥席重新核对控制方式。");
    }
    return session_.selectSentryMode(generation, previous, parseSentryMode(mode));
}

QVariantList ClientViewModel::sentryCommands() const
{
    QVariantList commands;
    for (const auto id : domain::sentryCommands) {
        const auto detail = Policy::switchesPosture(id)
            ? QStringLiteral("姿态切换冷却 %1 秒，实际生效时间须另核。").arg(Policy::postureCooldownSeconds)
            : QStringLiteral("操作本身的费用和条件需另核。");
        const auto ammo = Policy::minimumAmmo(id);
        QVariantMap row{{QStringLiteral("label"), sentryCommandLabel(id)},
                        {QStringLiteral("name"), commandName(id)},
                        {QStringLiteral("id"), id}, {QStringLiteral("detail"), detail},
                        {QStringLiteral("posture"), Policy::switchesPosture(id)},
                        {QStringLiteral("poweredPosture"), Policy::requestsPoweredPosture(id)},
                        {QStringLiteral("respawn"), Policy::requestsRespawn(id)},
                        {QStringLiteral("needsCost"), ammo.has_value() || id == command::paidRespawn}};
        // 指令中没有发数。这里的最小档只给操作手作参考，不能自动填到实际原价。
        if (ammo) {
            row.insert(QStringLiteral("minimumRounds"), ammo->rounds);
            row.insert(QStringLiteral("minimumCoins"), ammo->cost.base);
        }
        if (id == command::remoteAmmo) {
            row.insert(QStringLiteral("delaySeconds"), domain::RemoteAmmo::delaySeconds);
        }
        commands.append(row);
    }
    return commands;
}

QVariantMap ClientViewModel::reviewSentryTiming(int commandId, const QString &postureMs,
                                                const QString &poweredMs, const QString &sinceSwitchMs) const
{
    if (!commanderSeat() || !session_.draftGeneration() || !Policy::switchesPosture(commandId)) {
        return {{QStringLiteral("error"), QStringLiteral("请在指挥席选择一项姿态切换指令。")}};
    }
    const auto times = parseTiming(postureMs, poweredMs, sinceSwitchMs);
    if (!times) {
        return {{QStringLiteral("error"), QStringLiteral("只填本局已核实的非负整数毫秒，未知项留空。")}};
    }

    QVariantMap reading;
    QStringList text;
    if (const auto weakened = times->overWeakeningThreshold()) {
        reading.insert(QStringLiteral("overThreshold"), *weakened);
        text.append(*weakened ? QStringLiteral("超过弱化阈值") : QStringLiteral("未超过弱化阈值"));
    }
    if (const auto left = times->poweredRemainingMs()) {
        reading.insert(QStringLiteral("poweredRemainingMs"), *left);
        text.append(QStringLiteral("该姿态强化余 %1 毫秒").arg(*left));
    }
    if (const auto wait = times->cooldownRemainingMs()) {
        reading.insert(QStringLiteral("cooldownRemainingMs"), *wait);
        text.append(QStringLiteral("切换冷却余 %1 毫秒").arg(*wait));
    }
    reading.insert(QStringLiteral("blocked"), Policy::timingBlock(commandId, *times) != domain::SentryBlock::None);
    reading.insert(QStringLiteral("text"), text.join(QStringLiteral("，")));
    return reading;
}

QString ClientViewModel::sendSentryPosture(const QString &context, int commandId, const QString &verifiedMode,
                                          bool conditionsChecked, const QString &postureMs,
                                          const QString &poweredMs, const QString &sinceSwitchMs)
{
    const auto timing = parseTiming(postureMs, poweredMs, sinceSwitchMs);
    if (!timing || !Policy::switchesPosture(commandId)) {
        return QStringLiteral("请核对目标姿态和已填时长。");
    }
    auto order = sentryOrder(commandId, verifiedMode, conditionsChecked);
    order.timing = *timing;
    return session_.sendSentryControl(context.toULongLong(), order);
}

QVariantMap ClientViewModel::reviewSentryControl(int commandId, const QString &verifiedMode,
                                                 const QString &baseCoins) const
{
    const auto generation = session_.draftGeneration();
    const auto policy = session_.sentryIntervention();
    if (!generation || !policy) {
        return {{QStringLiteral("error"), QStringLiteral("请等待当前指挥席身份。")}};
    }

    // 这里只试算现场条件满足时的开销。是否已在官方侧核实，仍由确认入口单独传入。
    auto order = sentryOrder(commandId, verifiedMode, true);
    const auto inputError = readBaseCoins(order, baseCoins);
    if (!inputError.isEmpty()) {
        return {{QStringLiteral("error"), inputError}};
    }
    const auto previous = session_.commandStatus(domain::Operation::SentryControl, order.commandId);
    QVariantMap quote{
        {QStringLiteral("context"), QString::number(generation)},
        {QStringLiteral("previousId"), QString::number(previous.requestId)},
        {QStringLiteral("error"), session_.checkSentryControl(generation, order)}
    };
    if (policy->balance) {
        quote.insert(QStringLiteral("balance"), *policy->balance);
    }
    const auto base = policy->interventionBaseCost(order);
    const auto extra = Policy::surcharge(order.verifiedMode);
    if (base) {
        quote.insert(QStringLiteral("baseCoins"), *base);
    }
    if (extra) {
        quote.insert(QStringLiteral("surchargeCoins"), *extra);
    }
    if (base && extra) {
        quote.insert(QStringLiteral("totalCoins"), static_cast<qulonglong>(*base) + *extra);
    }
    return quote;
}

QString ClientViewModel::sendSentryControl(const QString &context, int commandId, const QString &verifiedMode,
                                           const QString &baseCoins, bool conditionsChecked)
{
    auto order = sentryOrder(commandId, verifiedMode, conditionsChecked);
    if (const auto error = readBaseCoins(order, baseCoins); !error.isEmpty()) {
        return error;
    }
    return session_.sendSentryControl(context.toULongLong(), order);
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
