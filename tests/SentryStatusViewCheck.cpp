// AT-011/014/049. Project independent §2.2.28 reports into a read-only Qt property.
#include "application/ClientSession.h"
#include "presentation/ClientViewModel.h"
#include "protocol/BasicCodec.h"
#include <QCoreApplication>
#include <QMetaProperty>
#include <QThread>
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
    void stop() override {}
    void link(ConnectionState state) { emit connectionChanged(state, u"test"_s); }
    void send(const BasicMessage &message, qint64 age = 0) { emit basicMessageReceived(message, age); }

    void identity(std::optional<std::uint32_t> id, qint64 age = 0)
    {
        RobotStaticData data;
        data.robot_id = id;
        data.robot_type = id ? 7 : 6; // A conflicting type cannot override a known ID or supply a missing one.
        send(data, age);
    }

    void report(const char *hex = "080310001801", qint64 age = 0)
    {
        const auto decoded = protocol::decode(u"SentryStatusSync"_s, QByteArray::fromHex(hex));
        if (decoded.message) send(*decoded.message, age);
        else emit diagnosticReceived(decoded.error);
    }
};

struct Fixture {
    Source source;
    application::ClientSession session{source};
    ClientViewModel view{session, RunMode::Simulation, {}, {}};
    QVariantMap previous, notified;
    int changes = 0;
    QObject observer;

    Fixture()
    {
        require(view.sentryReading().isEmpty(), "unconfigured seat shows a sentry panel");
        QObject::connect(&view, &ClientViewModel::sentryReadingChanged, &observer, [this] {
            ++changes;
            notified = view.sentryReading();
        });
    }

    void expect(const QVariantMap &expected)
    {
        const auto actual = view.sentryReading();
        require(actual == expected, "wrong sentry readout or unexpected fields");
        for (auto it = expected.cbegin(); it != expected.cend(); ++it)
            require(actual.value(it.key()).metaType() == it.value().metaType(), "wrong sentry property type");
        require(changes == int(previous != expected) && (!changes || notified == expected),
                "missing, premature or redundant sentry readout notification");
        previous = actual;
        changes = 0;
    }

    void reading(const QString &state = u"未收到"_s, const QString &posture = u"—"_s,
                 const QString &weakened = u"—"_s, const QString &powered = u"—"_s)
    {
        expect({{u"freshness"_s, state}, {u"attention"_s, state != u"未收到"_s && state != u"已收到"_s},
                {u"selectionWindow"_s, u"时段未知"_s},
                {u"posture"_s, posture}, {u"weakened"_s, weakened}, {u"powered"_s, powered}});
    }

    void bind(int robot)
    {
        session.configureIdentity(robot, u"test"_s, OperatorSeat::Commander);
        reading();
        session.start();
        source.report();
        reading();
        source.identity(robot);
        reading();
    }

    void moving() { reading(u"已收到"_s, u"移动"_s, u"否"_s, u"是"_s); }
};

void visibility()
{
    const auto &meta = ClientViewModel::staticMetaObject;
    const auto property = meta.property(meta.indexOfProperty("sentryReading"));
    require(property.isReadable() && !property.isWritable() && property.metaType().id() == QMetaType::QVariantMap
            && property.notifySignal() == QMetaMethod::fromSignal(&ClientViewModel::sentryReadingChanged),
            "sentryReading must be a read-only notifying map");
    for (int robot : {6, 106}) {
        Fixture f;
        f.bind(robot);
        f.source.report();
        f.moving();
        ClientViewModel official(f.session, RunMode::Official, {}, {});
        ClientViewModel preview(f.session, RunMode::Preview, {}, {});
        ClientViewModel invalid(f.session, std::nullopt, {}, {});
        require(official.sentryReading() == f.view.sentryReading() && preview.sentryReading().isEmpty()
                && invalid.sentryReading().isEmpty(), "wrong initial projection for mode");
        require(f.view.performanceReading().isEmpty() && f.view.runeReading().isEmpty()
                && !f.session.requestBusinessAction(), "commander exposed infantry panels or gained permission");
        f.source.report("0801");
        f.reading(u"已收到"_s, u"进攻"_s, u"未提供"_s, u"未提供"_s);
        require(official.sentryReading() == f.view.sentryReading() && preview.sentryReading().isEmpty()
                && invalid.sentryReading().isEmpty(), "mode filtering lost on update");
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
    const auto identity = f.view.staticSummary();
    const auto omitted = u"未提供"_s;
    f.source.report("");
    f.reading(u"已收到"_s, omitted, omitted, omitted);
    f.source.report("080110011801");
    f.reading(u"已收到"_s, u"进攻"_s, u"是"_s, u"是"_s);
    f.source.report("08021001");
    f.reading(u"已收到"_s, u"防御"_s, u"是"_s, omitted);
    f.source.report("08001800");
    f.reading(u"已收到"_s, u"未知值 0"_s, omitted, u"否"_s);
    f.source.report("08ffffffff0f");
    f.reading(u"已收到"_s, u"未知值 4294967295"_s, omitted, omitted);
    f.source.report("1000");
    f.reading(u"已收到"_s, omitted, u"否"_s, omitted);
    f.source.report("1801");
    f.reading(u"已收到"_s, omitted, omitted, u"是"_s);
    f.source.report("10011800");
    f.reading(u"已收到"_s, omitted, u"是"_s, u"否"_s);
    f.source.report("080310001801", 900);
    f.moving();
    f.source.report("08010803100018012001"); // Same display after duplicate and unknown fields.
    f.moving();
    f.source.report("08021002"); // Invalid flag must also reject the new posture.
    require(!f.session.diagnostic().isEmpty(), "bad posture lost its diagnostic");
    f.moving();
    f.source.send(RobotDynamicData{});
    f.source.identity(6);
    f.moving();
    require(f.view.staticSummary() == identity, "posture changed static data");
}

void delayedIdentity()
{
    // No timer event runs here. A message received after the static timeout
    // must report the loss of identity in the same notification that clears the data.
    Fixture shown, empty;
    shown.bind(106);
    empty.bind(6);
    shown.source.identity(106, 2500);
    empty.source.identity(6, 2500);
    shown.source.report();
    shown.moving();
    QThread::msleep(600);
    for (auto *f : {&shown, &empty}) {
        f->source.report();
        f->reading(u"身份已过期"_s);
        require(f->session.basicState().robotStatic.stale, "stale identity still marked fresh");
        f->source.report();
        f->reading(u"身份已过期"_s);
        f->source.identity(f->session.robotId());
        f->reading();
    }
}

void lifecycle()
{
    Fixture f;
    f.bind(106);
    f.source.report("080310001801", 2999);
    f.moving();
    f.source.report("080210011800", 3000);
    f.reading(u"已过期"_s);
    f.source.report("", 4000);
    f.reading(u"已过期"_s);
    f.source.report();
    f.moving();
    GameData game;
    for (int round : {1, 0, 1, 2}) {
        game.current_round = round;
        f.source.send(game);
        if (round == 2) f.reading();
        else f.moving();
    }
    f.source.report();
    f.moving();
    f.source.identity(std::nullopt);
    f.reading(u"缺少编号"_s);
    f.source.identity(6);
    f.reading(u"身份不符"_s);
    f.source.report();
    f.reading(u"身份不符"_s);
    f.source.identity(106);
    f.reading();
    f.source.report();
    f.moving();
    f.source.identity(106, 3000);
    f.reading(u"身份已过期"_s);
    f.source.identity(106);
    f.reading();
    f.source.report();
    f.moving();
    f.source.link(ConnectionState::RetryWaiting);
    f.reading();
    f.source.link(ConnectionState::Connected);
    f.source.report();
    f.source.identity(106);
    f.reading();
    f.source.report();
    f.moving();
    f.session.stop();
    f.reading();
    f.session.configureIdentity(106, {}, OperatorSeat::Unspecified);
    f.expect({});
    f.bind(6);
    f.source.report();
    f.moving();
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        visibility();
        reports();
        lifecycle();
        delayedIdentity();
        std::cout << "Sentry status view checks passed\n";
        return 0;
    } catch (const std::exception &error) {
        std::cerr << "Sentry status view check failed: " << error.what() << '\n';
        return 1;
    }
}
