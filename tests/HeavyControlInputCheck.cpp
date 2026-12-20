#include "application/ClientSession.h"
#include <QByteArray>
#include <QCoreApplication>
#include <QEvent>
#include <QThread>
#include <cstdint>
#include <initializer_list>
#include <iostream>
#include <optional>
#include <stdexcept>

namespace {
using namespace rm27::domain;
using rm27::application::ClientSession;
using rm27::application::HeavyControlInput;
using State = rm27::application::HeavyControlState;
using Number = std::optional<std::uint32_t>;

void require(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

class Source final : public rm27::application::IDataSource {
public:
    void link(ConnectionState state) { emit connectionChanged(state, QStringLiteral("test")); }
    void start() override { link(ConnectionState::Connected); }
    void stop() override { game(); } // The last callback races with shutdown.

    void identity(Number id = 1, qint64 age = 0)
    {
        RobotStaticData report;
        report.robot_id = id;
        report.robot_type = 1;
        emit basicMessageReceived(report, age);
    }

    void game(Number round = 1, Number stage = 4, std::optional<bool> paused = false, qint64 age = 0)
    {
        GameData report;
        report.current_round = round;
        report.current_stage = stage;
        report.is_paused = paused;
        emit basicMessageReceived(report, age);
    }
};

struct Fixture {
    Source source;
    ClientSession session{source};
    HeavyControlInput &input = session.heavyControlInput();

    explicit Fixture(int id = 1, OperatorSeat seat = OperatorSeat::Heavy)
    {
        session.configureIdentity(id, QStringLiteral("test"), seat);
        start();
    }

    void start()
    {
        session.start();
        source.identity(session.robotId());
        source.game();
    }

    void enable()
    {
        input.setFocused(true);
        input.setEnabled(true);
        input.setSourceAvailable(true);
    }

    auto ticket()
    {
        const auto capture = input.beginSample();
        require(capture.has_value(), "capture denied despite valid preconditions");
        return *capture;
    }

    void send(const QByteArray &bytes)
    {
        require(input.submit(ticket(), bytes), "new sample rejected");
    }

    void expect(const QByteArray &bytes)
    {
        const auto sample = input.take();
        require(sample && *sample == bytes, "missing or altered input");
        require(!input.take(), "input replayed");
    }
};

void accessAndBytes()
{
    for (auto seat : {OperatorSeat::Unspecified, OperatorSeat::Infantry, OperatorSeat::Heavy,
                      OperatorSeat::Commander}) {
        for (int id : {1, 101, 3, 103, 6, 106}) {
            Fixture f(id, seat);
            require(!f.input.beginSample(), "capturing by default");
            f.enable();
            if (seat != OperatorSeat::Heavy || (id != 1 && id != 101)) {
                require(!f.input.beginSample() && !f.input.take(), "invalid seat or robot accepted");
                continue;
            }

            // Communication §2.2.2. Empty data is a real sample, not a missing report.
            require(!f.input.take(), "data invented when enabling");
            f.send({});
            f.expect({});
            f.send(QByteArray(1, '\0'));
            f.expect(QByteArray(1, '\0'));
            char raw[60]{};
            raw[0] = static_cast<char>(0xff);
            raw[59] = '\x01';
            // Capture a snapshot even when the device reuses the memory immediately.
            const QByteArray expected(raw, 60);
            f.send(QByteArray::fromRawData(raw, 60));
            raw[0] = 'z';
            f.expect(expected);
            f.send("old");
            const auto large = f.ticket();
            require(!f.input.submit(large, QByteArray(61, 'x')), "oversized sample accepted");
            require(!f.input.submit(large, "retry") && !f.input.take(), "oversize left data or a valid ticket");
            f.send("a");
            f.send("b");
            f.expect("b");
            require(!f.session.requestBusinessAction(), "local input enabled business actions");
        }
    }
}

void ordering()
{
    Fixture first, other;
    first.enable();
    other.enable();
    const auto old = first.ticket();
    const auto foreign = other.ticket();
    require(!first.input.submit(foreign, "alien"), "ticket crossed instances");
    require(other.input.submit(foreign, "other"), "foreign rejection consumed owner's ticket");
    other.expect("other");
    const auto newest = first.ticket();
    require(!first.input.submit(old, "old"), "superseded capture delivered first");
    require(first.input.submit(newest, "current"), "stale delivery invalidated newest capture");
    require(!first.input.submit(newest, "again"), "duplicate capture admitted");
    require(!first.input.submit(old, QByteArray(61, 'x')), "old malformed delivery admitted");
    first.expect("current");
    require(!first.input.submit(newest, "replay"), "consumed ticket reusable");

    first.send("stable");
    first.enable();
    first.source.identity();
    first.source.game();
    first.expect("stable");
    const auto ongoing = first.ticket();
    first.source.game();
    first.source.identity();
    require(first.input.submit(ongoing, "fresh"), "routine refresh cancelled a capture");
    first.expect("fresh");

    // Another session may occupy exactly the same storage on restart.
    std::optional<Fixture> owner{std::in_place};
    owner->enable();
    const auto previous = owner->ticket();
    owner.emplace();
    owner->enable();
    const auto current = owner->ticket();
    require(!owner->input.submit(previous, "stale"), "ticket survived destruction of its owner");
    require(owner->input.submit(current, "current"), "old ticket invalidated a new session");
    owner->expect("current");
}

// Do not query the input while blocked. A lazy check on first use after
// recovery must not resurrect data or an in-flight capture from before the gap.
template<class Cycle>
void invalidates(const char *reason, Cycle cycle)
{
    Fixture stored;
    stored.enable();
    stored.send("pending");
    cycle(stored);
    require(!stored.input.take(), reason);
    stored.send("new");
    stored.expect("new");

    Fixture delayed;
    delayed.enable();
    const auto old = delayed.ticket();
    cycle(delayed);
    require(!delayed.input.submit(old, "late") && !delayed.input.take(), reason);
    delayed.send("recovered");
    delayed.expect("recovered");
}

void boundaries()
{
    const auto flags = {&HeavyControlInput::setFocused, &HeavyControlInput::setEnabled,
                        &HeavyControlInput::setSourceAvailable};
    for (auto flag : flags) {
        Fixture f;
        for (auto other : flags)
            if (other != flag) (f.input.*other)(true);
        require(!f.input.beginSample(), "precondition missing at startup");
        (f.input.*flag)(true);
        const auto late = f.ticket();
        (f.input.*flag)(false);
        require(!f.input.submit(late, "late") && !f.input.beginSample(), "blocked input accepted");
        invalidates("input resumed an old sample", [flag](Fixture &s) {
            (s.input.*flag)(false);
            (s.input.*flag)(true);
        });
    }
    for (unsigned stage : {0u, 1u, 2u, 3u, 5u, 99u}) {
        // Includes the five-second restriction of rule 6.5. Stage 0 alone
        // says nothing about permission to operate a controller in training.
        Fixture f;
        f.enable();
        f.source.game(1, stage);
        require(!f.input.beginSample(), "capturing outside the active competition phase");
        invalidates("stage change", [stage](Fixture &s) { s.source.game(1, stage); s.source.game(); });
    }
    invalidates("missing stage", [](Fixture &f) { f.source.game(1, {}); f.source.game(); });
    invalidates("missing pause flag", [](Fixture &f) { f.source.game(1, 4, {}); f.source.game(); });
    invalidates("pause", [](Fixture &f) { f.source.game(1, 4, true); f.source.game(); });
    invalidates("missing round", [](Fixture &f) { f.source.game({}); f.source.game(); });
    invalidates("zero round", [](Fixture &f) { f.source.game(0); f.source.game(); });
    invalidates("round change", [](Fixture &f) { f.source.game(2); });
    invalidates("round corrected back", [](Fixture &f) { f.source.game(2); f.source.game(1); });
    invalidates("opposite team", [](Fixture &f) { f.source.identity(101); f.source.identity(); });
    invalidates("no robot ID", [](Fixture &f) { f.source.identity({}); f.source.identity(); });
    invalidates("expired game", [](Fixture &f) { f.source.game(1, 4, false, 1000); f.source.game(); });
    invalidates("expired identity", [](Fixture &f) { f.source.identity(1, 3000); f.source.identity(); });
    invalidates("reconnect", [](Fixture &f) {
        f.source.link(ConnectionState::RetryWaiting);
        f.source.link(ConnectionState::Connected);
        f.source.identity();
        f.source.game();
    });
    invalidates("transport lost", [](Fixture &f) { f.source.link(ConnectionState::Disconnected); f.start(); });
    invalidates("stop", [](Fixture &f) { f.session.stop(); f.start(); });
    invalidates("switch to blue", [](Fixture &f) {
        f.session.stop();
        f.session.configureIdentity(101, QStringLiteral("blue"), OperatorSeat::Heavy);
        f.start();
    });
}

void restartDuringReport()
{
    for (bool game : {true, false}) {
        bool restarted = false;
        Fixture f;
        f.enable();
        f.input.setFocusProbe([&] {
            if (!restarted) {
                restarted = true;
                f.session.stop();
                f.session.start();
            }
            return true;
        });
        if (game) f.source.game(2);
        else f.source.identity();
        require(restarted, "report did not exercise a synchronous restart");

        // Send only the complementary report on the new connection.
        if (game) f.source.identity();
        else f.source.game();
        require(f.session.heavyControlState() == (game ? State::MissingGame : State::MissingIdentity),
                game ? "old game crossed restart" : "old identity crossed restart");
        require(!f.input.beginSample(), "incomplete connection authorized capture");
        if (game) f.source.game();
        else f.source.identity();
        f.send("complete");
        f.expect("complete");
    }
}

void restartAfterReplacement()
{
    for (bool game : {true, false}) {
        bool restarted = false;
        QString diagnostic;
        Fixture f;
        f.enable();
        f.input.setFocusProbe([&] {
            if (restarted) return true;
            // Trigger only after the replacement is visible, independent of
            // how often the session checks focus before storing a report.
            const auto &state = f.session.basicState();
            const bool replaced = game ? state.game.value && state.game.value->current_round == 2
                                       : state.robotStatic.stale;
            if (!replaced) return true;
            restarted = true;
            f.session.stop();
            f.start();
            if (game) {
                f.source.basicMessageReceived(EventData{});
                f.send("new connection");
            } else {
                f.source.identity(101);
            }
            diagnostic = f.session.diagnostic();
            return true;
        });
        if (game) f.source.game(2);
        else f.source.identity(1, 3000);
        require(restarted && !diagnostic.isEmpty(), "missing diagnostic on replacement connection");
        require(f.session.diagnostic() == diagnostic, "old report cleared new connection diagnostic");
        if (game) {
            f.expect("new connection");
        } else {
            require(f.session.heavyControlState() == State::MissingIdentity && !f.input.beginSample(),
                    "old identity replaced new rejection");
        }
    }
}

void delayedTimer()
{
    bool restarted = false;
    Fixture game, identity, reading, delivering, restart;
    for (auto *f : {&game, &identity, &reading, &delivering}) {
        f->enable();
        f->source.game(1, 4, false, f == &identity ? 0 : 400);
    }
    identity.source.identity(1, 2400);
    game.send("old game");
    const auto capture = identity.ticket();
    reading.send("stale");
    const auto late = delivering.ticket();
    QThread::msleep(650); // No event processing. Both thresholds passed before the next timer callback.
    require(!game.session.basicState().game.stale && !identity.session.basicState().robotStatic.stale,
            "test failed to isolate the delayed Qt timer");
    game.source.game();
    identity.source.identity();
    identity.source.game();
    require(!game.input.take(), "fresh game rescued expired input");
    require(!identity.input.submit(capture, "old identity"), "fresh identity rescued expired capture");
    require(!reading.input.take() && !reading.input.beginSample(), "read after expiry before timer");
    require(!delivering.input.submit(late, "late"), "delivery after expiry before timer");
    // The old clock is already over 650 ms. A 500 ms old dynamic sample
    // delivered on restart must be aged against the new clock only.
    restart.enable();
    restart.input.setFocusProbe([&] {
        if (!restarted) {
            restarted = true;
            restart.session.stop();
            restart.start();
            restart.source.basicMessageReceived(RobotDynamicData{}, 500);
            restart.send("fresh");
        }
        return true;
    });
    QCoreApplication::processEvents();
    const auto &dynamic = restart.session.basicState().robotDynamic;
    require(restarted && dynamic.value && !dynamic.stale, "old timer expired new connection sample");
    restart.expect("fresh");
    game.source.game();
    game.send("ok");
    game.expect("ok");
}

void queuedDelivery()
{
    Fixture f(101);
    f.enable();
    const auto queue = [&](bool &accepted, bool &delivered) {
        const auto token = f.ticket();
        require(QMetaObject::invokeMethod(&f.session, [&, token] {
            accepted = f.input.submit(token, "delayed");
            delivered = true;
        }, Qt::QueuedConnection), "could not queue sample");
        require(!delivered, "delivery did not wait for the event loop");
    };

    bool accepted = false, delivered = false;
    queue(accepted, delivered);
    f.input.setFocused(false);
    f.input.setFocused(true);
    QCoreApplication::sendPostedEvents(&f.session, QEvent::MetaCall);
    require(delivered && !accepted && !f.input.take(), "queued sample survived refocus");

    delivered = false;
    queue(accepted, delivered);
    f.source.game(2);
    f.send("new round");
    QCoreApplication::sendPostedEvents(&f.session, QEvent::MetaCall);
    require(delivered && !accepted, "old queued sample crossed a round boundary");
    f.expect("new round");

    delivered = false;
    queue(accepted, delivered);
    QCoreApplication::sendPostedEvents(&f.session, QEvent::MetaCall);
    require(delivered && accepted, "new queued sample was not delivered");
    f.expect("delayed");
}

void focusProbe()
{
    // A synchronous reader may run before the focus-change listener. Each
    // entry point checks the actual window in addition to the cached flag.
    bool focused = true;
    Fixture f;
    f.enable();
    f.input.setFocusProbe([&] { return focused; });
    f.send("before loss");
    focused = false;
    require(!f.input.take(), "read ignored actual focus");
    focused = true;
    require(!f.input.take(), "recovered focus restored old data");

    const auto late = f.ticket();
    focused = false;
    require(!f.input.submit(late, "late"), "delivery ignored actual focus");
    focused = true;
    require(!f.input.submit(late, "retry"), "lost capture reused");
    f.send("old");
    focused = false;
    require(!f.input.beginSample(), "capture ignored actual focus");
    focused = true;
    require(!f.input.take(), "failed capture retained old data");
    f.send("new");
    f.expect("new");
}

void synchronousObservers()
{
    Fixture f;
    f.enable();
    f.send("round one");
    bool notified = false;
    bool leaked = false;
    QObject observer;
    QObject::connect(&f.session, &ClientSession::basicStateChanged, &observer, [&] {
        if (notified) return;
        notified = true;
        leaked = f.input.take().has_value();
    });
    f.source.game(2);
    require(notified && !leaked, "new round callback could read old input");

    const auto late = f.ticket();
    bool restored = false;
    QObject::connect(&f.session, &ClientSession::diagnosticChanged, &observer, [&] {
        if (restored) return;
        restored = true;
        f.source.identity();
        leaked = f.input.submit(late, "old");
    });
    f.source.identity(101);
    require(restored && !leaked && !f.input.take(), "recursive identity recovery revived a stale ticket");
    f.send("new");
    f.expect("new");
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        accessAndBytes();
        ordering();
        boundaries();
        restartDuringReport();
        restartAfterReplacement();
        delayedTimer();
        queuedDelivery();
        focusProbe();
        synchronousObservers();
        std::cout << "Heavy control input checks passed\n";
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
