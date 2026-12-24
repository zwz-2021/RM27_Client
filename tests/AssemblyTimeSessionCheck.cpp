// AT-008/013/014/015/016/046. Rules table 5-11, communication §2.2.3 and P-003.
#include "application/ClientSession.h"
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
using Limit = std::optional<unsigned>;
using Id = std::optional<std::uint32_t>;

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
    void identify(Id id, qint64 age = 0, Id type = 1)
    {
        RobotStaticData robot;
        robot.robot_id = id;
        robot.robot_type = type;
        send(robot, age);
    }
};

struct Station {
    Feed feed;
    application::ClientSession session{feed};

    explicit Station(int id, OperatorSeat seat = OperatorSeat::Heavy)
    {
        session.configureIdentity(id, QStringLiteral("test"), seat);
        session.start();
    }

    Limit limit() const { return session.assemblyDifficultyTimeLimit(); }

    void game(const char *hex, Limit expected, qint64 age = 0)
    {
        const auto packet = protocol::decode(QStringLiteral("GameStatus"), QByteArray::fromHex(hex));
        check(packet.message.has_value(), "invalid GameStatus fixture");
        feed.send(*packet.message, age);
        if (limit() != expected) throw std::runtime_error(std::string("wrong limit for GameStatus ") + hex);
    }
};

void ownership()
{
    for (auto seat : {OperatorSeat::Heavy, OperatorSeat::Infantry, OperatorSeat::Commander, OperatorSeat::Unspecified}) {
        for (int id : {0, 1, 3, 6, 101, 103, 106, 257}) {
            Station s(id, seat);
            s.game("2804383c", {}); // 60 seconds, identity still missing.
            s.feed.identify(id, 0, 6); // A valid ID takes precedence over a conflicting type.
            const bool heavy = seat == OperatorSeat::Heavy && (id == 1 || id == 101);
            check(s.limit() == (heavy ? Limit{2} : Limit{}), "wrong seat or ID scope");
            if (!heavy) continue;
            for (Id wrong : {Id{}, Id{0}, Id{id == 1 ? 101u : 1u}, Id{257}}) {
                s.feed.identify(wrong);
                check(!s.limit(), "type or previous identity replaced a missing or wrong ID");
                s.game("28043878", {});
                s.feed.identify(id, 0, {});
                check(s.limit() == 3u, "matching ID failed to restore the current clock");
            }
        }
    }
}

void independentReportsAndRestart(int id)
{
    Station s(id);
    s.feed.identify(id);
    check(!s.limit(), "identity fabricated a clock");
    s.game("0801280438b4014001", 4); // Round 1, paused at 180 seconds.
    TechCoreMotionStateSync core;
    core.maximum_difficulty_level = 2;
    s.feed.send(core);
    LogisticsData logistics;
    logistics.tech_level = 1;
    s.feed.send(logistics);
    const auto &state = s.session.basicState();
    check(state.techCoreMotionState.value && state.logistics.value && s.limit() == 4u,
          "reported maximum or prior success replaced the time limit");
    s.game("08012804383b4001", 1); // Paused correction to 59 seconds.
    check(state.techCoreMotionState.value && state.techCoreMotionState.value->maximum_difficulty_level == 2u
              && state.logistics.value && state.logistics.value->tech_level == 1u,
          "time correction changed independent reports");
    s.feed.send(TechCoreMotionStateSync{});
    check(s.limit() == 1u && !s.session.requestBusinessAction(), "empty report changed limit or granted control");
    s.game("0801280438b4014000", 4);
    s.game("080228043800", 1); // Round 2, explicit zero.
    check(!state.techCoreMotionState.value, "old core report survived a round change");
    logistics.tech_level = 4;
    s.feed.send(logistics);
    s.feed.send(core, 3000);
    check(state.logistics.value && state.logistics.value->tech_level == 4u
              && state.techCoreMotionState.stale && s.limit() == 1u,
          "fresh logistics or stale core report changed the new round's time limit");
    s.game("28043000", {}); // Countdown alone cannot replace elapsed time.
    s.game("28043878", 3);
    s.game("28053878", {}); // Settlement.
    s.game("2804383c", 2);
    s.feed.link(ConnectionState::RetryWaiting);
    check(!s.limit(), "old limit survived a disconnect");
    s.feed.identify(id);
    s.game("280438b401", {});
    s.feed.link(ConnectionState::Connected);
    check(!state.game.value && !state.robotStatic.value, "reconnect reused a clock or identity");
    s.game("28043878", {});
    s.feed.identify(id);
    check(s.limit() == 3u, "new connection did not recover");
    s.session.stop();
    check(!s.limit(), "stop retained a limit");
    s.session.start();
    s.feed.identify(id);
    check(!s.limit(), "restart reused an old clock");
    s.game("28043800", 1);
}

void expiry()
{
    Station red(1), blue(101);
    red.feed.identify(1);
    red.game("280438b401", {}, 1000);
    blue.feed.identify(101, 3000);
    blue.game("28043878", {});

    // Withhold timer delivery. Both fixtures cross their respective deadlines during the sleep.
    red.game("280438b4014001", 4, 600);
    blue.feed.identify(101, 2600);
    blue.game("28043878", 3);
    QThread::msleep(450);
    check(!red.session.basicState().game.stale && !blue.session.basicState().robotStatic.stale,
          "expiry fixture unexpectedly processed a timer");
    check(!red.limit() && !blue.limit(), "read ignored original arrival times between timer ticks");
    red.game("2804383c", 2);
    blue.game("2804383c", {});
    blue.feed.identify(101);
    check(blue.limit() == 2u, "fresh identity failed to restore a fresh clock");
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        ownership();
        for (int id : {1, 101}) independentReportsAndRestart(id);
        expiry();
        std::cout << "PASS: assembly time for both heavy seats, independent reports, restart and expiry.\n";
        return 0;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
