#pragma once

#include "MatchClock.h"

namespace rm27::domain {

enum class DartTargetChange {
    Unknown, Unchanged, BeforeOpening, Opening, OutpostHitRequired, Locked
};

// Rules §5.7.3 and communication §2.2.30. No hit event carries the ID of
// the opening. A last known hit cannot establish the one allowed change.
inline DartTargetChange dartTargetChange(const DartSelectTargetStatusSync *freshStatus, std::uint32_t target)
{
    using Change = DartTargetChange;
    if (!freshStatus || target < 1 || target > 5) return Change::Unknown;
    const auto current = freshStatus->target_id;
    if (!current || *current < 1 || *current > 5) return Change::Unknown;
    if (*current == target) return Change::Unchanged;
    if (!freshStatus->open) return Change::Unknown;
    switch (*freshStatus->open) {
    case 0: return Change::BeforeOpening;
    case 1: return Change::Opening;
    case 2: return *current == 1 ? Change::OutpostHitRequired : Change::Locked;
    default: return Change::Unknown;
    }
}

// The clock can rule out an opening. It cannot prove an opportunity
// remains. A 1 Hz gate sample cannot start a cooldown or a launch timer.
struct DartLimits {
    enum class Phase { Unknown, OutsideMatch, Paused, BeforeFirstGrant, GrantReached };
    enum class Gate { Unknown, Closed, Opening, Open };
    Phase phase = Phase::Unknown;
    Gate gate = Gate::Unknown;
    // §5.7.3: only the official player terminal reports completion.
    enum class Movement { UnknownTarget, NotRequired, MustStop };
    Movement movement = Movement::UnknownTarget;
    static constexpr unsigned firstCloseCooldown = 15;
    static constexpr unsigned launchWindow = 30;
    static constexpr unsigned detectionWindow = 40;
};

inline DartLimits dartLimits(const GameData *game, const DartSelectTargetStatusSync *status)
{
    using Phase = DartLimits::Phase;
    using Gate = DartLimits::Gate;
    DartLimits limits;
    // A fully open gate does not imply that the detector has stopped.
    if (status && status->target_id) {
        switch (*status->target_id) {
        case 1: case 2: limits.movement = DartLimits::Movement::NotRequired; break;
        case 3: case 4: case 5: limits.movement = DartLimits::Movement::MustStop; break;
        }
    }
    if (status && status->open) {
        switch (*status->open) {
        case 0: limits.gate = Gate::Closed; break;
        case 1: limits.gate = Gate::Opening; break;
        case 2: limits.gate = Gate::Open; break;
        }
    }
    if (!game || !game->current_stage || *game->current_stage > 5) return limits;
    if (*game->current_stage != 4) limits.phase = Phase::OutsideMatch;
    else if (game->is_paused == true) limits.phase = Phase::Paused;
    else if (game->is_paused == false && game->current_round.value_or(0)) {
        if (const auto count = dartOpportunitiesGenerated(game))
            limits.phase = *count ? Phase::GrantReached : Phase::BeforeFirstGrant;
    }
    return limits;
}

} // namespace rm27::domain
