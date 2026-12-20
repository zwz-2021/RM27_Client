#include "application/MapClickInterval.h"

#include <chrono>
#include <initializer_list>
#include <iostream>
#include <stdexcept>
#include <string>
#include <type_traits>

namespace {
using namespace std::chrono_literals;
using rm27::application::MapClickInterval;
using Source = rm27::application::MapClickSource;
using Timing = rm27::application::MapClickTiming;
using Time = MapClickInterval::Clock::time_point;

static_assert(MapClickInterval::Clock::is_steady);
static_assert(!std::is_copy_constructible_v<MapClickInterval>);
static_assert(!std::is_copy_assignable_v<MapClickInterval>);

void check(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

void interval(Source source, Time::duration period)
{
    MapClickInterval gate(source);
    const Time start{};
    const auto end = start + period + 17ns;
    check(!gate.finish(start), "idle completion created a deadline");
    check(gate.tryStart(start) == Timing::Started, "first trigger blocked");
    check(gate.tryStart(start) == Timing::Busy, "duplicate while busy");
    check(gate.tryStart(end) == Timing::Busy, "slow handoff allowed overlap");
    check(gate.finish(end), "first completion lost");

    // A change of destination does not create a new interval for this source.
    check(gate.tryStart(end) == Timing::TooSoon, "completion reused immediately");
    check(!gate.finish(end + 1ns), "duplicate completion accepted");
    const auto next = end + period;
    check(gate.tryStart(next - 1ns) == Timing::TooSoon, "early by one nanosecond");
    check(gate.tryStart(next) == Timing::Started, "blocked at exact boundary");
    check(gate.finish(next), "instant handoff rejected");
    const auto later = next + period + 1ns;
    check(gate.tryStart(later) == Timing::Started, "blocked after boundary");
    check(gate.finish(later), "later completion lost");

    const auto resumed = later + 24h;
    check(gate.tryStart(later + 1ns) == Timing::TooSoon, "immediate repeat accepted");
    check(!gate.finish(resumed), "early trigger queued itself");
    check(gate.tryStart(resumed) == Timing::Started, "blocked after long pause");
    check(gate.finish(resumed), "resumed completion lost");
    check(gate.tryStart(resumed) == Timing::TooSoon, "pause accumulated extra triggers");
}

void clockErrors(Source source, Time::duration period)
{
    MapClickInterval gate(source);
    const Time start{10s};
    check(gate.tryStart(start) == Timing::Started, "clock setup failed");
    check(!gate.finish(start - 1ns), "finished before start");
    check(gate.tryStart(start) == Timing::Busy, "invalid completion freed the slot");
    check(gate.finish(start), "failed to recover from bad completion");
    check(gate.tryStart(start - 1ns) == Timing::ClockRollback, "clock rollback ignored");
    check(gate.tryStart(start + period - 1ns) == Timing::TooSoon, "rollback shortened interval");
    check(gate.tryStart(start + period) == Timing::Started, "rollback extended interval");

    // An intervening busy observation is newer than the attempted finish.
    MapClickInterval slow(source);
    check(slow.tryStart(start) == Timing::Started, "slow clock setup");
    const auto busy = start + 2 * period;
    check(slow.tryStart(busy) == Timing::Busy, "overlap during clock check");
    check(!slow.finish(start + period), "time rolled back during handoff");
    check(slow.tryStart(busy) == Timing::Busy && slow.finish(busy), "premature restart");
    check(slow.tryStart(busy + period - 1ns) == Timing::TooSoon, "shortened after rollback");
    check(slow.tryStart(busy + period) == Timing::Started, "blocked after recovery");

    // Neither subtracting distant instants nor adding a period may wrap.
    MapClickInterval span(source);
    check(span.tryStart(Time::min()) == Timing::Started && span.finish(Time::min()), "minimum instant");
    const auto last = Time::max() - period;
    check(span.tryStart(last) == Timing::Started && span.finish(last), "full clock span");
    check(span.tryStart(Time::max() - 1ns) == Timing::TooSoon, "early at upper limit");
    check(span.tryStart(Time::max()) == Timing::Started && span.finish(Time::max()), "exact upper limit");
    check(span.tryStart(Time::max()) == Timing::TooSoon, "deadline overflow");
    check(span.tryStart(Time::min()) == Timing::ClockRollback, "clock wrapped");
}

void sources()
{
    const Time now{};
    for (const auto source : {Source::Unknown, static_cast<Source>(255)}) {
        MapClickInterval unknown(source);
        check(unknown.tryStart(now) == Timing::UnknownSource && !unknown.finish(now), "unknown source");
    }
    MapClickInterval gunner(Source::Gunner), robot(Source::SemiAutomaticOperator);
    check(gunner.tryStart(now) == Timing::Started && robot.tryStart(now) == Timing::Started,
          "sources share busy state");
    check(gunner.finish(now) && robot.finish(now), "independent completions");
    check(gunner.tryStart(now + 500ms) == Timing::Started, "gunner inherited robot interval");
    check(robot.tryStart(now + 500ms) == Timing::TooSoon, "robot inherited gunner interval");
    check(robot.tryStart(now + 3s) == Timing::Started, "robot blocked by gunner handoff");
}

const char *timingName(Timing result)
{
    switch (result) {
    case Timing::Started: return "started";
    case Timing::UnknownSource: return "unknown";
    case Timing::Busy: return "busy";
    case Timing::TooSoon: return "too-soon";
    case Timing::ClockRollback: return "clock-rollback";
    }
    throw std::runtime_error("invalid timing result");
}

// Standalone clock for the loopback test. Only the Python fixture has a
// connection. Each line is a fresh attempt or the end of a local handoff.
int observe(const std::string &option)
{
    Source source;
    if (option == "--gunner") source = Source::Gunner;
    else if (option == "--semi-automatic") source = Source::SemiAutomaticOperator;
    else if (option == "--unknown") source = Source::Unknown;
    else return 2;

    MapClickInterval gate(source);
    for (std::string line; std::getline(std::cin, line);) {
        const auto now = MapClickInterval::Clock::now();
        const char *status;
        if (line == "start") status = timingName(gate.tryStart(now));
        else if (line == "finish") status = gate.finish(now) ? "finished" : "inactive";
        else return 2;
        const auto ns = std::chrono::duration_cast<std::chrono::nanoseconds>(now.time_since_epoch());
        std::cout << status << ' ' << ns.count() << std::endl;
    }
    return std::cin.eof() ? 0 : 1;
}
} // namespace

int main(int argc, char **argv)
{
    try {
        if (argc == 2) return observe(argv[1]);
        if (argc != 1) return 2;
        // RM27 communication §1.3.1, PDF 34–35. No server-side retransmissions here.
        interval(Source::Gunner, 500ms);
        interval(Source::SemiAutomaticOperator, 3s);
        clockErrors(Source::Gunner, 500ms);
        clockErrors(Source::SemiAutomaticOperator, 3s);
        sources();
        return 0;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
