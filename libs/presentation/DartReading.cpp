#include "ClientViewModel.h"

#include "DecimalInput.h"
#include "DisplayText.h"
#include "domain/DartConditions.h"

#include <utility>

namespace rm27::presentation {

namespace {

using Limits = domain::DartLimits;

std::optional<std::int32_t> openingSeconds(const QString &input)
{
    const auto value = decimalInput(input);
    if (value && *value < domain::matchDurationSeconds) {
        return static_cast<std::int32_t>(*value);
    }
    return std::nullopt;
}

domain::DartLaunchOrder launchOrder(int target, const QString &openedAtSeconds,
                                    const QString &remainingDarts, bool confirmed)
{
    domain::DartLaunchOrder order;
    order.expectedTarget = static_cast<quint32>(target);
    order.fullyOpenedAtSeconds = openingSeconds(openedAtSeconds);
    order.verifiedRemainingDarts = decimalInput(remainingDarts);
    order.confirmed = confirmed;
    return order;
}

QString phaseNotice(Limits::Phase phase)
{
    using Phase = Limits::Phase;
    switch (phase) {
    case Phase::Unknown: return QStringLiteral("比赛条件未知。");
    case Phase::OutsideMatch: return QStringLiteral("非比赛阶段，不能开闸或发射。");
    case Phase::Paused: return QStringLiteral("比赛暂停，暂停操作。");
    case Phase::BeforeFirstGrant: return QStringLiteral("尚未产生首次开闸机会。");
    case Phase::GrantReached: return {};
    }
    Q_UNREACHABLE();
}

QString gateNotice(const Limits &limits)
{
    using Gate = Limits::Gate;
    switch (limits.gate) {
    case Gate::Closed: {
        // §5.7.3 已到产生机会的时间，也无法从本次关闸状态推定冷却起点。
        QString cooldown;
        if (limits.phase == Limits::Phase::GrantReached) {
            cooldown = QStringLiteral("实际可用次数未知，首次关闸后冷却 %1 秒，剩余未知。")
                           .arg(Limits::firstCloseCooldown);
        }
        return cooldown + QStringLiteral("闸门关闭，不能发射。");
    }
    case Gate::Opening: return QStringLiteral("闸门开启中，不能重复开闸，禁止发射。");
    case Gate::Open:
        return QStringLiteral("已开闸，不能重复开闸。完全开启后发射窗 %1 秒、检测窗 %2 秒，剩余时间未知。")
            .arg(Limits::launchWindow).arg(Limits::detectionWindow);
    case Gate::Unknown: return QStringLiteral("闸门状态未知，无法确认开闸和发射条件。");
    }
    Q_UNREACHABLE();
}

QString describeDartLimits(const Limits &limits)
{
    using Movement = Limits::Movement;
    const auto window = phaseNotice(limits.phase) + gateNotice(limits);
    switch (limits.movement) {
    case Movement::MustStop:
        return window + QStringLiteral("命中须等检测模块完成移动并静止。完成状态未知，请看裁判系统选手端。");
    case Movement::NotRequired:
        return window + QStringLiteral("当前目标无移动完成要求。");
    case Movement::UnknownTarget:
        return window + QStringLiteral("目标待确认，移动条件未知。");
    }
    return window;
}

QString hitNotice(const domain::DartHit &hit, domain::Team receiverTeam)
{
    const bool own = hit.team == receiverTeam;
    const auto team = hit.team == domain::Team::Red ? QStringLiteral("红方") : QStringLiteral("蓝方");
    auto text = QStringLiteral("最近命中 · %1（%2）命中%3")
        .arg(own ? QStringLiteral("己方") : QStringLiteral("对方"), team,
             dartTargetLabels().value(static_cast<int>(hit.target)));
    // 事件 9 不含开闸序号，不能据最近一次命中决定本次改选资格。
    if (own && hit.target == domain::DartHitTarget::Outpost) {
        text += QStringLiteral(" · 无法关联本次开闸，改选资格未知");
    }
    return text;
}

} // namespace

QStringList ClientViewModel::dartTargets() const
{
    return dartTargetLabels().mid(1);
}

QString ClientViewModel::dartNotices() const
{
    if (!commanderSeat() || !session_.receivesDartStatus() || !session_.draftGeneration()) {
        return {};
    }
    const auto receiver = domain::identifyRobot(static_cast<std::uint32_t>(session_.robotId()));
    if (!receiver) {
        return {};
    }
    const auto &state = session_.basicState();
    QStringList lines;
    if (const auto &hit = state.lastDartHit) {
        lines.append(hitNotice(*hit, receiver->team));
    }
    if (state.receivedOpponentDartGateOpened) {
        const auto other = receiver->team == domain::Team::Red ? QStringLiteral("蓝方") : QStringLiteral("红方");
        lines.append(QStringLiteral("曾收到对方（%1）开闸通知，当前门态以各自同步为准").arg(other));
    }
    return lines.join(QLatin1Char('\n'));
}

QString ClientViewModel::dartTargetAction(int target) const
{
    using Change = domain::DartTargetChange;
    switch (session_.dartTargetChange(target)) {
    case Change::BeforeOpening: return QStringLiteral("select");
    case Change::OutpostHitRequired:
        if (session_.dartLimits().phase == Limits::Phase::GrantReached) {
            return QStringLiteral("retarget");
        }
        return {};
    default: return {};
    }
}

QString ClientViewModel::retargetDartAfterHit(const QString &context, int target, const QString &openedAtSeconds,
                                             bool verifiedOutpostHit, bool verifiedUnused)
{
    domain::DartRetargetOrder order;
    order.target = static_cast<quint32>(target);
    order.fullyOpenedAtSeconds = openingSeconds(openedAtSeconds);
    order.verifiedOutpostHit = verifiedOutpostHit;
    order.verifiedUnused = verifiedUnused;
    return session_.retargetDartAfterHit(context.toULongLong(), order);
}

QString ClientViewModel::selectDartTarget(const QString &context, int target)
{
    return session_.selectDartTarget(context.toULongLong(), static_cast<quint32>(target));
}

QString ClientViewModel::openDartGate(const QString &context, int target, int remaining, bool cooldownClear)
{
    domain::DartGateOrder order;
    order.expectedTarget = static_cast<quint32>(target);
    if (remaining >= 0) {
        order.verifiedRemaining = static_cast<unsigned>(remaining);
    }
    order.verifiedCooldownClear = cooldownClear;
    return session_.openDartGate(context.toULongLong(), order);
}

QString ClientViewModel::reviewDartLaunch(int target, const QString &openedAtSeconds,
                                          const QString &remainingDarts) const
{
    // 试算若操作手此刻确认，时刻和数量能否通过。本方法没有提交路径。
    const auto previous = session_.commandStatus(domain::Operation::DartLaunch).requestId;
    return session_.checkDartLaunch(session_.draftGeneration(), previous,
                                    launchOrder(target, openedAtSeconds, remainingDarts, true));
}

QString ClientViewModel::confirmDartLaunch(const QString &context, const QString &previousId, int target,
                                          const QString &openedAtSeconds, const QString &remainingDarts,
                                          bool confirmed)
{
    bool ok = false;
    const auto previous = previousId.toULongLong(&ok);
    if (!ok || previousId != QString::number(previous)) {
        return QStringLiteral("请重新核对前次发射结果。");
    }
    return session_.confirmDartLaunch(context.toULongLong(), previous,
                                      launchOrder(target, openedAtSeconds, remainingDarts, confirmed));
}

QString ClientViewModel::checkDartTarget(int target) const
{
    using Change = domain::DartTargetChange;
    switch (session_.dartTargetChange(target)) {
    case Change::Unchanged: return QStringLiteral("与当前目标相同，无需改选。");
    case Change::BeforeOpening: return QStringLiteral("闸门关闭。规则允许在开闸前选定目标，剩余机会未知。");
    case Change::Opening: return QStringLiteral("闸门开启中，开闸前的选择时段已过。");
    case Change::OutpostHitRequired:
        return QStringLiteral("本次开闸须已命中前哨站且尚未改选，限改一次。当前资格未知。");
    case Change::Locked: return QStringLiteral("闸门已开启且当前为基地目标，本次不能改选。");
    case Change::Unknown: break;
    }
    return QStringLiteral("缺少有效的目标或闸门状态，改选条件未知。");
}

void ClientViewModel::refreshDartReading()
{
    const auto rules = session_.dartLimits();
    const auto limits = commanderSeat() ? describeDartLimits(rules) : QString{};
    if (limits != dartLimitsText_) {
        dartLimitsText_ = limits;
        emit dartLimitsChanged();
    }

    QVariantMap next;
    if (commanderSeat() && session_.receivesDartStatus()) {
        static const QStringList gates{QStringLiteral("关闭"), QStringLiteral("开启中"), QStringLiteral("已开启")};
        const auto &sample = session_.basicState().dartStatus;
        const auto generated = session_.dartOpportunitiesGenerated();
        const auto issue = seatIdentityIssue();
        const auto *raw = issue.isEmpty() ? fresh(sample) : nullptr;
        const auto count = generated ? QStringLiteral("累计产生 %1 次").arg(*generated)
                                     : QStringLiteral("累计产生未知");
        next = {
            {QStringLiteral("freshness"), issue.isEmpty() ? status(sample) : issue},
            {QStringLiteral("attention"), !issue.isEmpty() || sample.stale},
            {QStringLiteral("target"), raw ? reportedName(raw->target_id, dartTargetLabels()) : missing},
            {QStringLiteral("gate"), raw ? reportedName(raw->open, gates) : missing},
            {QStringLiteral("generated"), count},
            {QStringLiteral("reviewLaunch"), rules.phase == Limits::Phase::GrantReached
                                               && rules.gate == Limits::Gate::Open},
            {QStringLiteral("reviewOpening"), rules.phase == Limits::Phase::GrantReached
                                                && rules.gate == Limits::Gate::Closed}
        };
        if (raw && domain::dartTarget(raw->target_id)) {
            next.insert(QStringLiteral("targetId"), *raw->target_id);
        }
        if (raw && domain::dartGate(raw) != Limits::Gate::Unknown) {
            next.insert(QStringLiteral("gateCode"), *raw->open);
        }
        if (generated) {
            next.insert(QStringLiteral("generatedCount"), *generated);
        }
    }
    if (next != dartReading_) {
        dartReading_ = std::move(next);
        emit dartReadingChanged();
    }
}

} // namespace rm27::presentation
