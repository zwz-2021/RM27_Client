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

    updateDraftWindow(game, roundChanged);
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

void ClientSession::updateDraftWindow(const domain::GameData &game, bool roundChanged)
{
    if (roundChanged) {
        inControlCountdown_ = false;
    }
    // §6.5 进出五秒倒计时都作废试操作。未知阶段不能推断为退出倒计时。
    const bool before = inControlCountdown_;
    if (game.current_stage && *game.current_stage <= domain::finalStage) {
        inControlCountdown_ = *game.current_stage == domain::countdownStage;
    }

    // 暂停、恢复或暂停位缺失时，先前的核对不能沿用。已提交回执按原局次保留。
    const auto &previous = basicState_.game.value;
    const bool pauseChanged = previous && previous->is_paused != game.is_paused;
    if (!roundChanged && (pauseChanged || before != inControlCountdown_)
        && domain::isOperatorSeat(seat_, robotId_)) {
        draftGeneration_ = nextLocalId();
    }
}

void ClientSession::clearPreviousRound()
{
    // 同一编号也要等本局的等级。重装安装许可没有局号，须重新接收（§2.2.12）。
    staticFromCurrentRound_ = false;
    if (domain::isHeavySeat(seat_, robotId_)) {
        basicState_.robotModule.clear();
    }
    draftGeneration_ = nextLocalId();
    ++lifeGeneration_;
    clearAttributedReadings();
}

} // namespace rm27::application
