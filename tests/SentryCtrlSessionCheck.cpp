// AT-008/011/014/035/050. Hand-written §2.2.32 receipts, no outgoing requests.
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
using Result = SentryCtrlResult;

void require(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

bool same(const Result &a, const Result &b)
{
    return a.command_id == b.command_id && a.result_code == b.result_code;
}

class Source final : public application::IDataSource {
public:
    void link(ConnectionState state) { emit connectionChanged(state, QStringLiteral("test")); }
    void start() override { link(ConnectionState::Connected); }
    void stop() override { send(Result{99, 99}); } // Last callback from the outgoing source.
    void send(const BasicMessage &message, qint64 age = 0) { emit basicMessageReceived(message, age); }

    void identity(std::optional<std::uint32_t> id, qint64 age = 0, unsigned type = 6)
    {
        RobotStaticData data;
        data.robot_id = id;
        data.robot_type = type;
        send(data, age);
    }

    bool wire(const char *hex, qint64 age = 0)
    {
        const auto packet = protocol::decode(QStringLiteral("SentryCtrlResult"), QByteArray::fromHex(hex));
        if (packet.message) send(*packet.message, age);
        else emit diagnosticReceived(packet.error);
        return packet.message.has_value();
    }
};

struct Fixture {
    Source source;
    ClientSession session{source};
    const BasicState &state = session.basicState();
    const BasicSample<Result> &latest = state.sentryResults.latest;
    int updates = 0;
    QObject observer;

    explicit Fixture(int id = 6, OperatorSeat seat = OperatorSeat::Commander)
    {
        session.configureIdentity(id, QStringLiteral("test"), seat);
        session.start();
        QObject::connect(&session, &ClientSession::basicStateChanged, &observer, [this] { ++updates; });
    }

    bool empty() const
    {
        return !latest.value && !latest.stale && latest.receivedAtMs == -1
            && state.sentryResults.count == 0 && state.sentryResults.history.empty();
    }

    void ignored()
    {
        const int before = updates;
        require(source.wire("08071000") && empty() && updates == before, "unexpected result without identity");
    }

    void receive(const char *hex = "08071000", Result expected = {7, 0}, qint64 age = 0)
    {
        const auto &results = state.sentryResults;
        const auto count = results.count;
        auto history = results.history;
        history.push_back(expected);
        if (history.size() > 5) history.pop_front();
        const int before = updates;
        require(source.wire(hex, age) && updates == before + 1 && results.count == count + 1,
                "valid result must advance count and notify once per arrival");
        require(latest.value && same(*latest.value, expected) && !latest.stale, "incorrect raw result");
        require(results.history.size() == history.size(), "unbounded or incomplete result history");
        for (std::size_t i = 0; i < history.size(); ++i)
            require(same(results.history[i], history[i]), "changed result order or optional fields");
    }
};

void admission()
{
    // P-007. A robot, legacy console or player-terminal identifier cannot stand in for a commander.
    for (int id : {-1, 0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 46, 56, 101, 102, 103, 104, 105, 106,
                   107, 108, 109, 110, 111, 127, 0x0106, 0x016a}) {
        for (auto seat : {OperatorSeat::Unspecified, OperatorSeat::Heavy, OperatorSeat::Infantry,
                          OperatorSeat::Commander}) {
            Fixture f(id, seat);
            const bool allowed = seat == OperatorSeat::Commander && (id == 6 || id == 106);
            require(receivesSentryCtrlResult(seat, id) == allowed
                    && f.session.receivesSentryCtrlResult() == allowed, "wrong local result scope");
            f.ignored();
            f.source.identity(id, 0, allowed ? 1 : 6); // P-003, a known ID wins over a conflicting type.
            if (!allowed) {
                f.ignored();
                continue;
            }
            require(f.empty() && !f.session.requestBusinessAction(), "identity fabricated a result or permission");
            const auto feedback = f.session.actionFeedback();
            f.receive();
            require(f.session.actionFeedback() == feedback && !f.session.requestBusinessAction(),
                    "unsolicited zero code became local business success");
            f.source.identity(id == 6 ? 106 : 6);
            f.ignored();
        }
    }
}

void reports()
{
    Fixture f;
    f.source.identity(6);
    const auto ownerAt = f.state.robotStatic.receivedAtMs;
    f.source.send(SentryStatusSync{2, true, true});
    require(f.empty(), "posture fabricated a result");
    const auto postureAt = f.state.sentryStatus.receivedAtMs;
    f.receive();
    f.receive(); // Same code and possibly the same timestamp, still separate arrivals.
    f.receive("0807", {7, {}});
    f.receive("1000", {{}, 0});
    f.receive("", {});
    f.receive("", {});
    f.receive("08001000", {0, 0});
    f.receive("08021001", {2, 1});
    f.receive("08ffffffff0f10ffffffff0f", {4294967295u, 4294967295u});
    f.receive("08031000080c1a020801108001", {12, 128});
    const auto &posture = f.state.sentryStatus;
    require(posture.value && posture.value->posture_id == 2 && posture.value->is_weakened == true
            && posture.value->is_powered == true && posture.receivedAtMs == postureAt
            && f.state.robotStatic.receivedAtMs == ownerAt && f.state.eventHistory.empty(),
            "results changed identity, posture or global events");

    const auto before = f.state.sentryResults;
    const int updates = f.updates;
    for (auto hex : {"0807ff", "080710", "0a0008071000", "080712001000", "08878080801008071000",
                     "08071080808080101000", "080710001a02ff"}) {
        emit f.source.diagnosticReceived({});
        require(!f.source.wire(hex) && !f.session.diagnostic().isEmpty() && f.updates == updates,
                "malformed result delivered or diagnostic missing");
    }
    f.source.send(SentryStatusSync{1, false, false});
    const auto &after = f.state.sentryResults;
    require(after.count == before.count && f.latest.value && same(*f.latest.value, {12, 128})
            && f.latest.receivedAtMs == before.latest.receivedAtMs && after.history.size() == 5,
            "bad packet or new posture changed recent results");
    for (std::size_t i = 0; i < before.history.size(); ++i)
        require(same(before.history[i], after.history[i]), "malformed result modified history");
    f.receive("1001", {{}, 1});
}

void timing()
{
    Fixture f, owner(106);
    f.source.identity(6);
    f.receive("0807", {7, {}}, std::numeric_limits<qint64>::min());
    require(f.latest.receivedAtMs >= 0, "negative age not clamped");
    const auto lower = f.state.robotStatic.receivedAtMs;
    f.receive("08081003", {8, 3}, 500);
    const auto at = f.latest.receivedAtMs;
    f.source.identity(6);
    require(lower <= at + 500 && at + 500 <= f.state.robotStatic.receivedAtMs, "queue delay lost or counted twice");

    owner.source.identity(106, 2500);
    owner.receive();
    // Let one identity expire while the other stays fresh for longer than the 3 s periodic window.
    QEventLoop loop;
    QTimer refresh;
    QObject::connect(&refresh, &QTimer::timeout, &loop, [&] { f.source.identity(6); });
    refresh.start(500);
    QTimer::singleShot(3200, Qt::PreciseTimer, &loop, &QEventLoop::quit);
    loop.exec();
    refresh.stop();
    require(owner.state.robotStatic.stale && owner.empty(), "timer did not clear results on identity expiry");
    require(!f.state.robotStatic.stale && f.latest.value && !f.latest.stale && same(*f.latest.value, {8, 3})
            && f.latest.receivedAtMs == at && f.state.sentryResults.count == 2
            && f.state.sentryResults.history.size() == 2, "silence expired or refreshed a triggered result");

    f.source.identity(6, 2500);
    owner.source.identity(106, 2500);
    owner.receive();
    QThread::msleep(600); // Withhold Qt timer dispatch across both identity deadlines.
    f.source.identity(6);
    require(f.empty(), "fresh replacement bridged a gap in identity");
    owner.source.send(Result{7, 0});
    require(owner.state.robotStatic.stale && owner.empty(), "late timer admitted a result with stale identity");
    owner.source.identity(106);
    owner.receive();
}

void lifecycle()
{
    Fixture f(106);
    f.source.identity(106);
    f.receive();
    const auto at = f.latest.receivedAtMs;
    GameData game;
    game.current_round = 1;
    f.source.send(game);
    f.source.send(GameData{});
    game.current_round = 0;
    f.source.send(game);
    require(f.state.sentryResults.count == 1 && f.latest.receivedAtMs == at, "partial game state reset results");
    for (unsigned number : {2u, 1u}) {
        game.current_round = number;
        f.source.send(game);
        require(f.empty(), "old result crossed a round change");
        f.receive();
    }
    const std::optional<std::uint32_t> wrong[] = {std::nullopt, 0, 6, 7, 107, 127};
    for (auto id : wrong) {
        f.source.identity(id);
        f.ignored();
        f.source.identity(106);
        require(f.empty(), "identity recovery resurrected a result");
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
    const int before = f.updates;
    f.session.stop();
    require(f.empty() && f.updates == before + 1, "stop callback delivered a result");
    f.ignored();
    f.session.configureIdentity(6, {}, OperatorSeat::Commander);
    f.session.start();
    f.source.identity(106);
    f.ignored();
    f.source.identity(6);
    require(f.empty(), "old result crossed a seat change");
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
            f.receive("08081009", {8, 9});
            after = f.updates;
        });
        if (diagnostic) f.source.identity(106);
        else f.source.send(Result{12, 0});
        require(replaced && after == f.updates && f.session.diagnostic().isEmpty()
                && f.state.sentryResults.count == 1 && f.latest.value && same(*f.latest.value, {8, 9}),
                "old callback modified or notified the replacement session");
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
        std::cout << "SentryCtrlResult session checks passed\n";
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
