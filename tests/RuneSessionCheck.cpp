#include "application/ClientSession.h"
#include "domain/RuneReading.h"
#include <QCoreApplication>
#include <QEventLoop>
#include <QThread>
#include <QTimer>
#include <cmath>
#include <iostream>
#include <limits>
#include <stdexcept>

namespace {
using namespace rm27;
using namespace rm27::domain;
using application::ClientSession;

void require(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

// §2.2.27. These are periodic progress samples, independent of Events 3 and 4.
const RuneStatusSync idle{1, 0, 0.f};
const RuneStatusSync progress{2, 4, 7.25f};

GameData battle(int elapsed, std::optional<std::uint32_t> round = 1)
{
    GameData game;
    game.current_round = round;
    game.current_stage = 4;
    game.stage_elapsed_sec = elapsed;
    return game;
}

class Source final : public application::IDataSource {
public:
    void link(ConnectionState state) { emit connectionChanged(state, QStringLiteral("test")); }
    void start() override { link(ConnectionState::Connected); }
    void stop() override { send(progress); } // Late delivery during shutdown.
    void send(const BasicMessage &value, qint64 age = 0) { emit basicMessageReceived(value, age); }
    void identity(std::optional<std::uint32_t> id, qint64 age = 0, unsigned type = 3)
    {
        RobotStaticData data;
        data.robot_id = id;
        data.robot_type = type;
        send(data, age);
    }
};

struct Fixture {
    Source source;
    ClientSession session{source};
    const BasicState &state = session.basicState();
    const BasicSample<RuneReading> &sample = state.rune;
    int updates = 0;
    QObject observer;

    explicit Fixture(int id = 3, OperatorSeat seat = OperatorSeat::Infantry)
    {
        session.configureIdentity(id, QStringLiteral("test"), seat);
        session.start();
        QObject::connect(&session, &ClientSession::basicStateChanged, &observer, [this] { ++updates; });
    }

    bool empty() const { return !sample.value && !sample.stale && sample.receivedAtMs == -1; }

    void ignored()
    {
        const int before = updates;
        source.send(progress);
        require(empty() && updates == before, "rune admitted without seat, link or current identity");
    }

    void receive(const RuneStatusSync &packet, qint64 age = 0)
    {
        const int before = updates;
        source.send(packet, age);
        require(updates == before + 1 && sample.value && sample.stale == (age >= 3000),
                "missing rune update, extra notification or wrong freshness");
        const auto &raw = sample.value->raw();
        require(raw.rune_status == packet.rune_status && raw.activated_arms == packet.activated_arms
                    && raw.average_rings == packet.average_rings, "partial replacement changed raw values");
    }

    void score(bool valid) const
    {
        require(sample.value && sample.value->raw().average_rings == 7.25f
                    && sample.value->validAverage() == (valid ? progress.average_rings : std::nullopt),
                "incorrect score or lost raw average");
    }
};

void seats()
{
    for (int id : {3, 4, 5, 103, 104, 105}) {
        Fixture f(id);
        require(f.session.receivesRuneStatus(), "infantry excluded");
        f.source.send(battle(200));
        f.ignored();
        f.source.identity(id, 0, 1); // P-003: ID takes precedence over conflicting type.
        f.receive(progress);
        f.score(true);
        require(!f.session.requestBusinessAction(), "rune granted a business action");
        Fixture other(id, OperatorSeat::Unspecified);
        other.source.identity(id);
        require(!other.session.receivesRuneStatus(), "ID alone admitted rune");
        other.ignored();
    }
    for (int id : {-1, 0, 1, 2, 6, 7, 8, 9, 10, 11, 101, 102, 106, 107, 108, 109, 110, 111, 127}) {
        Fixture f(id);
        f.source.identity(id);
        require(!f.session.receivesRuneStatus(), "non-infantry ID admitted rune");
        f.ignored();
    }
}

void replacement()
{
    Fixture f;
    f.source.identity(3);
    f.receive(progress);
    f.score(false);
    f.source.send(battle(200));
    f.score(false); // A later clock cannot supply missing context retroactively.
    for (int mask = 0; mask < 8; ++mask) {
        f.receive(progress);
        f.score(true);
        RuneStatusSync sample;
        if (mask & 1) sample.rune_status = 0;
        if (mask & 2) sample.activated_arms = 0;
        if (mask & 4) sample.average_rings = -0.f;
        f.receive(sample);
        const auto &reading = *f.sample.value;
        require(reading.status() == (mask & 1 ? RuneStatus::Unknown : RuneStatus::Missing)
                    && reading.armsState() == (mask & 2 ? RuneArms::InRange : RuneArms::Missing)
                    && (!(mask & 4) || std::signbit(*reading.raw().average_rings)),
                "zero confused with omission or sign lost");
    }
    f.receive({3, 12, 0.f});
    require(f.sample.value->status() == RuneStatus::Activated
                && f.sample.value->armsState() == RuneArms::OutOfRange, "unusual finite report lost");
    require(!f.state.event.value && f.state.eventHistory.empty() && !f.state.lastActivatedRune
                && !f.state.lastLargeRuneResult, "periodic data created an event");
    f.receive(progress, 700);
    const auto at = f.sample.receivedAtMs;
    const auto gameAt = f.state.game.receivedAtMs;
    f.source.send(EventData{3, "8,9.5"});
    f.source.send(EventData{4, "1"});
    f.source.send(GlobalSpecialMechanismData{{{11, 37}}});
    require(f.sample.receivedAtMs == at, "other reports refreshed rune");
    f.receive(progress);
    require(f.sample.receivedAtMs >= at + 700, "same payload did not refresh arrival time");
    f.receive({});
    require(f.state.lastLargeRuneResult && f.state.lastLargeRuneResult->activatedArms == 8
                && f.state.lastLargeRuneResult->averageRings == "9.5"
                && f.state.lastActivatedRune == RuneSize::Small && f.state.eventHistory.size() == 2
                && f.state.globalSpecialMechanism.value && f.state.globalSpecialMechanism.value->timers.size() == 1
                && f.state.globalSpecialMechanism.value->timers.front().seconds == 37
                && f.state.game.receivedAtMs == gameAt, "rune altered events, mechanism or clock");
}

void transition()
{
    Fixture f;
    f.source.identity(3);
    f.source.send(battle(179));
    f.receive(progress);
    require(f.sample.value->activatingSize() == RuneSize::Small, "small phase lost");
    f.source.send(battle(180));
    require(f.sample.value && !f.sample.value->activatingSize(), "small activation crossed the phase boundary");
    f.source.send(EventData{4, "2"});
    f.source.send(EventData{3, "5,8"});
    f.receive(progress);
    f.score(false); // Success events do not resolve an ongoing activation.
    f.source.send(battle(199));
    f.receive(progress);
    f.score(false);
    f.source.send(battle(200));
    f.score(false);
    f.receive(progress);
    f.score(true);
    for (bool zero : {false, true}) {
        f.source.send(battle(180));
        f.score(false);
        f.receive(idle);
        auto partial = battle(181, std::nullopt);
        if (zero) partial.current_round = 0;
        partial.is_paused = true;
        f.source.send(partial);
        f.receive(progress);
        f.score(true);
        f.source.send(partial);
        f.source.send(battle(199));
        f.score(true);
        f.source.send(battle(193)); // Forward from 181 at receipt, backwards from the latest clock.
        f.source.send(battle(199));
        f.score(false);
        f.receive(idle);
        f.receive(progress);
        f.score(true);
        f.source.send(partial);
        f.source.send(battle(199));
        f.score(false);
        f.receive(progress);
        f.score(false);
        f.source.send(battle(200));
        f.receive(progress);
    }
    auto missing = battle(210);
    missing.stage_elapsed_sec.reset();
    missing.stage_countdown_sec = 210;
    auto ended = battle(210);
    ended.current_stage = 5;
    for (const auto &interruption : {GameData{}, missing, ended, battle(-1), battle(420)}) {
        f.source.send(battle(210));
        f.receive(progress);
        f.score(true);
        const auto at = f.sample.receivedAtMs;
        f.source.send(interruption);
        f.source.send(battle(211));
        f.score(false);
        require(f.sample.receivedAtMs == at, "clock refreshed rune");
    }
}

void invalidPackets()
{
    Fixture f;
    f.source.identity(3);
    f.source.send(battle(180));
    f.receive(progress, 500);
    const auto at = f.sample.receivedAtMs;
    const auto before = f.updates;
    using Float = std::numeric_limits<float>;
    for (float rings : {Float::quiet_NaN(), Float::infinity(), -Float::infinity()}) {
        emit f.source.diagnosticReceived({});
        f.source.send(RuneStatusSync{1, 0, rings}); // A direct source bypasses wire validation.
        require(!f.session.diagnostic().isEmpty() && f.updates == before && f.sample.receivedAtMs == at
                    && f.sample.value && f.sample.value->raw().activated_arms == 4,
                "non-finite report accepted, refreshed, or silently dropped");
        f.score(false);
    }
    f.receive(progress);
    f.score(false); // A bad idle report cannot establish a new attempt.
    f.receive(idle);
    f.receive(progress);
    f.score(true);
    f.source.send(RuneStatusSync{3, 5, Float::quiet_NaN()});
    f.score(true);
    f.receive(progress);
    f.score(true); // The malformed packet cannot break earlier, still-fresh evidence either.
}

void timing()
{
    Fixture f;
    f.source.identity(3);
    f.source.send(battle(210), 1000);
    f.receive(progress, std::numeric_limits<qint64>::min());
    require(f.sample.receivedAtMs >= 0, "negative queue age not clamped");
    f.score(false);
    f.source.send(battle(180));
    f.receive(idle, 2999);
    for (qint64 age : {qint64(3000), std::numeric_limits<qint64>::max()}) {
        f.receive(idle, age);
        const auto at = f.sample.receivedAtMs;
        f.source.identity(3);
        require(at <= f.state.robotStatic.receivedAtMs - 3000, "queue age not included");
        f.receive(progress);
        f.score(false);
    }

    // Run the three timers together. Expiry must notify even without more packets.
    Fixture clock, rune, identity;
    clock.source.identity(3);
    clock.source.send(battle(200), 500);
    clock.receive(progress);
    clock.score(true);
    rune.source.identity(3);
    rune.receive(idle, 2500);
    rune.source.send(EventData{4, "2"});
    const auto at = rune.sample.receivedAtMs;
    identity.source.identity(3, 2500);
    identity.receive(progress);
    QEventLoop loop;
    int expired = 0;
    const auto watch = [&](Fixture &fixture, int bit, auto predicate) {
        QObject::connect(&fixture.session, &ClientSession::basicStateChanged, &loop, [&, bit, predicate] {
            if (predicate()) expired |= bit;
            if (expired == 7) loop.quit();
        });
    };
    watch(clock, 1, [&] { return clock.state.game.stale && clock.sample.value && !clock.sample.value->validAverage(); });
    watch(rune, 2, [&] { return rune.sample.stale; });
    watch(identity, 4, [&] { return identity.state.robotStatic.stale && identity.empty(); });
    QTimer::singleShot(2400, &loop, &QEventLoop::quit);
    loop.exec();
    require(expired == 7 && !clock.sample.stale && rune.sample.value && rune.sample.receivedAtMs == at
                && rune.state.lastActivatedRune == RuneSize::Large && !rune.state.robotStatic.stale
                && rune.session.connectionState() == ConnectionState::Connected, "independent timer expiry failed");
    clock.source.send(battle(211));
    clock.score(false);
    identity.ignored();

    // No event dispatch. The first delivery after each gap must recheck the
    // previous sample's actual age even when its stale flag has not flipped.
    Fixture silentClock;
    silentClock.source.identity(3);
    silentClock.source.send(battle(210), 500);
    clock.source.send(battle(212), 500);
    clock.receive(progress);
    clock.score(true);
    rune.source.send(battle(180));
    rune.receive(idle, 2500);
    identity.source.identity(3, 2500);
    identity.receive(idle);
    QThread::msleep(600);
    silentClock.receive(progress);
    silentClock.score(false);
    clock.source.send(battle(213));
    clock.score(false);
    rune.source.send(battle(181));
    rune.receive(progress);
    rune.score(false);
    identity.source.identity(3);
    require(identity.empty(), "identity renewal revived a sample across a gap");
}

void lifecycle()
{
    Fixture f(103);
    f.source.identity(103);
    f.source.send(battle(180));
    f.receive(idle);
    f.source.send(battle(181, std::nullopt));
    f.source.send(battle(181, 0));
    require(f.sample.value.has_value(), "partial round cleared rune");
    for (unsigned round : {2u, 1u}) {
        f.source.send(battle(182, round));
        require(f.empty(), "round change retained rune");
        f.receive(progress);
        f.score(false);
        f.receive(idle);
    }
    for (unsigned id : {0u, 3u, 104u, 127u}) {
        f.source.identity(id);
        f.ignored();
        f.source.identity(103);
        require(f.empty(), "identity recovery revived rune");
        f.receive(progress);
        f.score(false);
        f.receive(idle);
    }
    f.source.identity(std::nullopt);
    f.ignored();
    f.source.identity(103);
    f.receive(idle);
    f.source.identity(103, 3000);
    f.ignored();
    f.source.identity(103);
    f.receive(idle);
    f.source.link(ConnectionState::RetryWaiting);
    f.ignored();
    f.source.link(ConnectionState::Subscribing);
    f.source.identity(103);
    f.ignored();
    f.source.link(ConnectionState::Connected);
    f.ignored();
    f.source.identity(103);
    f.source.send(battle(183));
    f.receive(progress);
    f.score(false);
    for (auto state : {ConnectionState::Unavailable, ConnectionState::Disconnected}) {
        f.source.link(state);
        f.ignored();
        f.session.start();
        f.ignored();
        f.source.identity(103);
        f.receive(progress);
    }
    f.session.stop();
    f.ignored();
    f.session.configureIdentity(3, QStringLiteral("test"), OperatorSeat::Infantry);
    f.session.start();
    f.ignored();
    f.source.identity(3);
    f.receive(progress);
    f.score(false);
}

void interrupted()
{
    for (bool diagnostic : {false, true}) {
        Fixture f;
        f.source.identity(3);
        f.source.send(battle(200), diagnostic ? 700 : 0);
        if (diagnostic) {
            f.receive(progress);
            f.score(true);
            // Leave an expiry notification pending while the bad packet's
            // diagnostic interrupts this delivery with a reconnect.
            QThread::msleep(400);
        }
        const auto signal = diagnostic ? &ClientSession::diagnosticChanged : &ClientSession::basicStateChanged;
        bool replaced = false;
        int after = -1;
        QObject::connect(&f.session, signal, &f.observer, [&] {
            if (replaced) return;
            replaced = true;
            f.score(!diagnostic);
            if (diagnostic) {
                f.source.link(ConnectionState::RetryWaiting);
                require(f.empty(), "failed link kept rune");
                f.source.link(ConnectionState::Connected);
            } else {
                f.session.stop();
                require(f.empty(), "stop kept rune");
                f.session.start();
            }
            f.source.identity(3);
            f.receive(idle);
            after = f.updates;
        });
        if (diagnostic) f.source.send(RuneStatusSync{1, 0, std::numeric_limits<float>::infinity()});
        else f.source.send(progress);
        require(replaced && f.updates == after && f.session.diagnostic().isEmpty()
                    && f.sample.value && f.sample.value->status() == RuneStatus::Inactive,
                "old callback wrote into the replacement session");
    }
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        seats();
        replacement();
        transition();
        invalidPackets();
        timing();
        lifecycle();
        interrupted();
        std::cout << "RuneStatusSync session checks passed\n";
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
