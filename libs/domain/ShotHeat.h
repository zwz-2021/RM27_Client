#pragma once

#include <cstdint>

namespace rm27::domain {

// Rule §5.1.3. Only compare the two measured values. This is not the lock
// state. In particular a decrease below Q0 is not evidence of an unlock.
struct ShotHeat {
    float current;
    std::uint32_t limit;

    enum class Relation { Unknown, Zero, PositiveWithinLimit, AboveLimit };

    Relation relation() const
    {
        if (!limit || current < 0) return Relation::Unknown;
        if (current == 0) return Relation::Zero;
        // A float cannot represent every uint32_t limit. Widen both first.
        return static_cast<double>(current) > static_cast<double>(limit)
            ? Relation::AboveLimit : Relation::PositiveWithinLimit;
    }
};

} // namespace rm27::domain
