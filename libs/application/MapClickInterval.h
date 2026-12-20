#pragma once

#include <chrono>
#include <optional>

namespace rm27::application {

enum class MapClickSource { Unknown, Gunner, SemiAutomaticOperator };
enum class MapClickTiming { Started, UnknownSource, Busy, TooSoon, ClockRollback };

// §1.3.1. Keep one instance per source on the session thread, across all
// targets, broadcast modes and reconnects. Timing alone grants no permission.
// A rejected click is discarded by the caller. There is no queue or timer.
class MapClickInterval final {
public:
    using Clock = std::chrono::steady_clock;
    explicit MapClickInterval(MapClickSource source) : interval_(minimum(source)) {}
    MapClickInterval(const MapClickInterval &) = delete;
    MapClickInterval &operator=(const MapClickInterval &) = delete;

    [[nodiscard]] MapClickTiming tryStart(Clock::time_point now)
    {
        if (!interval_) return MapClickTiming::UnknownSource;
        if (phase_ == Phase::Busy) {
            // A click during a slow handoff also proves the handoff was
            // still active at this instant. Reject a finish from before it.
            if (now > anchor_) anchor_ = now;
            return MapClickTiming::Busy;
        }
        if (phase_ == Phase::Completed) {
            if (now < anchor_) return MapClickTiming::ClockRollback;
            // Adding to a late time or subtracting far-apart times can overflow.
            if (anchor_ > Clock::time_point::max() - *interval_ || now < anchor_ + *interval_)
                return MapClickTiming::TooSoon;
        }
        anchor_ = now;
        phase_ = Phase::Busy;
        return MapClickTiming::Started;
    }

    // Pair once with each Started, after the local handoff, even on an
    // uncertain outcome. A clock error cannot prematurely reopen the gate.
    [[nodiscard]] bool finish(Clock::time_point now)
    {
        if (phase_ != Phase::Busy || now < anchor_) return false;
        anchor_ = now;
        phase_ = Phase::Completed;
        return true;
    }

private:
    static std::optional<Clock::duration> minimum(MapClickSource source)
    {
        using namespace std::chrono;
        switch (source) {
        case MapClickSource::Gunner: return ceil<Clock::duration>(milliseconds(500));
        case MapClickSource::SemiAutomaticOperator: return ceil<Clock::duration>(seconds(3));
        default: return std::nullopt;
        }
    }

    const std::optional<Clock::duration> interval_;
    enum class Phase { Initial, Busy, Completed };
    Phase phase_ = Phase::Initial;
    Clock::time_point anchor_{}; // Latest busy observation or last completion.
};

} // namespace rm27::application
