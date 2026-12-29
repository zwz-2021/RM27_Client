#include "ClientSession.h"

#include "SampleFreshness.h"
#include "protocol/BasicCodec.h"

namespace rm27::application {

std::optional<unsigned> ClientSession::dartOpportunitiesGenerated() const
{
    if (!receivesDartStatus()) {
        return std::nullopt;
    }
    return domain::dartOpportunitiesGenerated(freshGameForIdentity());
}

domain::DartLimits ClientSession::dartLimits() const
{
    const auto nowMs = confirmedReadTimeMs();
    if (!nowMs || !receivesDartStatus()) {
        return {};
    }
    // §5.7.3 产生机会的时点取比赛时钟，闸门和目标只取同步报文，两者可能分别缺失。
    const auto *game = freshGame(basicState_, *nowMs);
    const auto *status = freshSample(basicState_.dartStatus, *nowMs, slowSampleMs);
    return domain::dartLimits(game, status);
}

domain::DartTargetChange ClientSession::dartTargetChange(std::uint32_t target) const
{
    const auto nowMs = confirmedReadTimeMs();
    if (!nowMs || !receivesDartStatus()) {
        return domain::DartTargetChange::Unknown;
    }
    const auto *status = freshSample(basicState_.dartStatus, *nowMs, slowSampleMs);
    return domain::dartTargetChange(status, target);
}

QString ClientSession::dartPrerequisiteError(domain::Operation action, quint64 generation) const
{
    using Action = domain::Operation;
    if (action != Action::DartTarget && action != Action::DartGate && action != Action::DartLaunch) {
        return QStringLiteral("请指定一项飞镖操作。");
    }
    const auto error = commandPrerequisiteError(action, generation);
    if (!error.isEmpty()) {
        return error;
    }
    // 选目标后闸门和发射仍应使用实收目标。三种请求共用主题，等待同一份周期状态时不并发。
    for (auto kind : {domain::Operation::DartTarget, domain::Operation::DartGate, domain::Operation::DartLaunch}) {
        const auto previous = commandStatus(kind);
        if (previous.delivery == CommandDelivery::Submitted || previous.observation == CommandObservation::Waiting) {
            return QStringLiteral("上一次飞镖操作还在等待反馈，请先核对。");
        }
    }
    return {};
}

QString ClientSession::selectDartTarget(quint64 generation, quint32 target)
{
    constexpr auto action = domain::Operation::DartTarget;
    const auto error = dartPrerequisiteError(action, generation);
    if (!error.isEmpty()) {
        return error;
    }
    using Change = domain::DartTargetChange;
    switch (dartTargetChange(target)) {
    case Change::BeforeOpening: break;
    case Change::Unchanged: return QStringLiteral("所选目标与实收目标一致。");
    case Change::Opening: return QStringLiteral("闸门开启中，不能改选。");
    case Change::OutpostHitRequired: return QStringLiteral("需核实本次开闸已命中前哨且尚未改选。");
    case Change::Locked: return QStringLiteral("当前开闸期间不能再改选。");
    case Change::Unknown: return QStringLiteral("请核对目标编号 1～5 并等待有效目标和闸门同步。");
    }

    return submitDartTarget(target);
}

QString ClientSession::retargetDartAfterHit(quint64 generation, const domain::DartRetargetOrder &order)
{
    const auto error = dartPrerequisiteError(domain::Operation::DartTarget, generation);
    if (!error.isEmpty()) {
        return error;
    }
    if (dartTargetChange(order.target) != domain::DartTargetChange::OutpostHitRequired) {
        return QStringLiteral("仅可从已开闸的前哨站改选至一个基地目标。");
    }
    const auto *game = freshGameForIdentity();
    const auto elapsed = domain::matchElapsedSeconds(game);
    if (!domain::plausibleDartOpening(order.fullyOpenedAtSeconds, elapsed)
        || !order.verifiedOutpostHit || !order.verifiedUnused) {
        return QStringLiteral("请核实本次完全开闸时刻、前哨命中和未改选记录。");
    }

    // 事件 9 不含开闸号。结果未知也不重复提交，下一次开启须晚于前一次提交且已产生第二次机会。
    if (lastDartRetargetSeconds_ && (*order.fullyOpenedAtSeconds <= *lastDartRetargetSeconds_
                                    || domain::dartOpportunitiesGenerated(game).value_or(0) < 2)) {
        return QStringLiteral("本次开闸已有改选请求，请核对正式结果。");
    }
    const auto submitted = submitDartTarget(order.target);
    if (submitted.isEmpty()) {
        lastDartRetargetSeconds_ = elapsed;
    }
    return submitted;
}

QString ClientSession::submitDartTarget(quint32 target)
{
    domain::DartCommand request;
    request.target_id = target;
    return submitCommand(domain::Operation::DartTarget, protocol::encodeDartCommand(request), target);
}

QString ClientSession::openDartGate(quint64 generation, const domain::DartGateOrder &order)
{
    constexpr auto action = domain::Operation::DartGate;
    const auto error = dartPrerequisiteError(action, generation);
    if (!error.isEmpty()) {
        return error;
    }
    const auto nowMs = confirmedReadTimeMs();
    const auto *status = nowMs ? freshSample(basicState_.dartStatus, *nowMs, slowSampleMs) : nullptr;
    using Block = domain::DartGateBlock;
    switch (domain::checkDartOpening(order, status, dartOpportunitiesGenerated())) {
    case Block::None: break;
    case Block::UnknownGate: return QStringLiteral("请等待有效的闸门状态。");
    case Block::NotClosed: return QStringLiteral("闸门已开启或开启中，不能重复开闸。");
    case Block::TargetChanged: return QStringLiteral("飞镖目标未知或已变化，请重新核对。");
    case Block::UnknownClock: return QStringLiteral("比赛时间未知，请等待同步。");
    case Block::NoGrant: return QStringLiteral("尚未产生开闸机会。");
    case Block::MissingBalance: return QStringLiteral("请从官方端核实当前实际剩余机会。");
    case Block::Exhausted: return QStringLiteral("开闸机会已用尽。");
    case Block::ExcessBalance: return QStringLiteral("剩余机会超过已经产生的次数，请核对。");
    case Block::CooldownUnverified: return QStringLiteral("请核实本次开闸不受冷却限制。");
    }

    // 仅设置开关。目标用于防止核对期间换靶，不借本项许可改写目标或确认发射。
    domain::DartCommand request;
    request.open = true;
    return submitCommand(action, protocol::encodeDartCommand(request), order.expectedTarget);
}

QString ClientSession::checkDartLaunch(quint64 generation, quint64 previousLaunchId,
                                       const domain::DartLaunchOrder &order) const
{
    constexpr auto action = domain::Operation::DartLaunch;
    const auto error = dartPrerequisiteError(action, generation);
    if (!error.isEmpty()) {
        return error;
    }
    if (commandStatus(action).requestId != previousLaunchId) {
        return QStringLiteral("发射确认已使用，请核对上次结果后重新操作。");
    }
    const auto nowMs = confirmedReadTimeMs();
    const auto *status = nowMs ? freshSample(basicState_.dartStatus, *nowMs, slowSampleMs) : nullptr;
    const auto elapsed = domain::matchElapsedSeconds(freshGameForIdentity());
    using Block = domain::DartLaunchBlock;
    switch (domain::checkDartLaunch(order, status, elapsed)) {
    case Block::None: break;
    case Block::Unconfirmed: return QStringLiteral("需要操作手明确确认本次发射。");
    case Block::NotOpen: return QStringLiteral("尚未确认闸门完全开启。");
    case Block::TargetChanged: return QStringLiteral("当前目标与核对值不符或已失效。");
    case Block::UnknownWindow: return QStringLiteral("请核对比赛时间和本次完全开启时刻。");
    case Block::Expired: return QStringLiteral("本次发射窗已结束。");
    case Block::Stock: return QStringLiteral("请核实剩余飞镖数量，本局最多 4 枚。");
    }

    return {};
}

QString ClientSession::confirmDartLaunch(quint64 generation, quint64 previousLaunchId,
                                         const domain::DartLaunchOrder &order)
{
    const auto error = checkDartLaunch(generation, previousLaunchId, order);
    if (!error.isEmpty()) {
        return error;
    }
    domain::DartCommand request;
    request.launch_confirm = true;
    return submitCommand(domain::Operation::DartLaunch, protocol::encodeDartCommand(request), order.expectedTarget);
}

void ClientSession::observeDartStatus(const domain::DartSelectTargetStatusSync &report, qint64 receivedAtMs)
{
    // §2.2.30 没有请求编号，只有后续实收目标相符才记作观察到，不能认定归属。
    if (domain::dartTarget(report.target_id)) {
        const auto detail = QStringLiteral("已同步飞镖目标 %1，归属待核。").arg(*report.target_id);
        observeCommand(domain::Operation::DartTarget, receivedAtMs, detail, *report.target_id);
        using Gate = domain::DartLimits::Gate;
        const auto gate = domain::dartGate(&report);
        if (gate == Gate::Opening || gate == Gate::Open) {
            const auto label = gate == Gate::Opening ? QStringLiteral("开启中") : QStringLiteral("已开启");
            const auto notice = QStringLiteral("观察到闸门%1，机会扣减和窗口须另核。").arg(label);
            observeCommand(domain::Operation::DartGate, receivedAtMs, notice, *report.target_id);
        }
    }
}

} // namespace rm27::application
