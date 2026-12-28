#include "ClientSession.h"

#include "SampleFreshness.h"

#include <cmath>

namespace rm27::application {

bool ClientSession::dispatchSeatMessage(const domain::BasicMessage &message, const Reception &reception)
{
    // 这组 1 Hz 同步不含目标编号。以匹配的静态身份和席位判断归属，空包也整条替换。
    const auto replace = [&](auto &sample, const auto &report, bool applicable) {
        if (!reception.identityReady || !applicable) {
            return false;
        }
        sample = {report, reception.expired(slowSampleMs), reception.receivedAtMs};
        return true;
    };

    bool changed = false;
    if (const auto *core = std::get_if<domain::TechCoreMotionStateSync>(&message)) {
        changed = replace(basicState_.techCoreMotionState, *core, receivesTechCoreMotionState());
        if (changed && !basicState_.techCoreMotionState.stale) {
            observeAssemblyCore(*core, reception.receivedAtMs);
        }
    } else if (const auto *selection = std::get_if<domain::RobotPerformanceSelectionSync>(&message)) {
        changed = replace(basicState_.performanceSelection, *selection, receivesPerformanceSelection());
        if (changed) {
            const auto *game = freshGame(basicState_, reception.nowMs);
            basicState_.performanceSelectionRound = game ? game->current_round : std::nullopt;
            observeSentryMode(reception.receivedAtMs);
        }
    } else if (const auto *posture = std::get_if<domain::SentryStatusSync>(&message)) {
        changed = replace(basicState_.sentryStatus, *posture, receivesSentryStatus());
    } else if (const auto *dart = std::get_if<domain::DartSelectTargetStatusSync>(&message)) {
        changed = replace(basicState_.dartStatus, *dart, receivesDartStatus());
        if (changed && !basicState_.dartStatus.stale) {
            observeDartStatus(*dart, reception.receivedAtMs);
        }
    } else if (const auto *rune = std::get_if<domain::RuneStatusSync>(&message)) {
        changed = acceptRune(*rune, reception);
    } else if (const auto *result = std::get_if<domain::SentryCtrlResult>(&message)) {
        // §2.2.32 是触发反馈，逐条留存。它不刷新姿态，也不能证明是本机发起的操作。
        if (reception.identityReady && receivesSentryCtrlResult()) {
            basicState_.sentryResults.append(*result, reception.receivedAtMs);
            observeSentryResult(*result, reception.receivedAtMs);
            changed = true;
        }
    } else {
        return false;
    }
    finishReading(reception, changed);
    return true;
}

bool ClientSession::acceptRune(const domain::RuneStatusSync &report, const Reception &reception)
{
    if (!reception.identityReady || !receivesRuneStatus()) {
        return false;
    }
    if (report.average_rings && !std::isfinite(*report.average_rings)) {
        setDiagnostic(QStringLiteral("已丢弃 RuneStatusSync 坏包，平均环数必须为有限数值。"));
        return false;
    }

    // 旧读数已在本次分发前刷新时效，只有仍然有效的阶段才能延续。
    auto &rune = basicState_.rune;
    const auto *previous = rune.value && !rune.stale ? &*rune.value : nullptr;
    const bool stale = reception.expired(slowSampleMs);
    const auto *game = stale ? nullptr : freshGame(basicState_, reception.nowMs);
    rune = {domain::RuneReading{report, game, previous}, stale, reception.receivedAtMs};
    return true;
}

} // namespace rm27::application
