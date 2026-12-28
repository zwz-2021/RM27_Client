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

    domain::DartCommand request;
    request.target_id = target;
    return submitCommand(action, protocol::encodeDartCommand(request), target);
}

void ClientSession::observeDartStatus(const domain::DartSelectTargetStatusSync &report, qint64 receivedAtMs)
{
    // §2.2.30 没有请求编号，只有后续实收目标相符才记作观察到，不能认定归属。
    if (domain::dartTarget(report.target_id)) {
        const auto detail = QStringLiteral("已同步飞镖目标 %1，归属待核。").arg(*report.target_id);
        observeCommand(domain::Operation::DartTarget, receivedAtMs, detail, *report.target_id);
    }
}

} // namespace rm27::application
