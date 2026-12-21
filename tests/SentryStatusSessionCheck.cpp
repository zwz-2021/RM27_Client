// AT-008/014/049. An independent source supplies literal §2.2.28 reports.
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

namespace {
using namespace rm27;
using namespace rm27::domain;
using application::ClientSession;
using Status = SentryStatusSync;

void require(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

class Source final : public application::IDataSource {
public:
    void link(ConnectionState state) { emit connectionChanged(state, QStringLiteral("test")); }
    void start() override { link(ConnectionState::Connected); }
    void stop() override { send(Status{99, true, true}); } // Old delivery during shutdown.
    void send(const BasicMessage &value, qint64 age = 0) { emit basicMessageReceived(value, age); }

    void identity(std::optional<std::uint32_t> id, qint64 age = 0, unsigned type = 6)
    {
        RobotStaticData owner;
        owner.robot_id = id;
        owner.robot_type = type;
        send(owner, age);
    }

    bool wire(const char *hex, qint64 age)
    {
        const auto decoded = protocol::decode(QStringLiteral("SentryStatusSync"), QByteArray::fromHex(hex));
        if (decoded.message) send(*decoded.message, age);
        else emit diagnosticReceived(decoded.error);
        return decoded.message.has_value();
    }
};

struct Fixture {
    Source source;
    ClientSession session{source};
    const BasicState &state = session.basicState();
    const BasicSample<Status> &sample = state.sentryStatus;
    int updates = 0;
    QObject observer;

    explicit Fixture(int id = 6, OperatorSeat seat = OperatorSeat::Commander)
    {
        session.configureIdentity(id, QStringLiteral("test"), seat);
        session.start();
        QObject::connect(&session, &ClientSession::basicStateChanged, &observer, [this] { ++updates; });
    }

    bool empty() const { return !sample.value && !sample.stale && sample.receivedAtMs == -1; }

    void ignored()
    {
        const int before = updates;
        source.send(Status{2, false, true});
        require(empty() && before == updates, "report accepted without a connected, matching commander");
    }

    void expect(const Status &expected, bool stale = false) const
    {
        require(sample.value && sample.stale == stale && sample.value->posture_id == expected.posture_id
                && sample.value->is_weakened == expected.is_weakened
                && sample.value->is_powered == expected.is_powered, "incorrect fields, presence or freshness");
    }

    void receive(const char *hex = "080310001801", Status expected = {3, false, true}, qint64 age = 0)
    {
        const int before = updates;
        require(source.wire(hex, age) && updates == before + 1, "expected exactly one report notification");
        expect(expected, age >= 3000);
    }
};

void admission()
{
    // P-007 excludes the sentry robot, legacy player numbers and player-terminal IDs.
    for (int id : {-1, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 46, 56, 101, 102, 103, 104, 105, 106,
                   107, 108, 109, 110, 111, 127, 0x0106, 0x016a}) {
        for (auto seat : {OperatorSeat::Unspecified, OperatorSeat::Heavy, OperatorSeat::Infantry,
                          OperatorSeat::Commander}) {
            Fixture f(id, seat);
            const bool allowed = seat == OperatorSeat::Commander && (id == 6 || id == 106);
            require(receivesSentryStatus(seat, id) == allowed && f.session.receivesSentryStatus() == allowed,
                    "incorrect seat or robot ID scope");
            f.ignored();
            f.source.identity(id, 0, allowed ? 1 : 6); // P-003 gives a known ID priority over a conflicting type.
            if (!allowed) {
                f.ignored();
                continue;
            }
            require(f.empty(), "matching static identity fabricated a posture");
            f.receive();
            require(!f.session.requestBusinessAction(), "receiving status granted a command");
            f.source.identity(id == 6 ? 106 : 6);
            f.ignored();
        }
    }
}

void reports()
{
    Fixture f;
    f.source.identity(6, 800);
    const auto staticAt = f.state.robotStatic.receivedAtMs;
    // All eight presence masks, including explicit false, empty input and both flags set.
    f.receive("080110011801", {1, true, true});
    f.receive("08001000", {0, false, {}});
    f.receive("1800", {{}, {}, false});
    f.receive("08021801", {2, {}, true});
    f.receive("1000", {{}, false, {}});
    f.receive("08ffffffff0f", {4294967295u, {}, {}});
    require(!f.sample.value->posture(), "unknown posture replaced by an official code");
    f.receive("10011800", {{}, true, false});
    f.receive("", {});
    require(f.state.robotStatic.value && f.state.robotStatic.receivedAtMs == staticAt
            && f.state.robotStatic.value->robot_id == 6,
            "status changed or refreshed the static identity");

    f.receive("080310001801", {3, false, true}, 500);
    const auto receivedAt = f.sample.receivedAtMs;
    const int updates = f.updates;
    for (const char *bad : {"0802ff", "1002", "18021800", "080110", "0a00", "088080808010"}) {
        emit f.source.diagnosticReceived({});
        require(!f.source.wire(bad, 0) && !f.session.diagnostic().isEmpty() && f.updates == updates,
                "malformed report delivered or diagnostic lost");
        f.expect({3, false, true});
    }
    f.source.send(RobotPerformanceSelectionSync{1, 2, 0});
    f.source.send(RuneStatusSync{2, 4, 7.25f});
    f.source.identity(6);
    f.expect({3, false, true});
    require(!f.state.performanceSelection.value && !f.state.rune.value && f.sample.receivedAtMs == receivedAt,
            "bad packet or unrelated topic changed a commander's sample");
    f.receive("0802", {2, {}, {}});
}

void timing()
{
    Fixture f;
    f.source.identity(6);
    f.receive("1001", {{}, true, {}}, std::numeric_limits<qint64>::min());
    require(f.sample.receivedAtMs >= 0, "negative age was not clamped");
    for (qint64 age : {qint64(2999), qint64(3000), std::numeric_limits<qint64>::max()}) {
        const auto earliest = f.state.robotStatic.receivedAtMs - age;
        f.receive("1800", {{}, {}, false}, age);
        const auto at = f.sample.receivedAtMs;
        f.source.identity(6);
        require(earliest <= at && at <= f.state.robotStatic.receivedAtMs - age, "queue delay not charged once");
    }
    f.receive();

    Fixture report, owner(106);
    report.source.identity(6);
    report.receive("", {}, 2500);
    const auto at = report.sample.receivedAtMs;
    owner.source.identity(106, 2500);
    owner.receive();
    QEventLoop loop;
    int expired = 0;
    QObject::connect(&report.session, &ClientSession::basicStateChanged, &loop, [&] {
        if (report.sample.stale && !report.state.robotStatic.stale) expired |= 1;
        if (expired == 3) loop.quit();
    });
    QObject::connect(&owner.session, &ClientSession::basicStateChanged, &loop, [&] {
        if (owner.state.robotStatic.stale && owner.empty()) expired |= 2;
        if (expired == 3) loop.quit();
    });
    QTimer::singleShot(2400, &loop, &QEventLoop::quit);
    loop.exec();
    require(expired == 3 && report.sample.receivedAtMs == at, "independent Qt timer expiry failed");
    report.expect({}, true);
    report.receive();
    owner.ignored();

    // Suppress timer dispatch. The next message must detect any gap itself.
    report.source.identity(6);
    report.receive("0801", {1, {}, {}}, 2500);
    owner.source.identity(106, 2500);
    owner.receive();
    QThread::msleep(600);
    report.source.identity(6);
    report.expect({1, {}, {}}, true);
    owner.source.identity(106);
    require(owner.empty(), "same ID revived a pre-gap report");
    owner.receive();
}

void lifecycle()
{
    Fixture f(106);
    f.source.identity(106);
    f.receive();
    const auto at = f.sample.receivedAtMs;
    GameData game;
    game.current_round = 1;
    f.source.send(game);
    game.current_stage = 4;
    game.stage_elapsed_sec = 300;
    f.source.send(game);
    game.stage_elapsed_sec = 0;
    f.source.send(game);
    f.source.send(GameData{});
    game.current_round = 0;
    f.source.send(game);
    f.expect({3, false, true});
    require(f.sample.receivedAtMs == at, "clock change or absent round refreshed status");
    for (unsigned number : {2u, 1u}) {
        game.current_round = number;
        f.source.send(game);
        require(f.empty(), "positive round change retained posture");
        f.receive();
    }
    const std::optional<std::uint32_t> wrong[] = {std::nullopt, 0, 6, 7, 107, 127};
    for (auto id : wrong) {
        f.source.identity(id);
        f.ignored();
        f.source.identity(106);
        require(f.empty(), "identity recovery resurrected an old report");
        f.receive();
    }
    f.source.identity(106, 3000);
    f.ignored();
    f.source.identity(106);
    f.receive();
    for (auto state : {ConnectionState::RetryWaiting, ConnectionState::Unavailable, ConnectionState::Disconnected}) {
        f.source.link(state);
        f.ignored();
        if (state == ConnectionState::RetryWaiting) {
            f.source.link(ConnectionState::Subscribing);
            f.source.identity(106);
            f.ignored();
            f.source.link(ConnectionState::Connected);
        } else {
            f.session.start();
        }
        f.ignored();
        f.source.identity(106);
        f.receive();
    }
    f.session.stop();
    f.ignored();
    f.session.configureIdentity(6, {}, OperatorSeat::Commander);
    f.session.start();
    f.source.identity(106);
    f.ignored();
    f.source.identity(6);
    require(f.empty(), "switching seats retained the previous report");
    f.receive();
}

void reentrantReplacement()
{
    for (bool diagnostic : {false, true}) {
        Fixture f;
        f.source.identity(6);
        f.receive();
        bool replaced = false;
        int after = -1;
        const auto signal = diagnostic ? &ClientSession::diagnosticChanged : &ClientSession::basicStateChanged;
        QObject::connect(&f.session, signal, &f.observer, [&] {
            if (replaced) return;
            replaced = true;
            if (diagnostic) {
                f.source.link(ConnectionState::RetryWaiting);
                f.source.link(ConnectionState::Connected);
            } else {
                f.session.stop();
                f.session.start();
            }
            f.ignored();
            f.source.identity(6);
            f.receive("1800", {{}, {}, false});
            after = f.updates;
        });
        if (diagnostic) f.source.identity(106);
        else f.source.send(Status{1, true, true});
        require(replaced && after == f.updates && f.session.diagnostic().isEmpty(),
                "old callback notified the replacement session");
        f.expect({{}, {}, false});
    }
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        admission();
        reports();
        timing();
        lifecycle();
        reentrantReplacement();
        std::cout << "SentryStatusSync session checks passed\n";
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
