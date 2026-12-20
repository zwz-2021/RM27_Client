#include "RuneReading.h"

#include <cmath>

namespace rm27::domain {
namespace {

constexpr int largeBegins = 3 * 60;
constexpr int activationLimit = 20;
constexpr int matchDuration = 7 * 60;

RunePhase phaseAt(const GameData *game)
{
    if (!game || !game->current_stage || *game->current_stage > 5) return RunePhase::Unknown;
    if (*game->current_stage != 4) return RunePhase::OutsideMatch;
    // §2.2.3: the two clocks are independent. Only the reported elapsed
    // seconds describe the phase. A pause does not change that reading.
    const auto elapsed = game->stage_elapsed_sec;
    if (!elapsed || *elapsed < 0 || *elapsed >= matchDuration) return RunePhase::Unknown;
    return *elapsed < largeBegins ? RunePhase::Small : RunePhase::Large;
}

} // namespace

RuneReading::RuneReading(const RuneStatusSync &raw, const GameData *game, const RuneReading *previous)
    : raw_(raw), phase_(phaseAt(game))
{
    // Count the progress as reported. The minimum of five in table 5-23
    // only applies to successful results (Event 3), not to this stream.
    if (raw_.activated_arms) {
        const auto limit = phase_ == RunePhase::Small ? 5u : 10u;
        arms_ = *raw_.activated_arms <= limit ? RuneArms::InRange : RuneArms::OutOfRange;
    }
    if (phase_ != RunePhase::Small && phase_ != RunePhase::Large) return;
    // A partial GameStatus must not erase a known round while carrying
    // evidence forward. Keep it only as a guard against a future mismatch.
    const bool continuous = previous && previous->continues(*game);
    if (game->current_round.value_or(0) > 0) round_ = game->current_round;
    else if (continuous) round_ = previous->round_;
    lastElapsed_ = *game->stage_elapsed_sec;
    if (phase_ != RunePhase::Large || status() != RuneStatus::Activating) return;

    // §5.6.3 grants a large-rune opportunity at 180 s. A small activation
    // already in progress has a 20 s limit. Until it cannot still be active,
    // require evidence that the current attempt started in the large phase.
    largeConfirmed_ = lastElapsed_ >= largeBegins + activationLimit
        || (continuous && (previous->status() == RuneStatus::Inactive || previous->largeConfirmed_));
}

bool RuneReading::continues(const GameData &game) const
{
    // A direct source can bypass the protocol decoder. Do not carry proof
    // from a sample that the decoder would have rejected.
    if (raw_.average_rings && !std::isfinite(*raw_.average_rings)) return false;
    return phaseAt(&game) == phase_ && game.stage_elapsed_sec && *game.stage_elapsed_sec >= lastElapsed_
        && (!round_ || game.current_round.value_or(0) == 0 || game.current_round == round_);
}

void RuneReading::observeGame(const GameData *game)
{
    if (phase_ != RunePhase::Small && phase_ != RunePhase::Large) return;
    if (!game || !continues(*game)) {
        phase_ = RunePhase::Invalidated;
        return;
    }
    lastElapsed_ = *game->stage_elapsed_sec;
    if (game->current_round.value_or(0) > 0) round_ = game->current_round;
}

RuneStatus RuneReading::status() const
{
    if (!raw_.rune_status) return RuneStatus::Missing;
    switch (*raw_.rune_status) {
    case 1: return RuneStatus::Inactive;
    case 2: return RuneStatus::Activating;
    case 3: return RuneStatus::Activated;
    default: return RuneStatus::Unknown;
    }
}

std::optional<RuneSize> RuneReading::activatingSize() const
{
    if (status() != RuneStatus::Activating) return std::nullopt;
    if (phase_ == RunePhase::Small) return RuneSize::Small;
    if (phase_ == RunePhase::Large && largeConfirmed_) return RuneSize::Large;
    return std::nullopt;
}

RuneAverage RuneReading::averageState() const
{
    if (!raw_.average_rings) return RuneAverage::Missing;
    const auto value = *raw_.average_rings;
    if (!std::isfinite(value)) return RuneAverage::OutOfRange;
    const auto size = activatingSize();
    if (status() == RuneStatus::Inactive || status() == RuneStatus::Activated || size == RuneSize::Small)
        return value == 0.f ? RuneAverage::NotApplicable : RuneAverage::Unexpected;
    if (!size) return RuneAverage::Unconfirmed;
    if (value == 0.f) return RuneAverage::Zero;
    return value >= 1.f && value <= 10.f ? RuneAverage::Valid : RuneAverage::OutOfRange;
}

std::optional<float> RuneReading::validAverage() const
{
    return averageState() == RuneAverage::Valid ? raw_.average_rings : std::nullopt;
}

} // namespace rm27::domain
