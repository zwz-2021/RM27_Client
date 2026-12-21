// AT-008/011/051. Feed literal §2.2.30 payloads without MQTT or a simulator.
#include "application/ClientSession.h"
#include "protocol/BasicCodec.h"
#include <QCoreApplication>
#include <QEventLoop>
#include <QThread>
#include <QTimer>
#include <cstdint>
#include <iostream>
#include <limits>
#include <optional>
#include <stdexcept>
#include <string>

namespace {
using namespace rm27;
using namespace rm27::domain;
using Code = std::optional<std::uint32_t>;

void check(bool condition, const char *message)
{
    if (!condition) throw std::runtime_error(message);
}

class Feed final : public application::IDataSource {
public:
    void link(ConnectionState state) { emit connectionChanged(state, QStringLiteral("test")); }
    void start() override { link(ConnectionState::Connected); }
    void stop() override { send(DartSelectTargetStatusSync{5, 2}); } // Late delivery during teardown.
    void send(const BasicMessage &message, qint64 age = 0) { emit basicMessageReceived(message, age); }

    void identify(Code id, qint64 age = 0, unsigned type = 6)
    {
        RobotStaticData robot;
        robot.robot_id = id;
        robot.robot_type = type;
        send(robot, age);
    }

    bool wire(const char *hex, qint64 age = 0)
    {
        const auto result = protocol::decode(QStringLiteral("DartSelectTargetStatusSync"), QByteArray::fromHex(hex));
        if (result.message) send(*result.message, age);
        else emit diagnosticReceived(result.error);
        return result.message.has_value();
    }
};

struct Station {
    Feed feed;
    application::ClientSession session{feed};
    const BasicState &state = session.basicState();
    const BasicSample<DartSelectTargetStatusSync> &dart = state.dartStatus;
    int changes = 0;
    QObject observer;

    explicit Station(int id = 6, OperatorSeat seat = OperatorSeat::Commander)
    {
        session.configureIdentity(id, QStringLiteral("offline"), seat);
        session.start();
        QObject::connect(&session, &application::ClientSession::basicStateChanged, &observer, [this] { ++changes; });
    }

    bool cleared() const { return !dart.value && !dart.stale && dart.receivedAtMs == -1; }

    void reject()
    {
        const int before = changes;
        check(cleared() && feed.wire("08051002") && cleared() && changes == before,
              "dart data survived invalidation or arrived outside its scope");
    }

    void expect(Code target, Code gate, bool stale = false) const
    {
        check(dart.value && dart.value->target_id == target && dart.value->open == gate && dart.stale == stale,
              "wrong target, gate, presence or expiry");
    }

    void accept(const char *hex, Code target, Code gate, qint64 age = 0)
    {
        const int before = changes;
        check(feed.wire(hex, age) && changes == before + 1, "expected one change per valid report");
        expect(target, gate, age >= 3000);
    }
};

void access()
{
    for (auto seat : {OperatorSeat::Commander, OperatorSeat::Infantry, OperatorSeat::Heavy, OperatorSeat::Unspecified}) {
        for (int id : {-1, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 46, 56, 101, 102, 103, 104, 105, 106,
                       107, 108, 109, 110, 111, 127, 0x0106, 0x016a}) {
            Station s(id, seat);
            const bool commander = seat == OperatorSeat::Commander && (id == 6 || id == 106);
            check(domain::receivesDartStatus(seat, id) == commander && s.session.receivesDartStatus() == commander,
                  "P-007 local scope changed");
            s.reject();
            s.feed.identify(id, 0, commander ? 8 : 6); // A conflicting type cannot override the ID (P-003).
            if (!commander) {
                s.reject();
                continue;
            }
            check(s.cleared(), "identity supplied dart data");
            s.accept("08051002", 5, 2);
            check(!s.session.requestBusinessAction(), "an open gate granted transmission");
            for (Code wrong : {Code{}, Code{0}, Code{id == 6 ? 106u : 6u}, Code{8}, Code{108}, Code{127}}) {
                s.feed.identify(wrong);
                s.reject();
                s.feed.identify(id);
                check(s.cleared(), "matching ID restored previous target");
                s.accept("1001", {}, 1);
            }
            s.feed.identify(id, 3000);
            s.reject();
        }
    }
}

void replacement()
{
    Station s;
    s.feed.identify(6, 750);
    const auto ownerTime = s.state.robotStatic.receivedAtMs;
    s.accept("08011000", 1, 0);
    s.accept("0802", 2, {});
    s.accept("1002", {}, 2); // Gate code, not the request's boolean.
    s.accept("08031001", 3, 1);
    s.accept("080410021801", 4, 2);
    s.accept("1801", {}, {}); // No confirmation bit in this direction.
    s.accept("08001000", 0, 0);
    s.accept("1000", {}, 0);
    s.accept("08061003", 6, 3);
    s.accept("08ffffffff0f10ffffffff0f", 4294967295u, 4294967295u);
    s.accept("", {}, {});
    s.accept("0801100008051002", 5, 2, 500);
    check(s.state.robotStatic.receivedAtMs == ownerTime && s.state.robotStatic.value
          && s.state.robotStatic.value->robot_id == 6, "status refreshed or replaced identity");
    const auto at = s.dart.receivedAtMs;
    const int changes = s.changes;
    for (const char *bad : {"080210", "0a00", "1200", "0880808080100801", "1080808080101000", "08031002ff"}) {
        emit s.feed.diagnosticReceived({});
        check(!s.feed.wire(bad) && !s.session.diagnostic().isEmpty(), "malformed dart report not diagnosed");
        s.expect(5, 2);
        check(s.changes == changes && s.dart.receivedAtMs == at, "invalid report refreshed dart data");
    }
    s.accept("0800", 0, {});
}

void separateTopics()
{
    Station s(106);
    s.feed.identify(106);
    s.accept("08051002", 5, 2, 700);
    const auto at = s.dart.receivedAtMs;
    check(!s.state.sentryStatus.value && !s.state.sentryResults.latest.value && !s.state.event.value
          && s.state.eventHistory.empty(), "an open gate fabricated another topic");
    s.feed.send(SentryStatusSync{3, false, true}, 300);
    s.feed.send(SentryCtrlResult{7, 0}, 300);
    s.feed.send(EventData{9, std::string("1,5")}, 300);
    s.feed.send(EventData{10, {}}, 300);
    s.feed.identify(106);
    s.expect(5, 2);
    check(s.dart.receivedAtMs == at, "other reports refreshed dart data");
    const auto postureTime = s.state.sentryStatus.receivedAtMs;
    const auto resultTime = s.state.sentryResults.latest.receivedAtMs;
    const auto eventTime = s.state.event.receivedAtMs;
    const auto historySize = s.state.eventHistory.size();
    s.accept("1000", {}, 0);
    s.accept("", {}, {});
    check(s.state.sentryStatus.value && s.state.sentryStatus.value->posture_id == 3
          && s.state.sentryStatus.receivedAtMs == postureTime && s.state.sentryResults.count == 1
          && s.state.sentryResults.latest.value && s.state.sentryResults.latest.value->result_code == 0
          && s.state.sentryResults.latest.receivedAtMs == resultTime && s.state.event.value
          && s.state.event.value->event_id == 10 && s.state.event.receivedAtMs == eventTime
          && s.state.eventHistory.size() == historySize, "dart status changed posture, result or event");
}

void expiry()
{
    Station red, blue(106);
    red.feed.identify(6);
    red.accept("1000", {}, 0, std::numeric_limits<qint64>::min());
    check(red.dart.receivedAtMs >= 0, "negative queue age affected arrival");
    for (qint64 delay : {qint64(2999), qint64(3000), std::numeric_limits<qint64>::max()}) {
        const auto lower = red.state.robotStatic.receivedAtMs - delay;
        red.accept("08051002", 5, 2, delay);
        const auto at = red.dart.receivedAtMs;
        red.feed.identify(6);
        check(lower <= at && at <= red.state.robotStatic.receivedAtMs - delay, "queue delay charged incorrectly");
    }
    red.accept("08041001", 4, 1, 2500);
    const auto at = red.dart.receivedAtMs;
    blue.feed.identify(106, 2500);
    blue.accept("1002", {}, 2);
    QEventLoop loop;
    bool reportExpired = false, ownerExpired = false;
    QObject::connect(&red.session, &application::ClientSession::basicStateChanged, &loop, [&] {
        reportExpired = red.dart.stale && !red.state.robotStatic.stale;
        if (reportExpired && ownerExpired) loop.quit();
    });
    QObject::connect(&blue.session, &application::ClientSession::basicStateChanged, &loop, [&] {
        ownerExpired = blue.state.robotStatic.stale && blue.cleared();
        if (reportExpired && ownerExpired) loop.quit();
    });
    QTimer::singleShot(2400, &loop, &QEventLoop::quit);
    loop.exec();
    check(reportExpired && ownerExpired && red.dart.receivedAtMs == at, "missing independent timer expiry");
    red.expect(4, 1, true);
    blue.reject();

    // No Qt timer delivery between these messages. The receive path must also notice a gap.
    red.feed.identify(6);
    red.accept("", {}, {}, 2500);
    blue.feed.identify(106, 2500);
    blue.accept("0802", 2, {});
    QThread::msleep(600);
    red.feed.identify(6);
    red.expect({}, {}, true);
    blue.feed.identify(106);
    check(blue.cleared(), "same ID after expiry revived an earlier target");
    blue.accept("1001", {}, 1);
}

void boundaries()
{
    Station s;
    s.feed.identify(6);
    s.accept("08031002", 3, 2, 600);
    const auto at = s.dart.receivedAtMs;
    GameData game;
    game.current_round = 1;
    game.current_stage = 4;
    game.stage_elapsed_sec = 200;
    s.feed.send(game);
    game.stage_elapsed_sec = 0;
    s.feed.send(game);
    s.feed.send(GameData{});
    game.current_round = 0;
    s.feed.send(game);
    s.expect(3, 2);
    check(s.dart.receivedAtMs == at, "non-round change refreshed dart status");
    for (unsigned round : {2u, 1u}) {
        game.current_round = round;
        s.feed.send(game);
        check(s.cleared(), "round change retained old target");
        s.accept("1001", {}, 1);
    }
    s.feed.link(ConnectionState::RetryWaiting);
    for (auto phase : {ConnectionState::Connecting, ConnectionState::Subscribing}) {
        s.reject();
        s.feed.link(phase);
        s.feed.identify(6);
    }
    s.reject();
    s.feed.link(ConnectionState::Connected);
    for (auto end : {ConnectionState::Disconnected, ConnectionState::Unavailable}) {
        s.reject();
        s.feed.identify(6);
        s.accept("08051000", 5, 0);
        s.feed.link(end);
        s.reject();
        s.session.start();
    }
    s.feed.identify(6);
    s.accept("08011002", 1, 2);
    s.session.stop();
    s.reject();
    s.session.configureIdentity(106, {}, OperatorSeat::Commander);
    s.session.start();
    s.feed.identify(6);
    s.reject();
    s.feed.identify(106);
    check(s.cleared(), "restarted seat inherited target");
    s.accept("1000", {}, 0);
}

void restartDuringDelivery()
{
    for (bool mismatchedId : {false, true}) {
        Station s;
        s.feed.identify(6);
        s.accept("08041002", 4, 2);
        int delivered = -1;
        const auto signal = mismatchedId ? &application::ClientSession::diagnosticChanged
                                         : &application::ClientSession::basicStateChanged;
        QObject::connect(&s.session, signal, &s.observer, [&] {
            if (delivered != -1) return;
            delivered = 0;
            if (mismatchedId) {
                check(s.cleared(), "mismatch exposed the old target to diagnostic observers");
                s.feed.link(ConnectionState::RetryWaiting);
                s.feed.link(ConnectionState::Connected);
            } else {
                s.expect(5, 2);
                s.session.stop();
                s.session.start();
            }
            s.reject();
            s.feed.identify(6);
            s.accept("1000", {}, 0);
            delivered = s.changes;
        });
        if (mismatchedId) s.feed.identify(106);
        else check(s.feed.wire("08051002"), "replacement trigger failed");
        check(delivered == s.changes && s.session.diagnostic().isEmpty(), "late notification after restart");
        s.expect({}, 0);
    }
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        access();
        replacement();
        separateTopics();
        expiry();
        boundaries();
        restartDuringDelivery();
        std::cout << "DartSelectTargetStatusSync session checks passed\n";
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
