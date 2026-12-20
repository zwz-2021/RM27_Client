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
using Selection = RobotPerformanceSelectionSync;

void require(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

class Source final : public application::IDataSource {
public:
    void link(ConnectionState state) { emit connectionChanged(state, QStringLiteral("test")); }
    void start() override { link(ConnectionState::Connected); }
    void stop() override { send(Selection{99, 99, 99}); } // Late delivery during shutdown.
    void send(const BasicMessage &message, qint64 age = 0) { emit basicMessageReceived(message, age); }

    bool wire(const char *hex, qint64 age = 0)
    {
        const auto result = protocol::decode(QStringLiteral("RobotPerformanceSelectionSync"),
                                             QByteArray::fromHex(hex));
        if (result.message) send(*result.message, age);
        else emit diagnosticReceived(result.error);
        return result.message.has_value();
    }

    void identity(std::optional<std::uint32_t> id, qint64 age = 0, unsigned type = 3)
    {
        RobotStaticData data;
        data.robot_id = id;
        data.robot_type = type;
        data.performance_system_shooter = 2;
        data.performance_system_chassis = 1;
        send(data, age);
    }
};

struct Fixture {
    Source source;
    ClientSession session{source};
    const BasicState &state = session.basicState();
    const BasicSample<Selection> &sample = state.performanceSelection;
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
        source.send(Selection{1, 2, 0});
        require(empty() && updates == before, "selection accepted without seat, connection or identity");
    }

    void expect(const Selection &expected, bool stale = false) const
    {
        require(sample.value && sample.stale == stale && sample.value->shooter == expected.shooter
                && sample.value->chassis == expected.chassis
                && sample.value->sentry_control == expected.sentry_control, "incorrect selection or freshness");
    }

    void receive(const char *hex = "080110021800", Selection expected = {1, 2, 0}, qint64 age = 0)
    {
        const int before = updates;
        require(source.wire(hex, age) && updates == before + 1, "missing or duplicate selection update");
        expect(expected, age >= 3000);
    }
};

void admission()
{
    for (int id : {3, 4, 5, 103, 104, 105}) {
        Fixture f(id);
        require(f.session.receivesPerformanceSelection(), "infantry excluded");
        f.ignored();
        f.source.identity(id, 0, 1); // P-003: a conflicting heavy type cannot override a known ID.
        require(f.empty(), "static values created a selection");
        f.receive();
        require(!f.session.requestBusinessAction(), "selection enabled a business action");
        Fixture other(id, OperatorSeat::Unspecified);
        other.source.identity(id);
        require(!other.session.receivesPerformanceSelection(), "ID alone enabled selection");
        other.ignored();
    }
    for (int id : {-1, 0, 1, 2, 6, 7, 8, 9, 10, 11, 101, 102, 106, 107, 108, 109, 110, 111, 127}) {
        Fixture f(id);
        f.source.identity(id); // Matching ID and an infantry type still cannot grant this report.
        require(!f.session.receivesPerformanceSelection(), "non-infantry ID enabled selection");
        f.ignored();
    }
}

void replacement()
{
    Fixture f;
    f.source.identity(3, 800);
    f.source.send(RuneStatusSync{2, 4, 7.25f}, 700);
    const auto staticAt = f.state.robotStatic.receivedAtMs;
    const auto runeAt = f.state.rune.receivedAtMs;
    f.receive();
    f.receive("0800", {0, {}, {}});
    f.receive("10ffffffff0f", {{}, 4294967295u, {}});
    f.receive("1800", {{}, {}, 0});
    f.receive("1801", {{}, {}, 1});
    f.receive("080310001809", {3, 0, 9});
    f.receive("", {});
    require(f.state.robotStatic.receivedAtMs == staticAt && f.state.robotStatic.value
            && f.state.robotStatic.value->performance_system_shooter == 2
            && f.state.robotStatic.value->performance_system_chassis == 1
            && f.state.rune.receivedAtMs == runeAt && f.state.rune.value
            && f.state.rune.value->raw().average_rings == 7.25f, "selection changed another topic");

    f.receive("080110021800", {1, 2, 0}, 500);
    const auto at = f.sample.receivedAtMs;
    const int before = f.updates;
    for (const char *bad : {"080110", "12001002", "1881808080101800"}) {
        emit f.source.diagnosticReceived({});
        require(!f.source.wire(bad) && !f.session.diagnostic().isEmpty() && f.updates == before,
                "bad selection was accepted or lost its diagnostic");
        f.expect({1, 2, 0});
    }
    f.source.identity(3);
    f.source.send(RuneStatusSync{1, 0, 0.f});
    f.expect({1, 2, 0});
    require(f.sample.receivedAtMs == at, "bad packet or another topic refreshed selection");
    f.receive("0802", {2, {}, {}});
}

void timing()
{
    Fixture f;
    f.source.identity(3);
    f.receive("0801", {1, {}, {}}, std::numeric_limits<qint64>::min());
    require(f.sample.receivedAtMs >= 0, "negative age was not clamped");
    for (qint64 age : {qint64(2999), qint64(3000), std::numeric_limits<qint64>::max()}) {
        f.receive("1800", {{}, {}, 0}, age);
        const auto at = f.sample.receivedAtMs;
        f.source.identity(3);
        require(at <= f.state.robotStatic.receivedAtMs - age, "queue age not included");
    }
    f.receive();

    // Let real Qt ticks expire the report and its owner independently.
    Fixture report, owner;
    report.source.identity(3);
    report.receive("1000", {{}, 0, {}}, 2500);
    const auto at = report.sample.receivedAtMs;
    owner.source.identity(3, 2500);
    owner.receive();
    QEventLoop loop;
    int expired = 0;
    QObject::connect(&report.session, &ClientSession::basicStateChanged, &loop, [&] {
        if (report.sample.stale) expired |= 1;
        if (expired == 3) loop.quit();
    });
    QObject::connect(&owner.session, &ClientSession::basicStateChanged, &loop, [&] {
        if (owner.state.robotStatic.stale && owner.empty()) expired |= 2;
        if (expired == 3) loop.quit();
    });
    QTimer::singleShot(2400, &loop, &QEventLoop::quit);
    loop.exec();
    require(expired == 3 && report.sample.receivedAtMs == at, "independent timer expiry failed");
    report.expect({{}, 0, {}}, true);
    report.receive();
    owner.ignored();

    // No event dispatch. A matching ID after a gap must not revive its old report.
    report.source.identity(3);
    report.receive("0800", {0, {}, {}}, 2500);
    owner.source.identity(3, 2500);
    owner.receive();
    QThread::msleep(600);
    report.source.identity(3);
    report.expect({0, {}, {}}, true);
    owner.source.identity(3);
    require(owner.empty(), "same ID revived the pre-gap selection");
    owner.receive();
}

void lifecycle()
{
    Fixture f(103);
    f.source.identity(103);
    f.receive();
    const auto beforeRound = f.sample.receivedAtMs;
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
    f.expect({1, 2, 0});
    require(f.sample.receivedAtMs == beforeRound, "clock changes replaced or refreshed the selection");
    for (unsigned round : {2u, 1u}) {
        game.current_round = round;
        f.source.send(game);
        require(f.empty(), "positive round change retained selection");
        f.receive();
    }
    const std::optional<std::uint32_t> rejected[] = {std::nullopt, 0, 3, 104, 127};
    for (auto id : rejected) {
        f.source.identity(id);
        f.ignored();
        f.source.identity(103);
        require(f.empty(), "identity recovery restored selection");
        f.receive();
    }
    f.source.identity(103, 3000);
    f.ignored();
    f.source.identity(103);
    f.receive();
    for (auto state : {ConnectionState::RetryWaiting, ConnectionState::Unavailable, ConnectionState::Disconnected}) {
        f.source.link(state);
        f.ignored();
        if (state == ConnectionState::RetryWaiting) {
            f.source.link(ConnectionState::Subscribing);
            f.source.identity(103);
            f.ignored();
            f.source.link(ConnectionState::Connected);
        } else {
            f.session.start();
        }
        f.ignored();
        f.source.identity(103);
        f.receive();
    }
    f.session.stop();
    f.ignored();
    f.session.configureIdentity(3, {}, OperatorSeat::Infantry);
    f.session.start();
    f.source.identity(103);
    f.ignored();
    f.source.identity(3);
    require(f.empty(), "changing seats restored the previous selection");
    f.receive();
}

void interrupted()
{
    for (bool diagnostic : {false, true}) {
        Fixture f;
        f.source.identity(3);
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
            f.source.identity(3);
            f.receive("1002", {{}, 2, {}});
            after = f.updates;
        });
        if (diagnostic) f.source.identity(103);
        else f.source.send(Selection{2, 1, 1});
        require(replaced && f.updates == after && f.session.diagnostic().isEmpty(),
                "old callback notified the replacement session");
        f.expect({{}, 2, {}});
    }
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        admission();
        replacement();
        timing();
        lifecycle();
        interrupted();
        std::cout << "RobotPerformanceSelectionSync session checks passed\n";
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
