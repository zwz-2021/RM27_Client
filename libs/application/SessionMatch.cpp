#include "ClientSession.h"

#include "SampleFreshness.h"
#include "domain/MatchClock.h"

namespace rm27::application {

void ClientSession::acceptGame(const domain::GameData &game, qint64 receivedAtMs, qint64 nowMs)
{
    // §2.2.3 局号从 1 开始。首次收到只建立基准，后续正局号变化（含回退）才换局。
    const bool knownRound = game.current_round.value_or(0) > 0;
    const bool roundChanged = knownRound && lastKnownRound_ && lastKnownRound_ != game.current_round;
    if (roundChanged) {
        clearPreviousRound();
    }
    if (knownRound) {
        lastKnownRound_ = game.current_round;
    }

    updateControlCountdown(game, roundChanged);
    auto &sample = basicState_.game;
    sample = {game, false, receivedAtMs};
    refreshAge(sample, nowMs, fastSampleMs);

    // 焦点检查可能重入。只对收到这条报文的连接更新机关阶段及事件诊断。
    const auto generation = dataGeneration_;
    heavyControlInput_.revalidate();
    if (generation != dataGeneration_) {
        return;
    }
    refreshRune(basicState_, nowMs);
    if (roundChanged) {
        clearEventDiagnostic();
    }
}

void ClientSession::updateControlCountdown(const domain::GameData &game, bool roundChanged)
{
    if (roundChanged) {
        inControlCountdown_ = false;
    }
    if (!game.current_stage || *game.current_stage > domain::finalStage) {
        return;
    }

    // 规则 §6.5。进入和离开五秒倒计时都作废试操作。换局已作废一次，无需再推进代次。
    const bool countdown = *game.current_stage == domain::countdownStage;
    if (!roundChanged && countdown != inControlCountdown_ && domain::isOperatorSeat(seat_, robotId_)) {
        ++draftGeneration_;
    }
    inControlCountdown_ = countdown;
}

void ClientSession::clearPreviousRound()
{
    // 同一编号也要等本局的等级。重装安装许可没有局号，须重新接收（§2.2.12）。
    staticFromCurrentRound_ = false;
    if (domain::isHeavySeat(seat_, robotId_)) {
        basicState_.robotModule.clear();
    }
    ++draftGeneration_;
    ++lifeGeneration_;
    heavyControlInput_.clear();
    basicState_.clearSeatReadings();
    basicState_.units.clear();
    basicState_.logistics.clear();
    basicState_.globalSpecialMechanism = {};
    basicState_.clearEvents();
    basicState_.robotInjury = {};
    basicState_.robotRespawn = {};
    observedDead_ = false;
}

} // namespace rm27::application
