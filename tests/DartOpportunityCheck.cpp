// AT-014/015/016/051. Rules §5.7.3 and §6.6, communication §2.2.3.
#include "application/ClientSession.h"
#include "domain/MatchClock.h"
#include "protocol/BasicCodec.h"
#include <QCoreApplication>
#include <QThread>
#include <cstdint>
#include <iostream>
#include <optional>
#include <stdexcept>
#include <string>

namespace {
using namespace rm27;
using namespace rm27::domain;
using Count = std::optional<unsigned>;

void check(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

class Feed final : public application::IDataSource {
public:
    void link(ConnectionState state) { emit connectionChanged(state, QStringLiteral("test")); }
    void start() override { link(ConnectionState::Connected); }
    void stop() override {}
    void send(const BasicMessage &data, qint64 age = 0) { emit basicMessageReceived(data, age); }
    void identify(std::optional<std::uint32_t> id, qint64 age = 0)
    {
        RobotStaticData robot;
        robot.robot_id = id;
        robot.robot_type = 6;
        send(robot, age);
    }
};

struct Station {
    Feed feed;
    application::ClientSession session{feed};

    explicit Station(int id = 6, OperatorSeat seat = OperatorSeat::Commander)
    {
        session.configureIdentity(id, QStringLiteral("test"), seat);
        session.start();
    }

    Count count() const { return session.dartOpportunitiesGenerated(); }

    void game(const char *hex, Count expected, qint64 age = 0)
    {
        const auto packet = protocol::decode(QStringLiteral("GameStatus"), QByteArray::fromHex(hex));
        check(packet.message.has_value(), "GameStatus decode failed");
        feed.send(*packet.message, age);
        if (count() != expected) throw std::runtime_error(std::string("wrong count for GameStatus ") + hex);
    }
};

void clockReadings()
{
    check(!dartOpportunitiesGenerated(nullptr), "missing clock counted as zero");
    GameData game;
    game.stage_elapsed_sec = 240;
    for (unsigned stage : {0u, 1u, 2u, 3u, 5u, 6u, 255u}) {
        game.current_stage = stage;
        check(!dartOpportunitiesGenerated(&game), "non-battle clock accepted");
    }
    // Exhaust the valid match, including both sides of each grant.
    game.current_stage = 4;
    for (int sec = 0; sec < 420; ++sec) {
        game.stage_elapsed_sec = sec;
        const unsigned expected = (sec >= 30) + (sec >= 240);
        check(dartOpportunitiesGenerated(&game) == expected, "unexpected grant during match");
    }
    Station s;
    s.feed.identify(6);
    check(!s.count(), "identity fabricated a match clock");
    s.game("28043800", 0);             // Explicit zero, no round, pause or countdown.
    s.game("080128043000381d", 0);     // Round 1, elapsed 29, conflicting countdown 0.
    s.game("08012804381e", 1);
    s.game("08012804381e", 1);
    s.game("08012804381f", 1);
    s.game("0801280438ef014001", 1);   // Paused at 239.
    s.game("0801280438f0014001", 2);   // Referee advances the paused clock to 240.
    s.game("0801280438f0014001", 2);
    s.game("0801280438f1014000", 2);
    s.feed.send(DartSelectTargetStatusSync{5, 2});
    s.feed.send(DartSelectTargetStatusSync{5, 0});
    check(s.count() == 2u && !s.session.requestBusinessAction(), "gate consumed a grant or enabled control");
    s.game("280438ef01", 1);           // Corrections supersede the previous reading.
    s.game("2804381d", 0);
    s.game("280438a303", 2);           // 419
    s.game("280438a403", {});          // 420
    s.game("280438ffffffffffffffffff01", {}); // -1
    s.game("280438f001", 2);
    s.game("280430b401", {});          // Countdown 180, no elapsed time.
    s.game("280438f001", 2);
    s.game("38f001", {});              // No stage.
    s.game("280438f001", 2);
    s.game("280538f001", {});          // Settlement.
    s.feed.send(DartSelectTargetStatusSync{5, 2});
    s.game("280238f001", {});          // Gate open during self-test.
    s.game("0801280438f001", 2);
    s.game("080228043800", 0);         // Round 2.
}

void scopeAndRestart()
{
    for (auto seat : {OperatorSeat::Commander, OperatorSeat::Infantry, OperatorSeat::Heavy, OperatorSeat::Unspecified}) {
        for (int id : {3, 6, 8, 103, 106, 108}) {
            Station s(id, seat);
            s.game("280438f001", {});
            s.feed.identify(id);
            const bool allowed = seat == OperatorSeat::Commander && (id == 6 || id == 106);
            s.game("280438f001", allowed ? Count{2} : Count{});
        }
    }
    Station s(106);
    for (Count rejected : {Count{}, Count{0}, Count{6}, Count{108}}) {
        s.feed.identify(106);
        s.game("280438f001", 2);
        s.feed.identify(rejected);
        check(!s.count(), "missing or mismatched identity retained grants");
        s.game("280438f001", {});
    }
    s.feed.identify(106);
    s.game("280438f001", 2);
    s.feed.link(ConnectionState::RetryWaiting);
    check(!s.count(), "old grants visible while disconnected");
    s.feed.link(ConnectionState::Connected);
    s.feed.identify(106);
    check(!s.count(), "reconnect restored an old clock");
    s.game("2804381e", 1);
    s.session.stop();
    check(!s.count(), "stop retained grants");
    s.session.start();
    s.game("280438f001", {});
}

void expiry()
{
    Station red, blue(106);
    red.feed.identify(6);
    red.game("280438f001", {}, 1000);
    blue.feed.identify(106, 3000);
    blue.game("280438f001", {});

    // Block the event loop so both stale flags still lag the actual ages.
    red.game("280438ef014001", 1, 700);
    blue.feed.identify(106, 2700);
    blue.game("280438f001", 2);
    QThread::msleep(350);
    check(!red.session.basicState().game.stale && !blue.session.basicState().robotStatic.stale,
          "fixture did not exercise a delayed timer");
    check(!red.count() && !blue.count(), "a read trusted an expired clock or identity between timer ticks");
    red.game("280438f001", 2);
    blue.feed.identify(106);
    blue.game("2804381d", 0);
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        clockReadings();
        scopeAndRestart();
        expiry();
        std::cout << "Dart opportunity checks passed\n";
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
