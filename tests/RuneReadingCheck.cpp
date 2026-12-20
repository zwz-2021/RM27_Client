#include "domain/RuneReading.h"
#include "protocol/BasicCodec.h"

#include <cmath>
#include <cstdint>
#include <iostream>
#include <limits>
#include <stdexcept>

namespace {
using namespace rm27::domain;

void require(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

template<class T>
T sample(const char *topic, const char *hex)
{
    const auto result = rm27::protocol::decode(QString::fromLatin1(topic), QByteArray::fromHex(hex));
    require(result.message && result.error.isEmpty(), "failed to decode fixed sample");
    return std::get<T>(*result.message);
}

GameData battle(std::int32_t elapsed)
{
    GameData game;
    game.current_round = 1;
    game.current_stage = 4;
    game.stage_elapsed_sec = elapsed;
    return game;
}

const RuneStatusSync progress{2, 4, 7.25f};

void average(const RuneReading &reading, RuneAverage expected)
{
    require(reading.averageState() == expected, "wrong average classification");
    if (expected == RuneAverage::Valid) {
        require(reading.validAverage() && reading.validAverage() == reading.raw().average_rings,
                "valid average was rounded, hidden or replaced");
    } else {
        require(!reading.validAverage(), "unusable average escaped as a valid score");
    }
}

void fixedSamples()
{
    // §2.2.3 and §2.2.27. A paused battle at 200 s, 4 arms in progress, 7.25 rings.
    auto game = sample<GameData>("GameStatus", "0801 2804 38c801 4001");
    auto raw = sample<RuneStatusSync>("RuneStatusSync", "0802 1004 1d0000e840");
    const RuneReading reading(raw, &game);
    game.stage_elapsed_sec = 10;
    raw = {};
    require(reading.phase() == RunePhase::Large && reading.status() == RuneStatus::Activating
            && reading.raw().rune_status == 2 && reading.raw().activated_arms == 4
            && reading.raw().average_rings == 7.25f, "reading did not capture the received values");
    average(reading, RuneAverage::Valid);

    // §2.2.7. A successful result has a different arm criterion and a text average.
    const auto score = sample<EventData>("Event", "0803 1206 31302c392e36").largeRuneResult();
    const auto activation = sample<EventData>("Event", "0804 1201 32").activatedRune();
    require(score && score->activatedArms == 10 && score->averageRings == "9.6"
            && activation == RuneSize::Large, "independent result or activation event changed");
    const auto later = battle(201);
    const RuneReading pending(sample<RuneStatusSync>("RuneStatusSync", "0802"), &later, &reading);
    require(pending.status() == RuneStatus::Activating && pending.armsState() == RuneArms::Missing,
            "event or prior progress filled in a missing arm count");
    average(pending, RuneAverage::Missing);
    const RuneReading done(sample<RuneStatusSync>("RuneStatusSync", "0803 1000 1d00000000"), &later, &pending);
    require(done.status() == RuneStatus::Activated && done.raw().activated_arms == 0,
            "periodic completion lost an explicit zero or inherited the event result");
    average(done, RuneAverage::NotApplicable);
}

void invalidContext()
{
    // A bad field followed by a usable one cannot establish the receiver,
    // change the round, or supply a phase/clock for a pending reading.
    const auto rejected = [](const char *topic, const char *hex) {
        const auto result = rm27::protocol::decode(QString::fromLatin1(topic), QByteArray::fromHex(hex));
        require(!result.message && !result.error.isEmpty(), "malformed rune context was accepted");
    };
    for (const auto *wire : {"208380808010 2003", "2200 2003", "2003 2080"})
        rejected("RobotStaticStatus", wire);
    for (const auto *wire : {"088180808010 0801", "2a00 2804", "288480808010 2804",
                             "388080808008 38c801", "3d00000000 38c801", "38c801 4080"})
        rejected("GameStatus", wire);
}

void independentFields()
{
    const auto game = battle(255);
    for (unsigned mask = 0; mask < 8; ++mask) {
        RuneStatusSync raw;
        if (mask & 1) raw.rune_status = 2;
        if (mask & 2) raw.activated_arms = 0;
        if (mask & 4) raw.average_rings = -0.f;
        const RuneReading reading(raw, &game);
        require(reading.raw().rune_status == raw.rune_status && reading.raw().activated_arms == raw.activated_arms
                && reading.raw().average_rings == raw.average_rings, "field presence or raw zero changed");
        require(reading.status() == ((mask & 1) ? RuneStatus::Activating : RuneStatus::Missing),
                "absent status became a known code");
        require(reading.armsState() == ((mask & 2) ? RuneArms::InRange : RuneArms::Missing),
                "absent and zero arms were merged");
        if (mask & 4) require(std::signbit(*reading.raw().average_rings), "lost signed zero");
        average(reading, !(mask & 4) ? RuneAverage::Missing
                                     : (mask & 1) ? RuneAverage::Zero : RuneAverage::Unconfirmed);
    }
    for (const auto code : {0u, 4u, 127u, std::numeric_limits<std::uint32_t>::max()}) {
        const RuneReading reading({code, 3, 8.f}, &game);
        require(reading.status() == RuneStatus::Unknown && reading.raw().rune_status == code,
                "unknown status mapped to one of the three wire states");
        average(reading, RuneAverage::Unconfirmed);
    }
    for (const auto code : {1u, 3u}) {
        const RuneReading reading({code, 4, 8.f}, &game);
        require(reading.status() == (code == 1 ? RuneStatus::Inactive : RuneStatus::Activated)
                && reading.raw().average_rings == 8.f, "known status or unexpected raw score lost");
        average(reading, RuneAverage::Unexpected);
        average(RuneReading({code, {}, 0.f}, &game), RuneAverage::NotApplicable);
    }
    average(RuneReading({{}, 4, 8.f}, &game), RuneAverage::Unconfirmed);
    average(RuneReading({2, {}, 8.f}, &game), RuneAverage::Valid);
}

void physicalLimits()
{
    // §5.6.3. The 5-arm minimum for a completed large rune does not apply to progress.
    const auto small = battle(179);
    const auto large = battle(330);
    for (const auto count : {0u, 1u, 4u, 5u, 6u, 9u, 10u, 11u, std::numeric_limits<std::uint32_t>::max()}) {
        const RuneStatusSync raw{2, count, 0.f};
        const RuneReading first(raw, &small), second(raw, &large);
        require(first.armsState() == (count <= 5 ? RuneArms::InRange : RuneArms::OutOfRange)
                && second.armsState() == (count <= 10 ? RuneArms::InRange : RuneArms::OutOfRange)
                && first.raw().activated_arms == count && second.raw().activated_arms == count,
                "wrong phase-specific arm range or clamped raw count");
        require(first.status() == RuneStatus::Activating && second.status() == RuneStatus::Activating,
                "arm count alone caused activation");
    }
    for (float value : {1.f, 1.125f, 7.25f, 9.6f, 10.f})
        average(RuneReading({2, 1, value}, &large), RuneAverage::Valid);
    for (float value : {0.f, -0.f}) {
        average(RuneReading({2, 0, value}, &large), RuneAverage::Zero);
        average(RuneReading({2, 0, value}, &small), RuneAverage::NotApplicable);
    }
    using Float = std::numeric_limits<float>;
    for (float value : {-1.f, Float::denorm_min(), std::nextafter(1.f, 0.f), std::nextafter(10.f, 11.f),
                        Float::max(), Float::lowest(), Float::infinity(), -Float::infinity(), Float::quiet_NaN()}) {
        const RuneReading reading({2, 1, value}, &large);
        average(reading, RuneAverage::OutOfRange);
        require(reading.raw().average_rings
                && (std::isnan(value) ? std::isnan(*reading.raw().average_rings) : reading.raw().average_rings == value),
                "invalid raw average was rewritten");
    }
}

void phaseAndTime()
{
    const auto large = battle(200);
    for (int second = 0; second < 420; ++second) {
        auto game = battle(second);
        game.stage_countdown_sec = second < 180 ? 90 : 350; // Independent fields, no countdown fallback.
        game.is_paused = true;
        const RuneReading reading(progress, &game);
        require(reading.phase() == (second < 180 ? RunePhase::Small : RunePhase::Large),
                "wrong match phase derived from elapsed time");
        if (second < 180) {
            require(reading.activatingSize() == RuneSize::Small, "expected a small rune");
            average(reading, RuneAverage::Unexpected);
        } else if (second < 200) {
            // Local conservative policy. The packet cannot identify a pre-transition activation.
            require(!reading.activatingSize(), "ambiguous activation assigned a size");
            average(reading, RuneAverage::Unconfirmed);
        } else {
            require(reading.activatingSize() == RuneSize::Large, "new large-rune reading unrecognized");
            average(reading, RuneAverage::Valid);
        }
    }
    for (auto stage : {0u, 1u, 2u, 3u, 5u}) {
        auto game = large;
        game.current_stage = stage;
        const RuneReading reading(progress, &game);
        require(reading.phase() == RunePhase::OutsideMatch && !reading.activatingSize(),
                "non-battle stage yielded a rune size");
        average(reading, RuneAverage::Unconfirmed);
    }
    auto partial = large;
    partial.stage_elapsed_sec.reset();
    partial.stage_countdown_sec = 10;
    average(RuneReading(progress, &partial), RuneAverage::Unconfirmed);
    partial = large;
    partial.current_stage.reset();
    average(RuneReading(progress, &partial), RuneAverage::Unconfirmed);
    partial.current_stage = 255;
    average(RuneReading(progress, &partial), RuneAverage::Unconfirmed);
    using Seconds = std::numeric_limits<std::int32_t>;
    for (auto elapsed : {Seconds::min(), -1, 420, 421, Seconds::max()}) {
        const auto game = battle(elapsed);
        average(RuneReading(progress, &game), RuneAverage::Unconfirmed);
    }
    RuneReading noClock(progress, nullptr);
    noClock.observeGame(&large);
    average(noClock, RuneAverage::Unconfirmed);
}

void transition()
{
    const auto small = battle(179), boundary = battle(180), next = battle(181), last = battle(199);
    const auto large = battle(200);
    const RuneReading old(progress, &small);
    RuneReading ambiguous(progress, &boundary, &old);
    const RuneReading stillAmbiguous(progress, &last, &ambiguous);
    average(ambiguous, RuneAverage::Unconfirmed);
    average(stillAmbiguous, RuneAverage::Unconfirmed);
    ambiguous.observeGame(&large);
    average(ambiguous, RuneAverage::Unconfirmed);
    average(RuneReading(progress, &large, &stillAmbiguous), RuneAverage::Valid);

    const RuneReading before({1, 0, 0.f}, &small);
    average(RuneReading(progress, &boundary, &before), RuneAverage::Unconfirmed);
    RuneReading lostIdle({1, 0, 0.f}, &boundary);
    lostIdle.observeGame(nullptr);
    lostIdle.observeGame(&next);
    average(RuneReading(progress, &next, &lostIdle), RuneAverage::Unconfirmed);

    // A direct source may bypass the wire decoder. An impossible sample
    // must not provide evidence for a later, otherwise ambiguous activation.
    const RuneReading invalidIdle({1, 0, std::numeric_limits<float>::infinity()}, &boundary);
    average(invalidIdle, RuneAverage::OutOfRange);
    average(RuneReading(progress, &next, &invalidIdle), RuneAverage::Unconfirmed);

    const RuneReading idle({1, 0, 0.f}, &boundary);
    require(!idle.activatingSize(), "inactive status attributed to a running activation");
    const RuneReading start({2, 0, 0.f}, &next, &idle);
    require(start.activatingSize() == RuneSize::Large, "new large-phase activation unrecognized");
    average(start, RuneAverage::Zero);
    average(RuneReading(progress, &last, &start), RuneAverage::Valid);
    auto changed = next;
    changed.current_round = 2;
    average(RuneReading(progress, &changed, &idle), RuneAverage::Unconfirmed);
    average(RuneReading(progress, &boundary, &start), RuneAverage::Unconfirmed);

    // A partial GameStatus cannot erase the last positive round number.
    changed.stage_elapsed_sec = 182;
    for (bool explicitZero : {false, true}) {
        auto partial = next;
        if (explicitZero) partial.current_round = 0;
        else partial.current_round.reset();
        RuneReading running(progress, &partial, &idle);
        require(running.activatingSize() == RuneSize::Large, "partial round lost the observed new activation");
        average(running, RuneAverage::Valid);
        average(RuneReading(progress, &changed, &running), RuneAverage::Unconfirmed);
        running.observeGame(&changed);
        require(running.phase() == RunePhase::Invalidated && !running.activatingSize(),
                "partial round hid a later change to round 2");
        average(running, RuneAverage::Unconfirmed);
    }
}

void invalidation()
{
    auto game = battle(220);
    auto check = [&](const GameData *change) {
        RuneReading reading(progress, &game);
        auto paused = battle(221);
        paused.is_paused = true;
        reading.observeGame(&paused);
        reading.observeGame(&paused);
        average(reading, RuneAverage::Valid);
        reading.observeGame(change);
        reading.observeGame(&paused);
        require(reading.phase() == RunePhase::Invalidated && !reading.activatingSize(),
                "later clock revived or preserved an invalidated activation");
        require(reading.status() == RuneStatus::Activating && reading.raw().average_rings == 7.25f,
                "lost raw values on clock invalidation");
        average(reading, RuneAverage::Unconfirmed);
    };
    check(nullptr);
    check(&game); // Retrograde relative to the last observed clock, not the initial one.
    auto changed = battle(222);
    changed.stage_elapsed_sec.reset();
    check(&changed);
    changed = battle(222);
    changed.current_round = 2;
    check(&changed);
    changed = battle(222);
    changed.current_stage = 5;
    check(&changed);
    const auto small = battle(179);
    RuneReading old(progress, &small);
    old.observeGame(&game);
    require(old.phase() == RunePhase::Invalidated && !old.validAverage(), "small reading acquired a score later");
}
}

int main()
{
    try {
        fixedSamples();
        invalidContext();
        independentFields();
        physicalLimits();
        phaseAndTime();
        transition();
        invalidation();
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
