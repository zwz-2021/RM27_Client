#include "application/ClientSession.h"
#include <QCoreApplication>
#include <QThread>
#include <cstdint>
#include <iostream>
#include <limits>
#include <optional>
#include <stdexcept>

namespace {
using namespace rm27::domain;
using rm27::application::ClientSession;
using State = rm27::application::HeavyControlState;
using Number = std::optional<std::uint32_t>;

void require(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

class Source final : public rm27::application::IDataSource {
public:
    void link(ConnectionState state) { emit connectionChanged(state, QStringLiteral("test")); }
    void start() override { link(ConnectionState::Connecting); }
    void stop() override { game(4); } // A late sample cannot reactivate a stopping session.

    void identity(Number id, qint64 age = 0, Number type = 1)
    {
        RobotStaticData report;
        report.robot_id = id;
        report.robot_type = type;
        emit basicMessageReceived(report, age);
    }

    // Communication §2.2.3. Each report supplies its own field presence.
    void game(Number stage, Number round = 1, std::optional<bool> paused = false, qint64 age = 0)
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

    explicit Fixture(int id = 1, OperatorSeat seat = OperatorSeat::Heavy)
    {
        session.configureIdentity(id, QStringLiteral("test"), seat);
    }

    void connect()
    {
        session.start();
        source.link(ConnectionState::Connected);
    }

    void expect(State expected, const char *reason) const
    {
        require(session.heavyControlState() == expected, reason);
    }
};

void seatAndIdentity()
{
    for (auto seat : {OperatorSeat::Unspecified, OperatorSeat::Infantry, OperatorSeat::Heavy,
                      OperatorSeat::Commander}) {
        for (int id : {1, 101, 3, 103, 6, 106, 9, 109, 0, 999}) {
            if (seat == OperatorSeat::Heavy && (id == 1 || id == 101)) continue;
            Fixture f(id, seat);
            f.expect(State::SeatDenied, "stopped invalid seat");
            f.connect();
            f.source.identity(id);
            f.source.game(4);
            f.expect(State::SeatDenied, "matching reports bypassed the seat or ID check");
            f.source.game(3);
            f.expect(State::SeatDenied, "countdown bypassed the seat check");
        }
    }

    for (int id : {1, 101}) {
        Fixture f(id);
        f.connect();
        f.source.game(4);
        f.expect(State::MissingIdentity, "inferred identity from configuration");
        f.source.identity(id, 0, 3);
        f.expect(State::MatchInProgress, "P-003 valid ID lost precedence over type");
        require(!f.session.requestBusinessAction(), "preconditions enabled a business action");
        f.source.identity(102 - id);
        f.expect(State::MissingIdentity, "opposite team bound the heavy seat");
        f.source.identity(id, 0, {});
        f.expect(State::MatchInProgress, "valid ID required an optional type");
        f.source.identity({});
        f.expect(State::MissingIdentity, "type alone bound the seat");
        f.source.identity(id);
        f.expect(State::MatchInProgress, "matching identity did not recover");
    }
}

void matchStages()
{
    Fixture f;
    f.connect();
    // Rules §6.5. The reported countdown itself establishes this restriction.
    f.source.game(3, {}, {});
    f.expect(State::Countdown, "countdown hidden by missing identity or other fields");
    f.source.identity(1);
    f.source.game(3, 0, true);
    f.expect(State::Countdown, "countdown hidden by zero round or pause");
    f.source.game(4);
    f.expect(State::MatchInProgress, "valid match report rejected");
    f.source.game({}, 1, false);
    f.expect(State::MissingStage, "missing stage inherited the previous value");
    f.source.game(0);
    f.expect(State::BeforeMatch, "explicit zero stage");
    f.source.game(1);
    f.expect(State::Preparation, "preparation");
    f.source.game(2);
    f.expect(State::SelfCheck, "self-check");
    f.source.game(3);
    f.expect(State::Countdown, "five-second countdown");
    f.source.game(4);
    f.expect(State::MatchInProgress, "match after countdown");
    f.source.game(5);
    f.expect(State::Settlement, "settlement");
    for (auto stage : {6u, 260u, std::numeric_limits<std::uint32_t>::max()}) {
        f.source.game(stage);
        f.expect(State::UnknownStage, "unknown or truncated stage");
    }
    f.source.game(4, 2, true);
    f.expect(State::Paused, "new round ignored pause");
    f.source.game(4, 2, false);
    f.expect(State::MatchInProgress, "explicit unpause");
    f.source.game(4, 2, {});
    f.expect(State::MissingPause, "missing pause inherited false");
    f.source.game(4, {});
    f.expect(State::MissingRound, "missing round inherited last known round");
    f.source.game(4, 0);
    f.expect(State::MissingRound, "round zero");
    f.source.game(3, 3);
    f.expect(State::Countdown, "previous round survived transition");
    f.source.game(4, 3);
    f.expect(State::MatchInProgress, "new match with still-fresh identity");
}

void freshness()
{
    Fixture f;
    f.connect();
    f.source.identity(1);
    f.expect(State::MissingGame, "no game report");
    f.source.game(4, 1, false, 1000);
    f.expect(State::ExpiredGame, "queued game report at one second");
    f.source.game(3, 1, false, 1000);
    f.expect(State::ExpiredGame, "expired countdown still took priority");
    f.source.identity(1, 3000);
    f.source.game(4);
    f.expect(State::ExpiredIdentity, "queued identity at three seconds");
    f.source.identity(1);
    f.expect(State::MatchInProgress, "recovery from queued identity");

    Fixture blue(101);
    blue.connect();
    blue.source.identity(101, 2400);
    blue.source.game(4);
    f.source.game(4, 1, false, 400);
    f.expect(State::MatchInProgress, "premature game expiry");
    blue.expect(State::MatchInProgress, "premature identity expiry");
    QThread::msleep(650); // No event processing. The periodic refresh has not run.
    require(!f.session.basicState().game.stale && !blue.session.basicState().robotStatic.stale,
            "test did not isolate delayed timer");
    f.expect(State::ExpiredGame, "stale game accepted before timer callback");
    blue.expect(State::ExpiredIdentity, "stale identity accepted before timer callback");
    QCoreApplication::processEvents();
    f.expect(State::ExpiredGame, "game expiry after refresh");
    blue.expect(State::ExpiredIdentity, "identity expiry after refresh");
    f.source.game(4);
    blue.source.identity(101);
    blue.source.game(4);
    f.expect(State::MatchInProgress, "fresh game did not restore preconditions");
    blue.expect(State::MatchInProgress, "fresh identity did not restore preconditions");
}

void lifecycle()
{
    Fixture f;
    f.expect(State::Stopped, "initially stopped");
    f.session.start();
    f.expect(State::WaitingForConnection, "connecting");
    f.source.link(ConnectionState::Subscribing);
    f.source.identity(1);
    f.source.game(4);
    f.expect(State::WaitingForConnection, "accepted data before subscription readiness");
    f.source.link(ConnectionState::Connected);
    f.expect(State::MissingIdentity, "pre-subscription identity survived");
    f.source.identity(1);
    f.expect(State::MissingGame, "pre-subscription game survived");
    f.source.game(4);
    f.expect(State::MatchInProgress, "initial match");
    f.source.link(ConnectionState::RetryWaiting);
    f.expect(State::WaitingForConnection, "retry retained previous state");
    f.source.link(ConnectionState::Connected);
    f.expect(State::MissingIdentity, "reconnect retained identity");
    f.source.identity(1);
    f.expect(State::MissingGame, "reconnect retained game");
    f.source.game(4);
    f.expect(State::MatchInProgress, "fresh reports after reconnect");
    f.session.stop();
    f.expect(State::Stopped, "stopped session");
    f.session.configureIdentity(101, QStringLiteral("blue"), OperatorSeat::Heavy);
    f.connect();
    f.source.identity(1);
    f.expect(State::MissingIdentity, "red identity after switching to blue");
    f.source.identity(101);
    f.expect(State::MissingGame, "late game survived stop");
    f.source.game(4);
    f.expect(State::MatchInProgress, "blue session recovery");
    f.source.link(ConnectionState::Disconnected);
    f.expect(State::Stopped, "transport disconnect");
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        seatAndIdentity();
        matchStages();
        freshness();
        lifecycle();
        std::cout << "Heavy control match preconditions passed\n";
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
