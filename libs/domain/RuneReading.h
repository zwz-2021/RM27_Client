#pragma once

#include "BasicData.h"

namespace rm27::domain {

enum class RuneStatus { Missing, Inactive, Activating, Activated, Unknown };
enum class RunePhase { Unknown, OutsideMatch, Small, Large, Invalidated };
enum class RuneArms { Missing, InRange, OutOfRange };
enum class RuneAverage { Missing, NotApplicable, Unexpected, Unconfirmed, Zero, OutOfRange, Valid };

// §2.2.27 has no size, round or timestamp. Only pass a fresh GameStatus
// available at receipt, and a fresh previous reading from the same identity
// and round. A null pointer denotes missing or stale context.
class RuneReading {
public:
    RuneReading(const RuneStatusSync &raw, const GameData *game, const RuneReading *previous = nullptr);

    const RuneStatusSync &raw() const { return raw_; }
    RuneStatus status() const;
    RunePhase phase() const { return phase_; }
    std::optional<RuneSize> activatingSize() const;
    RuneArms armsState() const { return arms_; }
    RuneAverage averageState() const;
    std::optional<float> validAverage() const;

    // Later clocks may invalidate applicability, never create evidence for an old sample.
    void observeGame(const GameData *game);

private:
    bool continues(const GameData &game) const;

    RuneStatusSync raw_;
    RunePhase phase_;
    std::optional<std::uint32_t> round_;
    std::int32_t lastElapsed_ = 0;
    bool largeConfirmed_ = false;
    RuneArms arms_ = RuneArms::Missing;
};

} // namespace rm27::domain
