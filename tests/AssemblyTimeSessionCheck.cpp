// AT-008/013/014/015/016/018/046. Rules table 5-11, communication §§2.2.3, 2.2.5 and P-003.
#include "application/ClientSession.h"
#include "domain/AssemblyPrerequisite.h"
#include "protocol/BasicCodec.h"
#include <QCoreApplication>
#include <QThread>
#include <array>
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
using Prior = AssemblyPrerequisite;
using Outcomes = std::array<std::optional<Prior>, 4>;
// Target levels 1 through 4. No access differs from an unknown success record.
constexpr Outcomes unavailable{};
constexpr Outcomes unknown{Prior::NotRequired, Prior::Unknown, Prior::Unknown, Prior::Unknown};
constexpr Outcomes afterOne{Prior::NotRequired, Prior::Met, Prior::NotMet, Prior::NotMet};
constexpr Outcomes afterTwo{Prior::NotRequired, Prior::Met, Prior::Met, Prior::NotMet};
constexpr Outcomes allMet{Prior::NotRequired, Prior::Met, Prior::Met, Prior::Met};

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

    void expectPrior(const Outcomes &expected, const char *step) const
    {
        for (std::uint32_t i = 0; i < expected.size(); ++i) {
            if (session.assemblyPrerequisite(i + 1) != expected[i])
                throw std::runtime_error(std::string(step) + ": wrong prerequisite for level " + std::to_string(i + 1));
        }
    }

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
            s.expectPrior(unavailable, "before identity");
            s.feed.identify(id, 0, 6); // A valid ID takes precedence over a conflicting type.
            const bool heavy = seat == OperatorSeat::Heavy && (id == 1 || id == 101);
            check(s.limit() == (heavy ? Limit{2} : Limit{}), "wrong seat or ID scope");
            s.expectPrior(heavy ? unknown : unavailable, "seat and ID");
            if (!heavy) continue;
            for (Id wrong : {Id{}, Id{0}, Id{id == 1 ? 101u : 1u}, Id{257}}) {
                s.feed.identify(wrong);
                s.expectPrior(unavailable, "wrong or missing ID");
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
    LogisticsData logistics;
    logistics.tech_level = 2;
    s.feed.send(logistics);
    s.expectPrior(afterTwo, "no clock or core");
    s.game("0801280438b4014001", 4); // Round 1, paused at 180 seconds.
    TechCoreMotionStateSync core;
    core.maximum_difficulty_level = 2;
    s.feed.send(core);
    logistics.tech_level = 3;
    s.feed.send(logistics);
    s.expectPrior(allMet, "higher success despite lower selectable level");
    for (Id raw : {Id{}, Id{0}, Id{5}, Id{UINT32_MAX}}) {
        logistics.tech_level = raw;
        s.feed.send(logistics);
        s.expectPrior(unknown, "missing or unrecognized success");
        const auto &stored = s.session.basicState().logistics.value;
        check(stored && stored->tech_level == raw, "raw success was changed");
        logistics.tech_level = 4;
        s.feed.send(logistics);
        s.expectPrior(allMet, "recovery");
    }
    logistics.tech_level = 1;
    s.feed.send(logistics);
    s.expectPrior(afterOne, "downward correction");
    const auto &state = s.session.basicState();
    check(state.techCoreMotionState.value && state.logistics.value && s.limit() == 4u,
          "reported maximum or prior success replaced the time limit");
    s.game("08012804383b4001", 1); // Paused correction to 59 seconds.
    check(state.techCoreMotionState.value && state.techCoreMotionState.value->maximum_difficulty_level == 2u
              && state.logistics.value && state.logistics.value->tech_level == 1u,
          "time correction changed independent reports");
    s.feed.send(TechCoreMotionStateSync{});
    s.expectPrior(afterOne, "same-round clock and core updates");
    check(s.limit() == 1u && !s.session.requestBusinessAction(), "empty report changed limit or granted control");
    s.game("0801280438b4014000", 4);
    s.game("080228043800", 1); // Round 2, explicit zero.
    s.expectPrior(unknown, "round advance");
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
    s.expectPrior(allMet, "stale core and settlement");
    s.game("0801", {});
    s.expectPrior(unknown, "rollback with fresh logistics");
    s.feed.send(logistics);
    s.game("2804383c", 2);
    s.feed.link(ConnectionState::Subscribing);
    s.expectPrior(unavailable, "subscriptions incomplete");
    s.feed.link(ConnectionState::RetryWaiting);
    s.expectPrior(unavailable, "disconnected");
    check(!s.limit(), "old limit survived a disconnect");
    s.feed.identify(id);
    s.game("280438b401", {});
    s.feed.link(ConnectionState::Connected);
    check(!state.game.value && !state.robotStatic.value, "reconnect reused a clock or identity");
    s.game("28043878", {});
    s.feed.identify(id);
    check(s.limit() == 3u, "new connection did not recover");
    s.expectPrior(unknown, "reconnected without logistics");
    s.feed.send(logistics);
    s.expectPrior(allMet, "reconnected with logistics");
    s.session.stop();
    s.expectPrior(unavailable, "stopped");
    check(!s.limit(), "stop retained a limit");
    s.session.start();
    s.feed.identify(id);
    s.expectPrior(unknown, "restart");
    check(!s.limit(), "restart reused an old clock");
    s.game("28043800", 1);
}

void logisticsByRound(int id)
{
    const bool heavy = id == 1 || id == 101;
    Station s(id, heavy ? OperatorSeat::Heavy : OperatorSeat::Infantry);
    s.feed.identify(id, 0, {});
    const auto &sample = s.session.basicState().logistics;
    const auto cleared = [&] { return !sample.value && !sample.stale && sample.receivedAtMs == -1; };
    const auto topic = QStringLiteral("GlobalLogisticsStatus");
    // §2.2.5 has no round number. Keep all four values until a different positive GameStatus round.
    const auto full = protocol::decode(topic, QByteArray::fromHex("08c10210818080808080801018042002"));
    const auto zeros = protocol::decode(topic, QByteArray::fromHex("08001800"));
    check(full.message && zeros.message, "invalid logistics fixture");
    s.game("0801280438b401", heavy ? Limit{4} : Limit{});
    s.feed.send(*full.message, 100);
    const auto received = sample.receivedAtMs;
    const auto unchanged = [&] {
        check(sample.value && !sample.stale && sample.receivedAtMs == received
                  && sample.value->remaining_economy == 321
                  && sample.value->total_economy_obtained == 9007199254740993ULL
                  && sample.value->tech_level == 4 && sample.value->encryption_level == 2,
              "same, absent or zero round changed logistics");
    };
    s.game("08012804383b4001", heavy ? Limit{1} : Limit{}); // Paused correction, same round.
    unchanged();
    for (const auto *game : {"4001", "0800"}) {
        s.game(game, {});
        unchanged();
    }
    s.game("0802", {});
    check(cleared(), "round advance retained prior logistics");
    // After the clear, no partial, mistyped or overflowing report may reintroduce level four.
    for (const auto *wire : {"1880", "1a001804", "18041a00", "188480808010", "0880808080101804",
                             "10808080808080808080021804", "22001804"}) {
        check(!protocol::decode(topic, QByteArray::fromHex(wire)).message, "accepted malformed logistics");
    }
    s.feed.send(*zeros.message);
    check(sample.value && !sample.stale && sample.value->remaining_economy == 0
              && !sample.value->total_economy_obtained && sample.value->tech_level == 0
              && !sample.value->encryption_level, "new round merged old fields or dropped explicit zero");
    s.feed.send(*full.message, 3000);
    check(sample.value && sample.stale, "queued logistics did not expire at three seconds");
    s.expectPrior(heavy ? unknown : unavailable, "expired on arrival");
    s.game("0801", {});
    check(cleared(), "round rollback retained expired logistics");
    s.feed.send(*full.message);
    check(sample.value && !sample.stale && sample.value->tech_level == 4, "rollback rejected new logistics");
    s.expectPrior(heavy ? allMet : unavailable, "new report after rollback");
    s.feed.identify(id > 100 ? id - 100 : id + 100);
    s.expectPrior(unavailable, "identity mismatch after success");
    check(cleared(), "wrong identity retained logistics");
    s.feed.send(*zeros.message);
    check(cleared(), "wrong identity accepted logistics");
    s.feed.identify(id);
    s.expectPrior(heavy ? unknown : unavailable, "identity restored");
    s.feed.send(*full.message);
    check(sample.value && !sample.stale, "fresh logistics not restored");
    s.feed.link(ConnectionState::RetryWaiting);
    check(cleared(), "disconnect retained logistics");
    s.feed.link(ConnectionState::Connected);
    s.feed.send(*full.message);
    s.feed.identify(id);
    check(cleared(), "reconnect reused logistics before identity");
    s.feed.send(*zeros.message);
    check(sample.value && sample.value->tech_level == 0, "reconnected seat ignored new logistics");
}

void expiry()
{
    Station red(1), blue(101);
    red.feed.identify(1);
    red.game("280438b401", {}, 1000);
    blue.feed.identify(101, 3000);
    blue.game("28043878", {});
    blue.expectPrior(unavailable, "identity expired on arrival");

    // Withhold timer delivery. Both fixtures cross their respective deadlines during the sleep.
    red.game("280438b4014001", 4, 600);
    blue.feed.identify(101, 2600);
    blue.game("28043878", 3);
    LogisticsData logistics;
    logistics.tech_level = 2;
    red.feed.send(logistics, 2600);
    blue.feed.send(logistics);
    red.expectPrior(afterTwo, "queued logistics still fresh");
    blue.expectPrior(afterTwo, "queued identity still fresh");
    QThread::msleep(450);
    check(!red.session.basicState().game.stale && !blue.session.basicState().robotStatic.stale,
          "expiry fixture unexpectedly processed a timer");
    check(!red.limit() && !blue.limit(), "read ignored original arrival times between timer ticks");
    check(!red.session.basicState().logistics.stale, "logistics fixture already marked stale");
    red.expectPrior(unknown, "logistics expired before timer");
    blue.expectPrior(unavailable, "identity expired before timer");
    red.game("2804383c", 2);
    blue.game("2804383c", {});
    logistics.tech_level = 4;
    blue.feed.send(logistics);
    blue.feed.identify(101);
    blue.expectPrior(afterTwo, "identity recovery did not preserve only the still-fresh logistics");
    check(blue.limit() == 2u, "fresh identity failed to restore a fresh clock");
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        ownership();
        for (int id : {1, 101}) independentReportsAndRestart(id);
        for (int id : {1, 101, 3, 103}) logisticsByRound(id);
        expiry();
        std::cout << "PASS: heavy assembly clock, prior success and round isolation on both teams.\n";
        return 0;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
