#include "application/ClientSession.h"
#include "presentation/ClientViewModel.h"
#include <QCoreApplication>
#include <QVariantMap>
#include <cstdint>
#include <iostream>
#include <limits>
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

const RuneStatusSync progress{2, 4, 7.25f};
const RuneStatusSync idle{1, 0, 0.f};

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
        data.robot_type = 1; // P-003: explicit ID takes precedence over a conflicting type.
        send(data, age);
    }
    void clock(int elapsed, qint64 age = 0, unsigned round = 1)
    {
        GameData data;
        data.current_stage = 4;
        data.stage_elapsed_sec = elapsed;
        data.current_round = round;
        send(data, age);
    }
};

struct Fixture {
    Source source;
    application::ClientSession session{source};
    ClientViewModel view{session, RunMode::Simulation, {}, {}};
    int changes = 0;
    QObject observer;

    explicit Fixture(int id = 3, OperatorSeat seat = OperatorSeat::Infantry)
    {
        session.configureIdentity(id, u"test"_s, seat);
        session.start();
        QObject::connect(&view, &ClientViewModel::runeReadingChanged, &observer, [this] { ++changes; });
    }

    QString text(const QString &key) const
    {
        const auto value = view.runeReading().value(key);
        require(value.metaType().id() == QMetaType::QString, "missing or non-string rune text");
        return value.toString();
    }
    QString status() const { return text(u"status"_s); }
    QString arms() const { return text(u"arms"_s); }
    QString average() const { return text(u"average"_s); }

    void check(const QString &freshness, bool score = false, bool stale = false) const
    {
        const auto map = view.runeReading();
        const auto valid = map.value(u"validScore"_s);
        const auto expired = map.value(u"stale"_s);
        require(text(u"freshness"_s) == freshness, "wrong rune freshness");
        require(valid.metaType().id() == QMetaType::Bool && valid.toBool() == score
                    && expired.metaType().id() == QMetaType::Bool && expired.toBool() == stale,
                "missing or wrong rune validity flags");
        if (freshness != u"已收到"_s)
            require(status() == u"—"_s && arms() == u"—"_s && average() == u"—"_s,
                    "unavailable reading exposed old values");
    }

    void large() const
    {
        check(u"已收到"_s, true);
        require(status().contains(u"正在激活"_s) && status().contains(u"大机关"_s)
                    && arms() == u"4 个"_s && average() == u"7.25 环"_s, "large progress misreported");
    }

    void invalid(const QString &raw, const QString &reason) const
    {
        check(u"已收到"_s);
        require(average().contains(raw) && average().contains(reason), "average lost raw value or reason");
    }

    void pending() const
    {
        invalid(u"7.25"_s, u"待核对"_s);
        require(status().contains(u"正在激活"_s) && status().contains(u"大小待定"_s),
                "activation size inferred without evidence");
    }
};

void visibility()
{
    for (int id : {3, 4, 5, 103, 104, 105}) {
        Fixture f(id);
        f.source.send(progress);
        f.check(u"未收到"_s);
        f.source.identity(id);
        f.source.clock(200);
        f.source.send(progress);
        f.large();
        ClientViewModel official(f.session, RunMode::Official, {}, {});
        ClientViewModel preview(f.session, RunMode::Preview, {}, {});
        ClientViewModel unset(f.session, std::nullopt, {}, {});
        require(official.runeReading() == f.view.runeReading() && preview.runeReading().isEmpty()
                    && unset.runeReading().isEmpty(), "mode or initial projection incorrect");
        require(!f.session.requestBusinessAction(), "reading granted business action");
    }
    for (int id : {1, 3, 6, 107, 127}) {
        Fixture f(id, id == 3 ? OperatorSeat::Unspecified : OperatorSeat::Infantry);
        f.source.identity(id);
        f.source.send(progress);
        require(f.view.runeReading().isEmpty() && f.changes == 0, "reading visible without permission");
    }
}

void fields()
{
    Fixture f;
    f.source.identity(3);
    f.source.clock(205);
    for (int mask = 0; mask < 8; ++mask) {
        f.source.send(progress);
        f.large();
        RuneStatusSync partial;
        if (mask & 1) partial.rune_status = 0;
        if (mask & 2) partial.activated_arms = 0;
        if (mask & 4) partial.average_rings = 0.f;
        f.source.send(partial);
        f.check(u"已收到"_s);
        require((mask & 1) ? f.status().contains(u"未知"_s) && f.status().contains(u"0"_s)
                           : f.status() == u"未提供"_s, "missing or zero status misreported");
        require(f.arms() == ((mask & 2) ? u"0 个"_s : u"未提供"_s), "zero arms confused with missing");
        if (mask & 4) f.invalid(u"0"_s, u"待核对"_s);
        else require(f.average() == u"未提供"_s, "omitted average inherited previous score");
    }
    f.source.send(idle);
    f.invalid(u"0"_s, u"不适用"_s);
    require(f.status() == u"未激活"_s, "inactive status lost");
    f.source.send(RuneStatusSync{3, 11, 7.25f});
    f.invalid(u"7.25"_s, u"与状态不符"_s);
    require(f.status() == u"已激活"_s && f.arms().contains(u"11 个"_s)
                && f.arms().contains(u"超出范围"_s), "activated status or invalid arms lost");
    f.source.send(RuneStatusSync{std::numeric_limits<std::uint32_t>::max(), 10, 7.25f});
    f.invalid(u"7.25"_s, u"待核对"_s);
    require(f.status().contains(u"4294967295"_s) && f.arms() == u"10 个"_s, "unsigned value truncated");
    f.source.send(RuneStatusSync{2, 1, -0.f});
    f.invalid(u"0"_s, u"暂无有效成绩"_s);
    require(f.average() == u"原值 -0 · 暂无有效成绩"_s, "negative zero lost its sign");
    f.source.send(RuneStatusSync{2, 1, 0.f});
    require(f.average() == u"原值 0 · 暂无有效成绩"_s, "positive zero lost or retained previous sign");
    for (float value : {-2.5f, 0.5f, 10.25f}) {
        f.source.send(RuneStatusSync{2, 1, value});
        f.invalid(QString::number(value), u"超出范围"_s);
    }
    for (float value : {1.f, 10.f}) {
        f.source.send(RuneStatusSync{2, 1, value});
        f.check(u"已收到"_s, true);
        require(f.average().contains(QString::number(value)) && f.average().contains(u"环"_s),
                "valid endpoint lost");
    }
}

void phases()
{
    Fixture f;
    f.source.identity(3);
    f.source.send(progress);
    f.pending();
    f.source.clock(179);
    f.pending();
    f.source.send(RuneStatusSync{2, 6, 7.25f});
    f.invalid(u"7.25"_s, u"与状态不符"_s);
    require(f.status().contains(u"小机关"_s) && f.arms().contains(u"6 个"_s)
                && f.arms().contains(u"超出范围"_s), "small activation or arm limit incorrect");
    f.source.clock(180);
    f.pending();
    for (int second : {180, 199}) {
        f.source.clock(second);
        f.source.send(progress);
        f.pending();
    }
    f.source.clock(200);
    f.pending();
    f.source.send(progress);
    f.large();
    f.source.clock(201, 1000);
    f.pending();
    f.source.clock(202);
    f.pending();
    f.source.send(progress);
    f.large();
    f.source.clock(180);
    f.pending();
    f.source.send(idle);
    f.source.clock(181);
    f.source.send(progress);
    f.large();
    f.source.send(GameData{});
    f.pending();
}

void updates()
{
    Fixture f;
    f.source.identity(3);
    f.source.clock(200);
    f.source.send(progress, 500);
    f.large();
    require(f.changes == 1 && f.view.runeEventSummary().isEmpty() && f.view.runeResultEventSummary().isEmpty(),
            "first packet missed, signalled twice or created success event");
    f.source.send(progress);
    f.source.clock(201);
    f.source.send(RuneStatusSync{1, 0, std::numeric_limits<float>::infinity()});
    f.source.send(EventData{3, "8,9.5"});
    f.source.send(EventData{4, "1"});
    f.large();
    const auto activation = f.view.runeEventSummary();
    const auto result = f.view.runeResultEventSummary();
    require(f.changes == 1 && activation.contains(u"小能量机关"_s) && result.contains(u"8"_s)
                && result.contains(u"9.5"_s), "unrelated update signalled or event lost");
    f.source.send(progress, 3000);
    f.check(u"已过期"_s, false, true);
    f.source.send(idle, 3000);
    require(f.changes == 2 && f.view.runeEventSummary() == activation && f.view.runeResultEventSummary() == result,
            "expiry notification incorrect or events overwritten");
    f.source.send(progress);
    f.large();
    f.source.clock(202, 1000);
    f.pending();
    require(f.changes == 4, "recovery or loss of clock did not notify exactly once");
}

void lifecycle()
{
    Fixture f;
    for (int reason = 0; reason < 4; ++reason) {
        f.source.identity(3);
        f.source.clock(210);
        f.source.send(progress);
        f.large();
        switch (reason) {
        case 0: f.source.identity(4); break;
        case 1: f.source.identity(std::nullopt); break;
        case 2: f.source.identity(3, 3000); break;
        case 3: f.source.clock(20, 0, 2); break;
        }
        f.check(u"未收到"_s);
    }
    f.source.send(progress);
    f.check(u"已收到"_s);
    f.source.link(ConnectionState::RetryWaiting);
    f.check(u"未收到"_s);
    f.source.link(ConnectionState::Connected);
    f.source.send(progress);
    f.check(u"未收到"_s);
    f.source.identity(3);
    f.source.send(progress);
    f.pending();
    f.session.stop();
    f.check(u"未收到"_s);
    const int before = f.changes;
    f.session.configureIdentity(3, u"test"_s, OperatorSeat::Unspecified);
    require(f.view.runeReading().isEmpty() && f.changes == before + 1, "seat removal failed to hide reading");
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        visibility();
        fields();
        phases();
        updates();
        lifecycle();
        std::cout << "Rune view checks passed\n";
        return 0;
    } catch (const std::exception &error) {
        std::cerr << "Rune view check failed: " << error.what() << '\n';
        return 1;
    }
}
