// AT-008/011/014/035/050/060. Read-only projection of independent §2.2.32 receipts.
#include "application/ClientSession.h"
#include "presentation/ClientViewModel.h"
#include "protocol/BasicCodec.h"
#include <QCoreApplication>
#include <QEventLoop>
#include <QMetaProperty>
#include <QTimer>
#include <QVariantMap>
#include <cstdint>
#include <iostream>
#include <optional>
#include <stdexcept>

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
    void stop() override { send(SentryCtrlResult{99, 99}); }
    void link(ConnectionState state) { emit connectionChanged(state, u"test"_s); }
    void send(const BasicMessage &message, qint64 age = 0) { emit basicMessageReceived(message, age); }

    void identity(std::optional<std::uint32_t> id, qint64 age = 0)
    {
        RobotStaticData data;
        data.robot_id = id;
        data.robot_type = id ? 7 : 6; // P-003. A type cannot override or replace an ID.
        send(data, age);
    }

    void report(const char *hex = "08071000", bool valid = true)
    {
        const auto packet = protocol::decode(u"SentryCtrlResult"_s, QByteArray::fromHex(hex));
        require(packet.message.has_value() == valid, "unexpected result decode");
        if (packet.message) send(*packet.message);
        else emit diagnosticReceived(packet.error);
    }
};

struct Fixture {
    Source source;
    application::ClientSession session{source};
    ClientViewModel view{session, RunMode::Simulation, {}, {}};
    int count = 0, changes = 0;
    QVariantList items;
    QVariantMap previous, notified;
    QObject observer;

    Fixture()
    {
        require(view.sentryResultReading().isEmpty(), "unconfigured seat shows results");
        QObject::connect(&view, &ClientViewModel::sentryResultReadingChanged, &observer, [this] {
            ++changes;
            notified = view.sentryResultReading();
        });
    }

    void expect(const QVariantMap &expected)
    {
        const auto actual = view.sentryResultReading();
        require(actual == expected, "wrong result readout, order, count or fields");
        for (auto it = expected.cbegin(); it != expected.cend(); ++it)
            require(actual.value(it.key()).metaType() == it.value().metaType(), "wrong readout type");
        for (const auto &item : actual.value(u"items"_s).toList()) {
            require(item.typeId() == QMetaType::QVariantMap, "result item must be a map");
            for (const auto &value : item.toMap())
                require(value.typeId() == QMetaType::QString, "result fields must be strings");
        }
        require(changes == int(expected != previous) && (!changes || notified == expected),
                "missing, premature or redundant result notification");
        previous = actual;
        changes = 0;
    }

    void reading(const QString &state = u"已收到"_s)
    {
        expect({{u"freshness"_s, state}, {u"attention"_s, state != u"未收到"_s && state != u"已收到"_s},
                {u"count"_s, QString::number(count)}, {u"items"_s, items}});
    }

    void cleared(const QString &state = u"未收到"_s)
    {
        count = 0;
        items.clear();
        reading(state);
    }

    void bind(int robot)
    {
        session.configureIdentity(robot, u"test"_s, OperatorSeat::Commander);
        cleared();
        session.start();
        source.report();
        cleared();
        source.identity(robot);
        cleared();
    }

    void receive(const char *hex = "08071000", const QString &command = u"7 · 进攻姿态"_s,
                 const QString &result = u"0 · 成功"_s, const QString &outcome = u"success"_s)
    {
        source.report(hex);
        ++count;
        items.prepend(QVariantMap{{u"command"_s, command}, {u"result"_s, result}, {u"outcome"_s, outcome}});
        if (items.size() > 5) items.removeLast();
        reading();
    }
};

void visibility()
{
    const auto &meta = ClientViewModel::staticMetaObject;
    const auto property = meta.property(meta.indexOfProperty("sentryResultReading"));
    require(property.isReadable() && !property.isWritable() && property.metaType().id() == QMetaType::QVariantMap
            && property.notifySignal() == QMetaMethod::fromSignal(&ClientViewModel::sentryResultReadingChanged),
            "sentryResultReading must be a read-only notifying map");
    for (int robot : {6, 106}) {
        Fixture f;
        f.bind(robot);
        require(!f.session.requestBusinessAction(), "commander gained business permission");
        const auto feedback = f.session.actionFeedback();
        f.receive();
        ClientViewModel official(f.session, RunMode::Official, {}, {});
        ClientViewModel preview(f.session, RunMode::Preview, {}, {});
        ClientViewModel invalid(f.session, std::nullopt, {}, {});
        const auto checkModes = [&] {
            require(official.sentryResultReading() == f.view.sentryResultReading()
                    && preview.sentryResultReading().isEmpty() && invalid.sentryResultReading().isEmpty(),
                    "wrong result visibility for mode");
        };
        checkModes();
        f.receive("08081001", u"8 · 防御姿态"_s, u"1 · 失败"_s, u"failure"_s);
        checkModes();
        require(f.session.actionFeedback() == feedback && !f.session.requestBusinessAction(),
                "receipt changed local feedback or permission");
    }
    for (auto seat : {OperatorSeat::Unspecified, OperatorSeat::Heavy, OperatorSeat::Infantry, OperatorSeat::Commander}) {
        for (int robot : {1, 3, 6, 7, 46, 56, 101, 103, 106, 107, 0x0106, 0x016a}) {
            if (seat == OperatorSeat::Commander && (robot == 6 || robot == 106)) continue;
            Fixture f;
            f.session.configureIdentity(robot, {}, seat);
            f.session.start();
            f.source.identity(robot);
            f.source.report();
            f.expect({});
        }
    }
}

void reports()
{
    Fixture f;
    f.bind(6);
    f.source.send(SentryStatusSync{2, true, false});
    f.cleared();
    const auto posture = f.view.sentryReading();
    f.receive("08011000", u"1 · 补血点补弹"_s);
    f.receive("08031000", u"3 · 远程补弹"_s);
    f.receive("08041000", u"4 · 远程回血"_s);
    f.receive("08051000", u"5 · 确认复活"_s);
    f.receive("08061000", u"6 · 确认花费金币复活"_s);
    for (int i = 0; i < 6; ++i) f.receive(); // Even when all five rows match, count still changes.
    f.receive("08081000", u"8 · 防御姿态"_s);
    f.receive("08091000", u"9 · 移动姿态"_s);
    f.receive("080a1000", u"10 · 强化进攻姿态"_s);
    f.receive("080b1000", u"11 · 强化防御姿态"_s);
    f.receive("08031000080c1a020801108001", u"12 · 强化移动姿态"_s, u"128 · 失败"_s, u"failure"_s);
    f.receive("08001000", u"0 · 无效指令"_s);
    f.receive("08021001", u"2 · 未定义指令"_s, u"1 · 失败"_s, u"failure"_s);
    f.receive("08ffffffff0f10ffffffff0f", u"4294967295 · 未知指令"_s, u"4294967295 · 失败"_s, u"failure"_s);
    f.receive("0807", u"7 · 进攻姿态"_s, u"未提供 · 未知"_s, u"unknown"_s);
    f.receive("1000", u"未提供"_s);
    f.receive("", u"未提供"_s, u"未提供 · 未知"_s, u"unknown"_s);
    for (auto hex : {"080710", "0a0008071000", "0807108080808010", "080710001a02ff"}) {
        emit f.source.diagnosticReceived({});
        f.source.report(hex, false);
        require(!f.session.diagnostic().isEmpty(), "malformed receipt lost its diagnostic");
        f.reading();
    }
    require(f.view.sentryReading() == posture, "results replaced the posture");
    f.source.send(SentryStatusSync{1, false, true});
    f.source.identity(6);
    f.reading();
    f.receive();
}

void lifecycle()
{
    Fixture f;
    f.bind(106);
    f.receive();
    GameData game;
    for (int round : {1, 0, 1, 2}) {
        game.current_round = round;
        f.source.send(game);
        if (round == 2) f.cleared();
        else f.reading();
    }
    f.receive();
    const std::optional<std::uint32_t> rejected[] = {std::nullopt, 0, 6, 107};
    for (auto id : rejected) {
        f.source.identity(id);
        f.source.report();
        f.cleared(id ? u"身份不符"_s : u"缺少编号"_s);
        f.source.identity(106);
        f.cleared();
        f.receive();
    }
    f.source.identity(106, 3000);
    f.source.report();
    f.cleared(u"身份已过期"_s);
    f.source.identity(106);
    f.cleared();
    f.receive();
    f.source.link(ConnectionState::RetryWaiting);
    f.cleared();
    f.source.link(ConnectionState::Connected);
    f.source.report();
    f.source.identity(106);
    f.cleared();
    f.receive();
    f.session.stop();
    f.cleared();
    f.session.configureIdentity(106, {}, OperatorSeat::Unspecified);
    f.expect({});
    f.bind(6);
    f.receive();
}

void timing()
{
    Fixture fresh, expired;
    fresh.bind(6);
    expired.bind(106);
    fresh.source.send(SentryStatusSync{3, false, true});
    fresh.receive();
    expired.receive();
    QEventLoop loop;
    QTimer refresh;
    QObject::connect(&refresh, &QTimer::timeout, &loop, [&] { fresh.source.identity(6); });
    refresh.start(500);
    QTimer::singleShot(3300, Qt::PreciseTimer, &loop, &QEventLoop::quit);
    loop.exec();
    refresh.stop();
    require(fresh.view.sentryReading().value(u"freshness"_s).toString() == u"已过期"_s,
            "periodic posture did not expire independently");
    fresh.reading();
    expired.cleared(u"身份已过期"_s);
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        visibility();
        reports();
        lifecycle();
        timing();
        std::cout << "SentryCtrlResult view checks passed\n";
        return 0;
    } catch (const std::exception &error) {
        std::cerr << "SentryCtrlResult view check failed: " << error.what() << '\n';
        return 1;
    }
}
