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
        data.robot_type = 1; // P-003: explicit infantry ID wins over a conflicting type.
        data.performance_system_shooter = 2;
        data.performance_system_chassis = 1;
        data.max_health = 500;
        data.heat_cooldown_rate = 12.5f;
        send(data, age);
    }
    void report(const char *hex = "080110021800", qint64 age = 0)
    {
        const auto decoded = protocol::decode(u"RobotPerformanceSelectionSync"_s, QByteArray::fromHex(hex));
        if (decoded.message) send(*decoded.message, age);
        else emit diagnosticReceived(decoded.error);
    }
};

struct Fixture {
    Source source;
    application::ClientSession session{source};
    ClientViewModel view{session, RunMode::Simulation, {}, {}};
    QVariantMap previous;
    QVariantMap notified;
    int changes = 0;
    QObject observer;

    explicit Fixture(int id = 3, OperatorSeat seat = OperatorSeat::Infantry)
    {
        session.configureIdentity(id, u"test"_s, seat);
        session.start();
        previous = view.performanceReading();
        QObject::connect(&view, &ClientViewModel::performanceReadingChanged, &observer, [this] {
            ++changes;
            notified = view.performanceReading();
        });
    }

    void expect(const QVariantMap &expected)
    {
        const auto actual = view.performanceReading();
        require(actual == expected, "unexpected selection text, freshness or exposed field");
        for (auto it = expected.cbegin(); it != expected.cend(); ++it)
            require(actual.value(it.key()).metaType() == it.value().metaType(), "incorrect selection field type");
        require(changes == int(expected != previous) && (!changes || notified == expected),
                "missing, premature or redundant visible selection notification");
        previous = actual;
        changes = 0;
    }

    void reading(const QString &state, const QString &shooter = u"—"_s, const QString &chassis = u"—"_s)
    {
        expect({{u"freshness"_s, state}, {u"stale"_s, state == u"已过期"_s},
                {u"shooter"_s, shooter}, {u"chassis"_s, chassis}});
    }
    void full() { reading(u"已收到"_s, u"冷却优先"_s, u"功率优先"_s); }
};

void visibility()
{
    const auto &meta = ClientViewModel::staticMetaObject;
    const auto property = meta.property(meta.indexOfProperty("performanceReading"));
    require(property.isReadable() && !property.isWritable() && property.metaType().id() == QMetaType::QVariantMap
            && property.notifySignal() == QMetaMethod::fromSignal(&ClientViewModel::performanceReadingChanged),
            "QML property must be read-only and notify on displayed changes");
    for (int id : {3, 4, 5, 103, 104, 105}) {
        Fixture f(id);
        f.source.report();
        f.reading(u"未收到"_s);
        f.source.identity(id);
        f.reading(u"未收到"_s);
        f.source.report();
        f.full();
        ClientViewModel official(f.session, RunMode::Official, {}, {});
        ClientViewModel preview(f.session, RunMode::Preview, {}, {});
        ClientViewModel invalid(f.session, std::nullopt, {}, {});
        require(official.performanceReading() == f.view.performanceReading()
                && preview.performanceReading().isEmpty() && invalid.performanceReading().isEmpty(),
                "wrong initial projection for mode");
        require(!f.session.requestBusinessAction(), "selection granted action permission");
    }
    for (int id : {1, 3, 6, 7, 103, 107, 127}) {
        Fixture f(id, id == 3 || id == 103 ? OperatorSeat::Unspecified : OperatorSeat::Infantry);
        f.source.identity(id);
        f.source.report();
        f.expect({});
    }
}

void replacement()
{
    Fixture f;
    f.source.identity(3);
    RobotDynamicData dynamic;
    dynamic.current_health = 321;
    f.source.send(dynamic);
    f.source.send(RuneStatusSync{2, 4, 7.25f});
    const auto initial = f.view.staticSummary();
    const auto rune = f.view.runeReading();
    require(initial.contains(u"发射性能 爆发"_s) && initial.contains(u"底盘性能 血量"_s)
            && initial.contains(u"12.5"_s) && initial.contains(u"500"_s)
            && rune.value(u"arms"_s).toString() == u"4 个"_s, "missing independent fixtures");
    f.reading(u"未收到"_s);
    f.source.report();
    f.full();
    f.source.report("080110021801"); // Only sentry_control changed.
    f.full();
    f.source.report("08021001");
    f.reading(u"已收到"_s, u"爆发优先"_s, u"血量优先"_s);
    f.source.report("0800");
    f.reading(u"已收到"_s, u"未知值 0"_s, u"未提供"_s);
    f.source.report("1000");
    f.reading(u"已收到"_s, u"未提供"_s, u"未知值 0"_s);
    f.source.report("08ffffffff0f1003");
    f.reading(u"已收到"_s, u"未知值 4294967295"_s, u"未知值 3"_s);
    GameData game;
    game.current_stage = 4; // Starting battle is not evidence of a default choice.
    f.source.send(game);
    f.reading(u"已收到"_s, u"未知值 4294967295"_s, u"未知值 3"_s);
    for (const char *hex : {"", "1800", "1801", "18ffffffff0f"}) {
        f.source.report(hex);
        f.reading(u"已收到"_s, u"未提供"_s, u"未提供"_s);
    }
    f.source.report();
    f.full();
    f.source.report("080210"); // Truncated chassis must not replace the shooter either.
    require(!f.session.diagnostic().isEmpty(), "malformed report lost its diagnostic");
    f.full();
    f.source.report("10ffffffff0f");
    f.reading(u"已收到"_s, u"未提供"_s, u"未知值 4294967295"_s);
    require(f.view.staticSummary() == initial && f.view.healthText() == u"321"_s && f.view.runeReading() == rune,
            "selection changed static, dynamic or rune readings");
}

void lifecycle()
{
    Fixture f(103);
    f.source.identity(103);
    f.source.report("08011002", 2999);
    f.full();
    f.source.report("08011002", 3000);
    f.reading(u"已过期"_s);
    f.source.report("08021001", 3000);
    f.source.identity(103);
    f.reading(u"已过期"_s);
    f.source.report();
    f.full();
    GameData game;
    game.current_round = 1;
    f.source.send(game);
    f.full();
    game.current_round = 2;
    f.source.send(game);
    f.reading(u"未收到"_s);
    f.source.report();
    f.full();
    for (int reason = 0; reason < 4; ++reason) {
        switch (reason) {
        case 0: f.source.identity(3); break;
        case 1: f.source.identity(std::nullopt); break;
        case 2: f.source.identity(103, 3000); break;
        case 3: f.source.link(ConnectionState::RetryWaiting); break;
        }
        f.reading(u"未收到"_s);
        if (reason == 3) f.source.link(ConnectionState::Connected);
        f.source.report();
        f.source.identity(103);
        f.reading(u"未收到"_s);
        f.source.report();
        f.full();
    }
    f.session.stop();
    f.reading(u"未收到"_s);
    f.session.configureIdentity(103, {}, OperatorSeat::Unspecified);
    f.expect({});
    f.session.configureIdentity(3, {}, OperatorSeat::Infantry);
    f.reading(u"未收到"_s);
    f.session.start();
    f.source.identity(3);
    f.reading(u"未收到"_s);
    f.source.report();
    f.full();
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        visibility();
        replacement();
        lifecycle();
        std::cout << "Performance view checks passed\n";
        return 0;
    } catch (const std::exception &error) {
        std::cerr << "Performance view check failed: " << error.what() << '\n';
        return 1;
    }
}
