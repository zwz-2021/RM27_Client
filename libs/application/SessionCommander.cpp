#include "ClientSession.h"

#include "SampleFreshness.h"

namespace rm27::application {

domain::SentrySelectionWindow ClientSession::sentrySelectionWindow() const
{
    if (!domain::isCommanderSeat(seat_, robotId_)) {
        return domain::SentrySelectionWindow::Unknown;
    }
    return domain::sentrySelectionWindow(freshGameForIdentity());
}

std::optional<domain::SentryIntervention> ClientSession::sentryIntervention() const
{
    const auto nowMs = confirmedReadTimeMs();
    if (!nowMs || !domain::isCommanderSeat(seat_, robotId_)) {
        return std::nullopt;
    }

    // 姿态、弹量和金币独立同步，任一缺项不抹掉其他已知条件。
    domain::SentryIntervention intervention;
    if (const auto *posture = freshSample(basicState_.sentryStatus, *nowMs, slowSampleMs)) {
        intervention.postureReport = *posture;
    }
    const auto &units = basicState_.units;
    if (const auto *report = freshSample(units, *nowMs, slowSampleMs)) {
        intervention.stock = domain::SentryIntervention::Stock::fromReport(*report);
    } else {
        intervention.stockStale = units.value.has_value();
    }
    if (const auto *logistics = freshSample(basicState_.logistics, *nowMs, slowSampleMs)) {
        intervention.balance = logistics->remaining_economy;
    }

    const auto *game = freshGame(basicState_, *nowMs);
    intervention.supplyIfUnclaimed = domain::sentrySupplyIfUnclaimed(game);
    if (game && game->current_stage == domain::competitionStage) {
        intervention.heal.remainingSeconds = game->stage_countdown_sec;
    }
    return intervention;
}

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

} // namespace rm27::application
