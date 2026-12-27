#pragma once

#include "BasicData.h"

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

} // namespace rm27::domain
