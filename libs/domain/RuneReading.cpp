#include "RuneReading.h"
#include "MatchClock.h"

#include <cmath>

namespace rm27::domain {
namespace {

constexpr int largeStartSeconds = 3 * secondsPerMinute;
constexpr int activationTimeoutSeconds = 20;
constexpr float minimumRings = 1.0f;
constexpr float maximumRings = 10.0f;

RunePhase phaseAt(const GameData *game)
{
    if (!game || !game->current_stage || *game->current_stage > finalStage) {
        return RunePhase::Unknown;
    }
    if (*game->current_stage != competitionStage) {
        return RunePhase::OutsideMatch;
    }
    const auto elapsedSeconds = matchElapsedSeconds(game);
    if (!elapsedSeconds) {
        return RunePhase::Unknown;
    }
    return *elapsedSeconds < largeStartSeconds ? RunePhase::Small : RunePhase::Large;
}

bool inMatch(RunePhase phase)
{
    return phase == RunePhase::Small || phase == RunePhase::Large;
}

RuneArms classifyArms(const RuneStatusSync &raw, RunePhase phase)
{
    if (!raw.activated_arms) {
        return RuneArms::Missing;
    }
    // 过程允许零臂。小机关每组一臂，阶段未明时仅检查两种机关的共同上限。
    const auto limit = phase == RunePhase::Small
        ? LargeRuneResult::armGroups : LargeRuneResult::maxActivatedArms;
    return *raw.activated_arms <= limit ? RuneArms::InRange : RuneArms::OutOfRange;
}

} // namespace

RuneReading::RuneReading(const RuneStatusSync &raw, const GameData *game, const RuneReading *previous)
    : raw_(raw), phase_(phaseAt(game)), arms_(classifyArms(raw, phase_))
{
    if (!inMatch(phase_)) {
        return;
    }

    const bool continuous = previous && previous->continues(*game);
    if (continuous) {
        round_ = previous->round_;
    }
    rememberClock(*game);

    if (phase_ == RunePhase::Large && status() == RuneStatus::Activating) {
        // §5.6.3 开始激活后 20 秒超时。交界期若无法排除小机关延续，就保留大小待定。
        const bool newAttempt = continuous && previous->status() == RuneStatus::Inactive;
        const bool knownLarge = continuous && previous->largeConfirmed_;
        largeConfirmed_ = lastElapsedSeconds_ >= largeStartSeconds + activationTimeoutSeconds
            || newAttempt || knownLarge;
    }
}

void RuneReading::rememberClock(const GameData &game)
{
    // 只在比赛时钟有效时调用。局号缺失或为零时保留已有局号，用于识别下次换局。
    lastElapsedSeconds_ = *game.stage_elapsed_sec;
    if (game.current_round.value_or(0) > 0) {
        round_ = game.current_round;
    }
}

bool RuneReading::continues(const GameData &game) const
{
    // 直接传入的非法浮点数同样不能作为跨包依据。
    if (raw_.average_rings && !std::isfinite(*raw_.average_rings)) {
        return false;
    }
    if (phaseAt(&game) != phase_ || !game.stage_elapsed_sec || *game.stage_elapsed_sec < lastElapsedSeconds_) {
        return false;
    }
    return !round_ || game.current_round.value_or(0) == 0 || game.current_round == round_;
}

void RuneReading::observeGame(const GameData *game)
{
    if (!inMatch(phase_)) {
        return;
    }
    if (!game || !continues(*game)) {
        phase_ = RunePhase::Invalidated;
        return;
    }
    rememberClock(*game);
}

RuneStatus RuneReading::status() const
{
    if (!raw_.rune_status) {
        return RuneStatus::Missing;
    }
    switch (*raw_.rune_status) {
    case 1: return RuneStatus::Inactive;
    case 2: return RuneStatus::Activating;
    case 3: return RuneStatus::Activated;
    default: return RuneStatus::Unknown;
    }
}

std::optional<RuneSize> RuneReading::activatingSize() const
{
    if (status() != RuneStatus::Activating) {
        return std::nullopt;
    }
    if (phase_ == RunePhase::Small) {
        return RuneSize::Small;
    }
    if (phase_ == RunePhase::Large && largeConfirmed_) {
        return RuneSize::Large;
    }
    return std::nullopt;
}

RuneAverage RuneReading::averageState() const
{
    if (!raw_.average_rings) {
        return RuneAverage::Missing;
    }
    const auto rings = *raw_.average_rings;
    if (!std::isfinite(rings)) {
        return RuneAverage::OutOfRange;
    }
    const auto state = status();
    const auto size = activatingSize();
    if (state == RuneStatus::Inactive || state == RuneStatus::Activated || size == RuneSize::Small) {
        return rings == 0.0f ? RuneAverage::NotApplicable : RuneAverage::Unexpected;
    }
    if (!size) {
        return RuneAverage::Unconfirmed;
    }
    if (rings == 0.0f) {
        return RuneAverage::Zero;
    }
    return rings >= minimumRings && rings <= maximumRings ? RuneAverage::Valid : RuneAverage::OutOfRange;
}

std::optional<float> RuneReading::validAverage() const
{
    return averageState() == RuneAverage::Valid ? raw_.average_rings : std::nullopt;
}

} // namespace rm27::domain
