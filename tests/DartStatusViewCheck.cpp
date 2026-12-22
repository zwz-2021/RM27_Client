// AT-008/011/014/015/016/051/057. Independent §2.2.3 and §2.2.30 samples through the session and Qt property.
#include "application/ClientSession.h"
#include "presentation/ClientViewModel.h"
#include "protocol/BasicCodec.h"
#include <QCoreApplication>
#include <QMetaProperty>
#include <QVariantMap>
#include <cstdint>
#include <iostream>
#include <optional>
#include <stdexcept>
#include <string>

namespace {
using namespace rm27;
using namespace rm27::domain;
using namespace Qt::StringLiterals;
using presentation::ClientViewModel;

void require(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

class Source final : public application::IDataSource {
public:
    void start() override { link(ConnectionState::Connected); }
    void stop() override {}
    void link(ConnectionState state) { emit connectionChanged(state, u"test"_s); }
    void send(const BasicMessage &message, qint64 age = 0) { emit basicMessageReceived(message, age); }

    void identity(std::optional<std::uint32_t> robot, qint64 age = 0)
    {
        RobotStaticData data;
        data.robot_id = robot;
        data.robot_type = robot ? 8 : 6; // The ID takes priority. A type alone cannot supply one.
        send(data, age);
    }

    bool receive(const QString &topic, const char *hex, qint64 age = 0)
    {
        const auto result = protocol::decode(topic, QByteArray::fromHex(hex));
        if (result.message) send(*result.message, age);
        else emit diagnosticReceived(result.error);
        return result.message.has_value();
    }

    bool report(const char *hex, qint64 age = 0)
    {
        return receive(u"DartSelectTargetStatusSync"_s, hex, age);
    }

    void game(const char *hex, qint64 age = 0)
    {
        require(receive(u"GameStatus"_s, hex, age), "valid game clock rejected");
    }
};

struct Station {
    Source source;
    application::ClientSession session{source};
    ClientViewModel view{session, RunMode::Simulation, {}, {}};
    QVariantMap previous, notified;
    int changes = 0;
    QObject observer;

    Station()
    {
        require(view.dartReading().isEmpty(), "unconfigured seat exposed the dart panel");
        QObject::connect(&view, &ClientViewModel::dartReadingChanged, &observer, [this] {
            ++changes;
            notified = view.dartReading();
        });
    }

    void expect(const QVariantMap &expected)
    {
        const auto actual = view.dartReading();
        require(actual == expected, "wrong dart values, availability or extra fields");
        for (auto it = expected.cbegin(); it != expected.cend(); ++it)
            require(actual.value(it.key()).metaType() == it.value().metaType(), "wrong dart property type");
        require(changes == int(previous != expected) && (!changes || notified == expected),
                "missing, premature or redundant dart notification");
        previous = actual;
        changes = 0;
    }

    void reading(const QString &state = u"未收到"_s, const QString &target = u"—"_s,
                 const QString &gate = u"—"_s, const QString &generated = u"累计产生未知"_s)
    {
        expect({{u"freshness"_s, state}, {u"attention"_s, state != u"未收到"_s && state != u"已收到"_s},
                {u"target"_s, target}, {u"gate"_s, gate}, {u"generated"_s, generated}});
    }

    void accept(const char *wire, const QString &target, const QString &gate, qint64 age = 0)
    {
        require(source.report(wire, age), "valid dart bytes rejected");
        reading(u"已收到"_s, target, gate);
    }

    void bind(int robot)
    {
        session.configureIdentity(robot, u"test"_s, OperatorSeat::Commander);
        reading();
        session.start();
        source.report("08051002");
        reading();
        source.identity(robot);
        reading();
    }
};

void visibility()
{
    const auto &meta = ClientViewModel::staticMetaObject;
    const auto property = meta.property(meta.indexOfProperty("dartReading"));
    require(property.isReadable() && !property.isWritable() && property.metaType().id() == QMetaType::QVariantMap
            && property.notifySignal() == QMetaMethod::fromSignal(&ClientViewModel::dartReadingChanged),
            "dartReading must be a read-only notifying map");
    for (auto seat : {OperatorSeat::Commander, OperatorSeat::Unspecified, OperatorSeat::Infantry, OperatorSeat::Heavy}) {
        for (int id : {1, 3, 6, 7, 8, 46, 56, 101, 103, 106, 107, 108, 0x0106, 0x016a}) {
            if (seat == OperatorSeat::Commander && (id == 6 || id == 106)) continue;
            Station s;
            s.session.configureIdentity(id, {}, seat);
            s.session.start();
            s.source.identity(id);
            s.source.game("280438f001");
            s.source.report("08031001");
            s.expect({});
        }
    }
    for (int id : {6, 106}) {
        Station s;
        s.bind(id);
        s.accept("08051002", u"基地末端移动目标"_s, u"已开启"_s);
        require(!s.session.requestBusinessAction(), "opening the gate enabled a business action");
        ClientViewModel official(s.session, RunMode::Official, {}, {});
        ClientViewModel preview(s.session, RunMode::Preview, {}, {});
        ClientViewModel invalid(s.session, std::nullopt, {}, {});
        const auto checkMode = [&] {
            require(official.dartReading() == s.view.dartReading() && preview.dartReading().isEmpty()
                    && invalid.dartReading().isEmpty(), "incorrect dart display mode");
        };
        checkMode();
        s.accept("08011000", u"前哨站"_s, u"关闭"_s);
        checkMode();
        s.source.game("280438f001");
        s.reading(u"已收到"_s, u"前哨站"_s, u"关闭"_s, u"累计产生 2 次"_s);
        checkMode();
        require(!s.session.requestBusinessAction(), "generated opportunities authorized a business action");
    }
}

void reports()
{
    Station s;
    s.bind(6);
    const auto absent = u"未提供"_s;
    const auto &sample = s.session.basicState().dartStatus;
    s.accept("", absent, absent);
    s.accept("08021001", u"基地固定目标"_s, u"开启中"_s);
    s.accept("0803", u"基地随机固定目标"_s, absent);
    s.accept("1002", absent, u"已开启"_s);
    s.accept("080410021801", u"基地随机移动目标"_s, u"已开启"_s);
    s.accept("1801", absent, absent); // No launch-confirmation field in this direction.
    s.accept("08001000", u"未知值 0"_s, u"关闭"_s);
    s.accept("08061003", u"未知值 6"_s, u"未知值 3"_s);
    s.accept("08ffffffff0f10feffffff0f", u"未知值 4294967295"_s, u"未知值 4294967294"_s);
    s.accept("1000", absent, u"关闭"_s, 900);
    const auto first = sample.receivedAtMs;
    s.accept("1000", absent, u"关闭"_s);
    require(sample.receivedAtMs > first, "identical report did not renew freshness");
    const auto at = sample.receivedAtMs;
    for (const char *bad : {"080210", "0a000803", "0801108080808010"}) {
        require(!s.source.report(bad) && !s.session.diagnostic().isEmpty() && sample.receivedAtMs == at,
                "malformed report lost its diagnostic or refreshed the panel");
        s.reading(u"已收到"_s, absent, u"关闭"_s);
    }
    s.accept("0801100008051002", u"基地末端移动目标"_s, u"已开启"_s);
}

void independentTopics()
{
    Station s;
    s.bind(106);
    s.source.send(SentryStatusSync{3, false, true});
    s.source.send(SentryCtrlResult{7, 0});
    const auto &event = s.session.basicState().event.value;
    s.source.send(EventData{9, std::string("1,5")});
    require(event && event->event_id == 9, "hit event was not delivered");
    s.source.send(EventData{10, {}});
    require(event && event->event_id == 10, "gate event was not delivered");
    s.reading();
    const auto posture = s.view.sentryReading();
    const auto result = s.view.sentryResultReading();
    const auto history = s.view.eventHistorySummary();
    s.accept("08011000", u"前哨站"_s, u"关闭"_s, 500);
    require(event && event->event_id == 10 && s.view.sentryReading() == posture && s.view.sentryResultReading() == result
            && s.view.eventHistorySummary() == history, "dart report rewrote unrelated displays");
    const auto at = s.session.basicState().dartStatus.receivedAtMs;
    s.source.send(SentryStatusSync{1, true, false});
    s.source.send(SentryCtrlResult{8, 1});
    s.source.send(EventData{9, std::string("2,4")});
    require(event && event->event_id == 9, "hit lost after dart status");
    s.reading(u"已收到"_s, u"前哨站"_s, u"关闭"_s);
    s.source.send(EventData{10, {}});
    require(event && event->event_id == 10, "gate event lost after dart status");
    s.reading(u"已收到"_s, u"前哨站"_s, u"关闭"_s);
    require(s.session.basicState().dartStatus.receivedAtMs == at, "unrelated reports renewed dart data");
}

void opportunities(int robot)
{
    Station s;
    s.bind(robot);
    const auto unknown = u"累计产生未知"_s;
    const auto zero = u"累计产生 0 次"_s;
    const auto one = u"累计产生 1 次"_s;
    const auto two = u"累计产生 2 次"_s;
    s.source.game("080128043800"); // Explicit zero before any target or gate report.
    s.reading(u"未收到"_s, u"—"_s, u"—"_s, zero);
    s.source.report("08011002", 500);
    const auto dartAt = s.session.basicState().dartStatus.receivedAtMs;
    const auto open = [&](const QString &count) {
        s.reading(u"已收到"_s, u"前哨站"_s, u"已开启"_s, count);
    };
    open(zero);
    const auto clock = [&](const char *wire, const QString &count, qint64 age = 0) {
        s.source.game(wire, age);
        open(count);
        require(s.session.basicState().dartStatus.receivedAtMs == dartAt, "clock refreshed gate status");
    };
    // Rules §5.7.3. Renewals, countdown changes and pauses within one band are silent.
    clock("28043000381d", zero);        // 29 s with conflicting countdown.
    clock("2804381e", one);
    clock("2804381f", one);
    clock("280438ef014001", one);      // Paused at 239 s.
    clock("280438f0014001", two, 500); // Corrected to 240 s while paused.
    const auto first = s.session.basicState().game.receivedAtMs;
    clock("280438f0014001", two);
    require(s.session.basicState().game.receivedAtMs > first, "same clock did not renew freshness");
    clock("280438f1014000", two);
    clock("280438ef01", one);
    clock("2804381d", zero);
    clock("280438a303", two);          // 419 s.
    for (const auto *wire : {"280438a403", "280438ffffffffffffffffff01", "280430b401",
                             "38f001", "280238f001", "280538f001", "28ff0138f001"}) {
        clock(wire, unknown);
        clock("280438f001", two);
    }
    clock("280438f001", unknown, 1000);
    clock("2804381e", one, 500);
    const auto gameAt = s.session.basicState().game.receivedAtMs;
    require(!s.source.receive(u"GameStatus"_s, "28043880"), "truncated clock accepted");
    open(one);
    s.source.report("08011000");
    s.reading(u"已收到"_s, u"前哨站"_s, u"关闭"_s, one);
    s.source.report("08011002", 3000);
    s.reading(u"已过期"_s, u"—"_s, u"—"_s, one);
    require(s.session.basicState().game.receivedAtMs == gameAt, "bad clock or gate renewed the clock");
    s.source.game("280438f001");
    s.reading(u"已过期"_s, u"—"_s, u"—"_s, two);
    s.source.report("08011002");
    open(two);
    s.source.game("080228043800"); // New round replaces both readings in a single notification.
    s.reading(u"未收到"_s, u"—"_s, u"—"_s, zero);
    s.source.identity(112 - robot);
    s.reading(u"身份不符"_s);
    s.source.game("08022804381e");
    s.reading(u"身份不符"_s);
    s.source.identity(robot);
    s.reading(u"未收到"_s, u"—"_s, u"—"_s, one);
    s.source.identity(robot, 3000);
    s.reading(u"身份已过期"_s);
    s.source.identity(robot);
    s.reading(u"未收到"_s, u"—"_s, u"—"_s, one);
    s.source.link(ConnectionState::RetryWaiting);
    s.reading();
    s.source.link(ConnectionState::Connected);
    s.source.game("280438f001");
    s.reading();
    s.source.identity(robot);
    s.reading(u"未收到"_s, u"—"_s, u"—"_s, two);
    s.session.stop();
    s.reading();
}

void lifecycle()
{
    Station s;
    s.bind(106);
    const auto fresh = [&] { s.accept("08011001", u"前哨站"_s, u"开启中"_s); };
    s.accept("08011001", u"前哨站"_s, u"开启中"_s, 2999);
    s.source.report("08051002", 3000);
    s.reading(u"已过期"_s);
    s.source.report("", 4000);
    s.reading(u"已过期"_s);
    fresh();
    GameData game;
    for (int round : {1, 0, 1, 2}) {
        game.current_round = round;
        s.source.send(game);
        if (round == 2) s.reading();
        else s.reading(u"已收到"_s, u"前哨站"_s, u"开启中"_s);
    }
    fresh();
    s.source.identity(std::nullopt);
    s.reading(u"缺少编号"_s);
    s.source.identity(6);
    s.source.report("1002");
    s.reading(u"身份不符"_s);
    s.source.identity(106);
    s.reading();
    fresh();
    s.source.identity(106, 3000);
    s.reading(u"身份已过期"_s);
    s.source.identity(106);
    s.reading();
    fresh();
    s.source.link(ConnectionState::RetryWaiting);
    s.reading();
    s.source.link(ConnectionState::Connected);
    s.source.report("1002");
    s.source.identity(106);
    s.reading();
    fresh();
    s.session.stop();
    s.reading();
    s.session.configureIdentity(106, {}, OperatorSeat::Unspecified);
    s.expect({});
    s.bind(6);
    fresh();
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        visibility();
        reports();
        independentTopics();
        for (int robot : {6, 106}) opportunities(robot);
        lifecycle();
        std::cout << "Dart status view checks passed\n";
        return 0;
    } catch (const std::exception &error) {
        std::cerr << "Dart status view check failed: " << error.what() << '\n';
        return 1;
    }
}
