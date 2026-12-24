// AT-008/011/014/047. Literal §2.2.22 reports through an independent source.
#include "application/ClientSession.h"
#include "protocol/BasicCodec.h"
#include <QCoreApplication>
#include <QEventLoop>
#include <QThread>
#include <QTimer>
#include <array>
#include <cstdint>
#include <iostream>
#include <limits>
#include <optional>
#include <stdexcept>

namespace {
using namespace rm27;
using namespace rm27::domain;
using Code = std::optional<std::uint32_t>;
using Fields = std::array<Code, 8>;
constexpr auto full = "080410031801200028013002382d400f";
constexpr Fields all{4, 3, 1, 0, 1, 2, 45, 15};

void check(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

class Feed final : public application::IDataSource {
public:
    void link(ConnectionState state) { emit connectionChanged(state, QStringLiteral("test")); }
    void start() override { link(ConnectionState::Connected); }
    void stop() override { send(TechCoreMotionStateSync{}); } // Last callback during teardown.
    void send(const BasicMessage &message, qint64 age = 0) { emit basicMessageReceived(message, age); }

    void identify(Code id, qint64 age = 0, Code type = 1)
    {
        RobotStaticData identity;
        identity.robot_id = id;
        identity.robot_type = type;
        send(identity, age);
    }

    bool wire(const QByteArray &hex, qint64 age = 0)
    {
        const auto result = protocol::decode(QStringLiteral("TechCoreMotionStateSync"), QByteArray::fromHex(hex));
        if (result.message) send(*result.message, age);
        else emit diagnosticReceived(result.error);
        return result.message.has_value();
    }
};

struct Station {
    Feed feed;
    application::ClientSession session{feed};
    const BasicState &state = session.basicState();
    const BasicSample<TechCoreMotionStateSync> &core = state.techCoreMotionState;
    int changes = 0;
    QObject observer;

    explicit Station(int id = 1, OperatorSeat seat = OperatorSeat::Heavy)
    {
        session.configureIdentity(id, QStringLiteral("offline"), seat);
        session.start();
        QObject::connect(&session, &application::ClientSession::basicStateChanged, &observer, [this] { ++changes; });
    }

    bool cleared() const { return !core.value && !core.stale && core.receivedAtMs == -1; }

    void reject()
    {
        const int before = changes;
        check(cleared() && feed.wire(full) && cleared() && before == changes, "unexpected sample or notification");
    }

    void expect(const Fields &expected, bool stale = false) const
    {
        check(core.value && core.stale == stale, "wrong receipt or freshness");
        const auto &v = *core.value;
        const Fields actual{v.maximum_difficulty_level, v.basic_state, v.putin_state, v.move_state,
                            v.rotate_state, v.enemy_core_status, v.remain_time_all, v.remain_time_step};
        check(actual == expected, "wrong tech core value or field presence");
    }

    void accept(const QByteArray &hex, const Fields &expected, qint64 age = 0)
    {
        const int before = changes;
        check(feed.wire(hex, age) && changes == before + 1, "expected one update per report");
        expect(expected, age >= 3000);
    }
};

void access()
{
    for (auto seat : {OperatorSeat::Unspecified, OperatorSeat::Infantry, OperatorSeat::Heavy, OperatorSeat::Commander}) {
        for (int id : {-1, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 100, 101, 102, 103, 104, 105, 106,
                       107, 108, 109, 110, 111, 201, 257, 357}) {
            Station s(id, seat);
            const bool allowed = seat == OperatorSeat::Heavy && (id == 1 || id == 101);
            check(s.session.receivesTechCoreMotionState() == allowed, "wrong local seat scope");
            s.reject();
            s.feed.identify(id, 0, allowed ? 6 : 1); // P-003: a type cannot replace an ID.
            if (!allowed) {
                s.reject();
                continue;
            }
            check(s.cleared(), "identity fabricated a reading");
            s.accept(full, all);
            check(!s.session.requestBusinessAction(), "motion status granted an operation");
            for (Code wrong : {Code{}, Code{0}, Code{id == 1 ? 101u : 1u}, Code{3}, Code{106}, Code{257}}) {
                s.feed.identify(wrong);
                s.reject();
                s.feed.identify(id, 0, {});
                check(s.cleared(), "matching ID restored an earlier reading");
                s.accept(full, all);
            }
            s.feed.identify(id, 3000);
            s.reject();
        }
    }
}

void replacement()
{
    Station s(101);
    s.feed.identify(101, 500);
    const auto ownerTime = s.state.robotStatic.receivedAtMs;
    // Every combination of omitted and explicit zero, including either timer alone.
    constexpr std::array<const char *, 8> zero{"0800", "1000", "1800", "2000", "2800", "3000", "3800", "4000"};
    for (unsigned mask = 0; mask < 256; ++mask) {
        QByteArray hex;
        Fields expected{};
        for (std::size_t i = 0; i < zero.size(); ++i) {
            if (!(mask & (1u << i))) continue;
            hex += zero[i];
            expected[i] = 0;
        }
        s.accept(full, all);
        s.accept(hex, expected);
    }
    s.accept("4801", {}); // Valid extension only.
    s.accept("0801 0805 1006 1807 2008 2809 300a 38ffffffff0f 408080808008",
             {5, 6, 7, 8, 9, 10, 0xffffffffu, 0x80000000u});
    s.accept(full, all, 500);
    const auto at = s.core.receivedAtMs;
    const int changes = s.changes;
    for (auto bad : {"080140", "08034200", "0a000801", "1080808080101003", "3800408080808010", "4001ff"}) {
        emit s.feed.diagnosticReceived({});
        check(!s.feed.wire(bad) && !s.session.diagnostic().isEmpty(), "missing bad packet diagnostic");
        s.expect(all);
        check(at == s.core.receivedAtMs && changes == s.changes, "bad packet refreshed motion status");
    }
    s.accept("0802", {2});
    check(s.state.robotStatic.receivedAtMs == ownerTime, "motion status refreshed identity");
}

void independentReports()
{
    Station s;
    s.feed.identify(1);
    s.accept(full, all, 800);
    const auto at = s.core.receivedAtMs;
    check(!s.state.event.value && !s.state.logistics.value && !s.state.game.value
          && !s.state.lastAssemblyResult && !s.state.receivedHeavyBufferEntry, "motion status fabricated context");
    LogisticsData logistics;
    logistics.tech_level = 2;
    s.feed.send(logistics);
    s.feed.send(EventData{14, {}});
    s.feed.send(EventData{15, "8"});
    s.feed.identify(1);
    s.expect(all);
    check(s.core.receivedAtMs == at, "event or logistics refreshed motion status");
    s.accept("0801", {1});
    s.accept("", {});
    check(s.state.logistics.value && s.state.logistics.value->tech_level == 2 && s.state.receivedHeavyBufferEntry
          && s.state.lastAssemblyResult == AssemblyResult::BufferExpired && s.state.eventHistory.size() == 2,
          "motion status changed the achieved level, buffer event or assembly result");
}

void expiry()
{
    Station red, blue(101);
    red.feed.identify(1);
    red.accept(full, all, std::numeric_limits<qint64>::min());
    check(red.core.receivedAtMs >= 0, "negative age changed reception time");
    for (auto age : {qint64(2999), qint64(3000), std::numeric_limits<qint64>::max()}) {
        const auto lower = red.state.robotStatic.receivedAtMs - age;
        red.accept(full, all, age);
        const auto at = red.core.receivedAtMs;
        red.feed.identify(1);
        check(lower <= at && at <= red.state.robotStatic.receivedAtMs - age, "wrong waiting time");
    }
    red.accept(full, all, 2500);
    const auto at = red.core.receivedAtMs;
    blue.feed.identify(101, 2500);
    blue.accept(full, all);
    QEventLoop loop;
    bool sampleExpired = false, identityExpired = false;
    QObject::connect(&red.session, &application::ClientSession::basicStateChanged, &loop, [&] {
        sampleExpired = red.core.stale && !red.state.robotStatic.stale;
        if (sampleExpired && identityExpired) loop.quit();
    });
    QObject::connect(&blue.session, &application::ClientSession::basicStateChanged, &loop, [&] {
        identityExpired = blue.state.robotStatic.stale && blue.cleared();
        if (sampleExpired && identityExpired) loop.quit();
    });
    QTimer::singleShot(2400, &loop, &QEventLoop::quit);
    loop.exec();
    red.expect(all, true);
    check(sampleExpired && identityExpired && red.core.receivedAtMs == at,
          "timer did not independently expire sample or identity");
    blue.reject();

    // Block Qt timer delivery. A same-ID refresh must not bridge an identity gap.
    Station refreshed;
    refreshed.feed.identify(1, 2500);
    refreshed.accept(full, all);
    red.feed.identify(1);
    red.accept("", {}, 2500);
    blue.feed.identify(101, 2500);
    blue.accept(full, all);
    QThread::msleep(600);
    refreshed.feed.identify(1);
    check(refreshed.cleared(), "same ID revived a report across an expired identity");
    red.feed.identify(1);
    red.expect({}, true);
    const int before = blue.changes;
    check(blue.feed.wire("0802") && blue.changes == before + 1 && blue.state.robotStatic.stale && blue.cleared(),
          "a new report accepted or hid an expired identity between timer ticks");
    blue.feed.identify(101);
    blue.accept("0802", {2});
}

void lifecycle()
{
    Station s;
    s.feed.identify(1);
    s.accept(full, all, 700);
    const auto at = s.core.receivedAtMs;
    GameData game;
    game.current_round = 1;
    game.stage_elapsed_sec = 42;
    s.feed.send(game);
    game.stage_elapsed_sec = 0;
    s.feed.send(game);
    s.feed.send(GameData{});
    game.current_round = 0;
    s.feed.send(game);
    s.expect(all);
    check(s.core.receivedAtMs == at, "clock corrections refreshed motion status");
    for (auto round : {2u, 1u}) {
        game.current_round = round;
        s.feed.send(game);
        check(s.cleared(), "different known round inherited motion status");
        s.accept(full, all);
    }
    for (auto phase : {ConnectionState::RetryWaiting, ConnectionState::Connecting, ConnectionState::Subscribing}) {
        s.feed.link(phase);
        s.feed.identify(1);
        s.reject();
    }
    s.feed.link(ConnectionState::Connected);
    for (auto end : {ConnectionState::Disconnected, ConnectionState::Unavailable}) {
        s.reject();
        s.feed.identify(1);
        s.accept(full, all);
        s.feed.link(end);
        s.reject();
        s.session.start();
    }
    s.feed.identify(1);
    s.accept(full, all);
    const int before = s.changes;
    s.session.stop();
    check(s.changes == before + 1, "late callback during stop");
    s.reject();
    s.session.configureIdentity(101, {}, OperatorSeat::Heavy);
    s.session.start();
    s.feed.identify(1);
    s.reject();
    s.feed.identify(101);
    check(s.cleared(), "new seat inherited motion status");
    s.accept("", {});
}

void restartDuringDelivery()
{
    for (bool mismatch : {false, true}) {
        Station s;
        s.feed.identify(1);
        s.accept(full, all);
        int delivered = -1;
        const auto signal = mismatch ? &application::ClientSession::diagnosticChanged
                                     : &application::ClientSession::basicStateChanged;
        QObject::connect(&s.session, signal, &s.observer, [&] {
            if (delivered != -1) return;
            delivered = 0;
            if (mismatch) {
                check(s.cleared(), "diagnostic exposed a reading under the wrong identity");
                s.feed.link(ConnectionState::RetryWaiting);
                s.feed.link(ConnectionState::Connected);
            } else {
                s.expect({3});
                s.session.stop();
                s.session.start();
            }
            s.reject();
            s.feed.identify(1);
            s.accept("0800", {0});
            delivered = s.changes;
        });
        if (mismatch) s.feed.identify(101);
        else check(s.feed.wire("0803"), "missing replacement");
        check(delivered == s.changes && s.session.diagnostic().isEmpty(), "old notification after restart");
        s.expect({0});
    }
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        access();
        replacement();
        independentReports();
        expiry();
        lifecycle();
        restartDuringDelivery();
        std::cout << "TechCoreMotionStateSync session checks passed\n";
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
