// AT-008/011/013/014/015/016/018/025/046/047/057. Rule §5.4.3 and independent §2.2.5 / §2.2.7 / §2.2.22 reports.
#include "application/ClientSession.h"
#include "presentation/ClientViewModel.h"
#include "protocol/BasicCodec.h"
#include <QCoreApplication>
#include <QMetaProperty>
#include <QStringList>
#include <QVariantMap>
#include <array>
#include <cstdint>
#include <iostream>
#include <optional>
#include <stdexcept>

namespace {
using namespace rm27;
using namespace rm27::domain;
using namespace Qt::StringLiterals;
using presentation::ClientViewModel;
using Values = std::array<QString, 8>;

constexpr auto full = "080410031801200028013002382d400f";
const Values reported{u"4 级"_s, u"3 · 已到达对应位姿"_s, u"1 · 已放入"_s, u"0 · 未平移"_s,
                      u"1 · 已旋转"_s, u"2 · 正在装配四级"_s, u"45 秒"_s, u"15 秒"_s};
// Rules §5.4.3, table 5-12. Check the entire progress display in the same notification.
struct ProgressText {
    QStringList prerequisites;
    QString levelFourCompletion;
};
const ProgressText unavailable{{u"—"_s, u"—"_s, u"—"_s, u"—"_s}, u"—"_s};
const ProgressText unknown{{u"无前置"_s, u"未知"_s, u"未知"_s, u"未知"_s}, u"未知"_s};
const ProgressText afterOne{{u"无前置"_s, u"已满足"_s, u"未达到"_s, u"未达到"_s}, u"未完成"_s};
const ProgressText afterTwo{{u"无前置"_s, u"已满足"_s, u"已满足"_s, u"未达到"_s}, u"未完成"_s};
const QStringList allMet{u"无前置"_s, u"已满足"_s, u"已满足"_s, u"已满足"_s};
const ProgressText afterThree{allMet, u"未完成"_s};
const ProgressText afterFour{allMet, u"已完成"_s};

// Cross-check the combined line with the independent expected readings.
QStringList expectedLimits(const QString &timeLimit, const ProgressText &progress)
{
    if (progress.levelFourCompletion == u"—"_s) return unavailable.prerequisites;
    QStringList labels;
    for (int i = 0; i < 4; ++i) {
        QStringList reasons;
        if (timeLimit != u"—"_s && timeLimit.front().digitValue() <= i) reasons << u"时间未到"_s;
        if (progress.prerequisites.at(i) == u"未达到"_s) reasons << u"上一级未完成"_s;
        if (i == 3 && progress.levelFourCompletion == u"已完成"_s) reasons << u"本局已完成，不能重复"_s;
        if (timeLimit == u"—"_s) reasons << u"时间未知"_s;
        if (progress.prerequisites.at(i) == u"未知"_s) reasons << u"成功记录未知"_s;
        labels << (reasons.isEmpty() ? u"已满足"_s : reasons.join(u"、"_s));
    }
    return labels;
}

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
        data.robot_type = robot ? 3 : 1; // P-003. A conflicting type cannot replace a valid ID.
        send(data, age);
    }

    bool packet(const QString &topic, const QByteArray &hex, qint64 age = 0)
    {
        const auto result = protocol::decode(topic, QByteArray::fromHex(hex));
        if (result.message) send(*result.message, age);
        else emit diagnosticReceived(result.error);
        return result.message.has_value();
    }

    bool core(const QByteArray &hex, qint64 age = 0)
    {
        return packet(u"TechCoreMotionStateSync"_s, hex, age);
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
        require(view.techCoreReading().isEmpty(), "core visible before seat selection");
        QObject::connect(&view, &ClientViewModel::techCoreReadingChanged, &observer, [this] {
            ++changes;
            notified = view.techCoreReading();
        });
    }

    void expect(const QVariantMap &expected)
    {
        const auto actual = view.techCoreReading();
        require(actual.size() == expected.size(), "wrong core panel visibility or unexpected fields");
        for (auto it = expected.cbegin(); it != expected.cend(); ++it) {
            const auto value = actual.value(it.key());
            if (value.metaType() != it.value().metaType() || value != it.value()) {
                const auto describe = [](const QVariant &v) {
                    return v.typeId() == QMetaType::QStringList ? v.toStringList().join(u", "_s) : v.toString();
                };
                throw std::runtime_error(u"wrong %1, expected %2, got %3"_s
                                         .arg(it.key(), describe(it.value()), describe(value)).toStdString());
            }
        }
        require(changes == int(previous != expected) && (!changes || notified == expected),
                "missing, premature or redundant core notification");
        previous = actual;
        changes = 0;
    }

    void reading(const QString &state = u"未收到"_s, const Values &values = {}, const QString &timeLimit = u"—"_s,
                 const ProgressText &progress = unknown, const QString &result = u"未收到"_s,
                 const QString &bufferEntry = u"未收到"_s)
    {
        static const Values keys{u"difficulty"_s, u"position"_s, u"putin"_s, u"move"_s,
                                  u"rotate"_s, u"enemy"_s, u"total"_s, u"step"_s};
        QVariantMap expected{{u"freshness"_s, state}, {u"attention"_s, state != u"未收到"_s && state != u"已收到"_s},
                             {u"timeLimit"_s, timeLimit}, {u"prerequisites"_s, progress.prerequisites},
                             {u"levelFourCompletion"_s, progress.levelFourCompletion}, {u"assemblyResult"_s, result},
                             {u"limits"_s, expectedLimits(timeLimit, progress)}, {u"bufferEntry"_s, bufferEntry}};
        QString change = u"—"_s;
        if (state == u"已收到"_s) {
            change = values[0].endsWith(u" 级"_s) ? u"不得超过 "_s + values[0] : u"可选上限未知"_s;
            if (values[2] == u"1 · 已放入"_s) change += u"。能量单元已放入，已选难度不得更改。"_s;
            else if (values[2] == u"0 · 未放入"_s) change += u"。尚未放入，仍需核对其他条件。"_s;
            else change += u"。放入状态未知，无法确认能否改档。"_s;
        }
        expected.insert(u"changeLimits"_s, change);
        for (std::size_t i = 0; i < keys.size(); ++i)
            expected.insert(keys[i], state == u"已收到"_s ? values[i] : u"—"_s);
        expect(expected);
    }

    void unbound(const QString &state = u"未收到"_s) { reading(state, {}, u"—"_s, unavailable, u"—"_s, u"—"_s); }

    void accept(const QByteArray &hex = full, const Values &values = reported, qint64 age = 0)
    {
        require(source.core(hex, age), "valid core bytes rejected");
        reading(u"已收到"_s, values);
    }

    void bind(int robot)
    {
        session.configureIdentity(robot, {}, OperatorSeat::Heavy);
        unbound();
        session.start();
        require(source.core(full), "invalid unbound fixture");
        unbound();
        source.identity(robot);
        reading();
    }
};

void visibility()
{
    const auto &meta = ClientViewModel::staticMetaObject;
    const auto property = meta.property(meta.indexOfProperty("techCoreReading"));
    require(property.isReadable() && !property.isWritable() && property.metaType().id() == QMetaType::QVariantMap
            && property.notifySignal() == QMetaMethod::fromSignal(&ClientViewModel::techCoreReadingChanged),
            "techCoreReading must be a read-only notifying map");
    for (auto seat : {OperatorSeat::Heavy, OperatorSeat::Infantry, OperatorSeat::Commander, OperatorSeat::Unspecified}) {
        for (int id : {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 101, 103, 106, 107, 257, 357}) {
            if (seat == OperatorSeat::Heavy && (id == 1 || id == 101)) continue;
            Station s;
            s.session.configureIdentity(id, {}, seat);
            s.session.start();
            s.source.identity(id);
            GameData game;
            game.current_stage = 4;
            game.stage_elapsed_sec = 180;
            s.source.send(game);
            require(s.source.core(full), "invalid exclusion fixture");
            require(s.source.packet(u"GlobalLogisticsStatus"_s, "1804"), "invalid logistics exclusion fixture");
            require(s.source.packet(u"Event"_s, "080f120130"), "invalid assembly result exclusion fixture");
            require(s.source.packet(u"Event"_s, "080e"), "invalid buffer entry exclusion fixture");
            s.expect({});
        }
    }
}

void reports()
{
    Station s;
    s.bind(1);
    constexpr std::array<const char *, 8> zeros{"0800", "1000", "1800", "2000", "2800", "3000", "3800", "4000"};
    const Values zero{u"未知值 0"_s, u"未知值 0"_s, u"0 · 未放入"_s, u"0 · 未平移"_s,
                      u"0 · 未旋转"_s, u"0 · 当前未在装配"_s, u"0 秒"_s, u"0 秒"_s};
    Values omitted;
    omitted.fill(u"未提供"_s);
    for (unsigned mask = 0; mask < 256; ++mask) {
        auto expected = omitted;
        QByteArray bytes;
        for (std::size_t i = 0; i < zeros.size(); ++i) {
            if (!(mask & (1u << i))) continue;
            bytes += zeros[i];
            expected[i] = zero[i];
        }
        s.accept(bytes, expected);
    }
    s.accept("4801", omitted); // Valid extension only.
    s.accept("08011001180020012800300138014002",
             {u"1 级"_s, u"1 · 初始位置"_s, u"0 · 未放入"_s, u"1 · 已平移"_s,
              u"0 · 未旋转"_s, u"1 · 正在装配非四级"_s, u"1 秒"_s, u"2 秒"_s});
    s.accept("080308021002180220032804300338ffffffff0f408080808008",
             {u"2 级"_s, u"2 · 运动中"_s, u"未知值 2"_s, u"未知值 3"_s,
              u"未知值 4"_s, u"未知值 3"_s, u"4294967295 秒"_s, u"2147483648 秒"_s});
    auto partial = omitted;
    partial[0] = u"3 级"_s;
    s.accept("0803", partial);
    s.accept("0805100418ffffffff0f20feffffff0f28fdffffff0f30fcffffff0f",
             {u"未知值 5"_s, u"未知值 4"_s, u"未知值 4294967295"_s, u"未知值 4294967294"_s,
              u"未知值 4294967293"_s, u"未知值 4294967292"_s, u"未提供"_s, u"未提供"_s});
    const auto &sample = s.session.basicState().techCoreMotionState;
    s.accept(full, reported, 500);
    const auto first = sample.receivedAtMs;
    s.accept();
    require(sample.receivedAtMs > first, "equal report failed to refresh receipt time");
    const auto at = sample.receivedAtMs;
    for (auto bad : {"080140", "08034200", "0a000801", "1080808080101003", "3800408080808010"}) {
        emit s.source.diagnosticReceived({});
        require(!s.source.core(bad) && !s.session.diagnostic().isEmpty() && sample.receivedAtMs == at,
                "bad report lost its diagnostic or refreshed the sample");
        s.reading(u"已收到"_s, reported);
    }
}

void independentTopics()
{
    Station s;
    s.bind(101);
    s.accept(full, reported, 800);
    const auto &state = s.session.basicState();
    const auto at = state.techCoreMotionState.receivedAtMs;
    require(!state.event.value && !state.logistics.value && !state.game.value, "core invented context");
    LogisticsData logistics;
    logistics.tech_level = 2;
    s.source.send(logistics);
    s.reading(u"已收到"_s, reported, u"—"_s, afterTwo);
    s.source.send(EventData{14, {}});
    s.reading(u"已收到"_s, reported, u"—"_s, afterTwo, u"未收到"_s, u"已收到"_s);
    s.source.send(EventData{15, "8"});
    const auto expired = u"缓冲期到期，装配流程强制结束"_s;
    s.reading(u"已收到"_s, reported, u"—"_s, afterTwo, expired, u"已收到"_s);
    require(state.techCoreMotionState.receivedAtMs == at, "unrelated topic renewed core data");
    const auto events = s.view.eventHistorySummary();
    const auto level = s.view.logisticsSummary();
    require(s.source.core(full), "invalid repeat report");
    s.reading(u"已收到"_s, reported, u"—"_s, afterTwo, expired, u"已收到"_s);
    require(state.receivedHeavyBufferEntry && state.lastAssemblyResult == AssemblyResult::BufferExpired
            && state.logistics.value && state.logistics.value->tech_level == 2
            && s.view.eventHistorySummary() == events && s.view.logisticsSummary() == level,
            "core changed buffer, assembly result or highest achieved level");
    require(s.source.packet(u"GlobalLogisticsStatus"_s, "1804"), "invalid independent fourth completion");
    s.reading(u"已收到"_s, reported, u"—"_s, afterFour, expired, u"已收到"_s);
    require(s.source.core(full, 3000), "invalid stale report fixture");
    s.reading(u"已过期"_s, {}, u"—"_s, afterFour, expired, u"已收到"_s);
    require(s.source.packet(u"GlobalLogisticsStatus"_s, "1804", 3000), "invalid stale logistics fixture");
    s.reading(u"已过期"_s, {}, u"—"_s, unknown, expired, u"已收到"_s);
}

void assemblyResults(int id)
{
    Station s;
    s.bind(id);
    ClientViewModel official(s.session, RunMode::Official, {}, {});
    ClientViewModel preview(s.session, RunMode::Preview, {}, {});
    const auto &state = s.session.basicState();
    const auto send = [&](const char *hex) {
        require(s.source.packet(u"Event"_s, hex, 5000), "valid trigger rejected");
    };
    const auto check = [&](const QString &text, const QString &entry = u"未收到"_s) {
        s.reading(u"未收到"_s, {}, u"—"_s, unknown, text, entry);
        require(official.techCoreReading() == s.view.techCoreReading() && preview.techCoreReading().isEmpty()
                && s.view.assemblyResultEventSummary() == u"装配结果 · "_s + text,
                "assembly result mode or event summary changed");
    };

    // Communication §2.2.7. A result has no difficulty or request identifier.
    const struct { const char *hex; QString text; } results[] = {
        {"080f120130", u"成功"_s}, {"080f120131", u"拔出"_s}, {"080f120132", u"超时"_s},
        {"080f120133", u"离开装配区过久"_s}, {"080f120134", u"重装战亡"_s},
        {"080f120135", u"四级难度未满足完成协作时限"_s}, {"080f120136", u"主动退出"_s},
        {"080f120137", u"完成装配但结算时未检测到有能量单元"_s},
        {"080f120138", u"缓冲期到期，装配流程强制结束"_s}
    };
    for (const auto &result : results) {
        send(result.hex);
        check(result.text);
        require(!state.receivedHeavyBufferEntry && !state.event.stale && !s.session.requestBusinessAction(),
                "result expired, entered buffer or granted permission");
    }
    send(results[8].hex);
    check(results[8].text);
    require(state.eventHistory.size() == 5 && state.eventHistory[3].param == "8"
            && state.eventHistory[4].param == "8", "duplicate notification lost from history");
    // A valid occurrence cannot mask the wrong wire type of the same field.
    for (auto bad : {"120130", "080f", "080f1200", "080f120139", "080f12023030", "080f120230",
                     "088f80808010120138", "080f1000", "080f1000120130", "080f1201301000", "0a00080f120130", "080f1201300a00"}) {
        emit s.source.diagnosticReceived({});
        require(!s.source.packet(u"Event"_s, bad) && !s.session.diagnostic().isEmpty(),
                "bad result accepted or missing diagnostic");
        check(results[8].text);
    }
    send("080f1201301801"); // A genuine extension (field 3) is allowed.
    check(results[0].text);
    send("080e");
    check(results[0].text, u"已收到"_s);
    s.source.identity(id, 3000);
    s.unbound(u"身份已过期"_s);
    send(results[1].hex);
    s.unbound(u"身份已过期"_s);
    s.source.identity(id);
    check(results[0].text, u"已收到"_s);
    s.source.identity(102 - id);
    s.unbound(u"身份不符"_s);
    s.source.identity(id);
    s.reading();

    GameData game;
    game.current_round = 1;
    s.source.send(game);
    s.reading();
    for (const auto &result : results) {
        for (int nextRound : {2, 1}) {
            send(result.hex);
            check(result.text);
            game.current_round = nextRound;
            s.source.send(game);
            s.reading();
        }
    }
    send(results[7].hex);
    check(results[7].text);
    s.source.link(ConnectionState::RetryWaiting);
    s.unbound();
    s.source.link(ConnectionState::Connected);
    send(results[0].hex);
    s.unbound();
    s.source.identity(id);
    s.reading();
    send(results[5].hex);
    check(results[5].text);
    s.session.stop();
    s.unbound();
    s.session.start();
    s.source.identity(id);
    s.reading();
}

void bufferEntries(int id)
{
    Station s;
    s.bind(id);
    ClientViewModel official(s.session, RunMode::Official, {}, {});
    ClientViewModel preview(s.session, RunMode::Preview, {}, {});
    const auto &state = s.session.basicState();
    const auto send = [&](const char *hex) {
        require(s.source.packet(u"Event"_s, hex, 16000), "valid buffer fixture rejected");
    };
    const auto received = [&](const QString &result = u"未收到"_s) {
        s.reading(u"未收到"_s, {}, u"—"_s, unknown, result, u"已收到"_s);
        require(official.techCoreReading() == s.view.techCoreReading() && preview.techCoreReading().isEmpty()
                && state.receivedHeavyBufferEntry && !s.session.requestBusinessAction(),
                "entry changed visibility, expired or granted permission");
    };
    const auto rejectBad = [&] {
        const auto before = s.view.eventHistorySummary();
        for (auto bad : {"080e120131", "080e1201", "080e1000", "080e10001200", "080e12001000",
                         "0a00080e", "080e0a00", "088e80808010", "088e80808010080e", "080e088e80808010"}) {
            emit s.source.diagnosticReceived({});
            require(!s.source.packet(u"Event"_s, bad) && !s.session.diagnostic().isEmpty()
                    && s.view.eventHistorySummary() == before, "bad buffer entry accepted or missing diagnostic");
        }
    };

    rejectBad();
    s.reading();
    s.source.identity(id, 3000);
    s.unbound(u"身份已过期"_s);
    send("080e");
    s.unbound(u"身份已过期"_s);
    s.source.identity(id);
    s.reading();

    // A receipt outlives the 15-second exit interval and the five shared history slots.
    send("080e");
    received();
    send("080e1200");
    received();
    send("080e1200");
    received();
    require(state.eventHistory.size() == 3 && !state.eventHistory[0].param
            && state.eventHistory[1].param == "" && state.eventHistory[2].param == "",
            "missing, empty or repeated buffer entry lost");
    rejectBad();
    received();
    const auto expired = u"缓冲期到期，装配流程强制结束"_s;
    for (int i = 0; i < 5; ++i) {
        send("080f120138");
        received(expired);
    }
    require(state.eventHistory.size() == 5 && state.eventHistory.front().event_id == 15,
            "entry still in shared history");
    s.source.identity(std::nullopt);
    s.unbound(u"缺少编号"_s);
    s.source.identity(id);
    s.reading();

    GameData game;
    game.current_round = 1;
    s.source.send(game);
    s.reading();
    for (int round : {2, 1}) {
        send("080f120138");
        s.reading(u"未收到"_s, {}, u"—"_s, unknown, expired);
        send("080e12001801"); // Explicit empty param and an unrelated extension.
        received(expired);
        game.current_round = round;
        s.source.send(game);
        s.reading();
    }
    send("080e");
    received();
    s.source.link(ConnectionState::RetryWaiting);
    s.unbound();
    s.source.link(ConnectionState::Connected);
    send("080e");
    s.unbound();
    s.source.identity(id);
    s.reading();
    send("080e1200");
    received();
    s.session.stop();
    s.unbound();
    s.session.start();
    s.source.identity(id);
    s.reading();
}

void assemblyProgress(int id)
{
    Station s;
    s.bind(id);
    ClientViewModel official(s.session, RunMode::Official, {}, {});
    ClientViewModel preview(s.session, RunMode::Preview, {}, {});
    const auto topic = u"GlobalLogisticsStatus"_s;
    const auto &sample = s.session.basicState().logistics;
    const auto report = [&](const char *hex, const ProgressText &expected, qint64 age = 0) {
        require(s.source.packet(topic, hex, age), "invalid logistics fixture");
        s.reading(u"未收到"_s, {}, u"—"_s, expected);
        require(official.techCoreReading() == s.view.techCoreReading() && preview.techCoreReading().isEmpty(),
                "incorrect assembly progress display mode");
    };

    // No clock or core. Only the completion text changes from 3 to 4 and back.
    report("1801", afterOne);
    report("1802", afterTwo);
    report("1803", afterThree);
    require(!s.session.requestBusinessAction(), "incomplete fourth level granted permission");
    report("1804", afterFour);
    require(sample.value && sample.value->tech_level == 4 && !s.session.requestBusinessAction(),
            "fourth success was lost or granted permission");
    report("1803", afterThree);
    report("1804", afterFour);
    report("08011804", afterFour, 500); // Different coins, identical panel. No extra notification.
    const auto rejectBad = [&](unsigned level, const ProgressText &expected) {
        const auto at = sample.receivedAtMs;
        for (auto bad : {"1a001804", "188080808010", "18031880"}) {
            emit s.source.diagnosticReceived({});
            require(!s.source.packet(topic, bad) && !s.session.diagnostic().isEmpty()
                    && sample.value && sample.value->tech_level == level && sample.receivedAtMs == at,
                    "bad logistics changed the previous success or lost its diagnostic");
            s.reading(u"未收到"_s, {}, u"—"_s, expected);
        }
    };
    rejectBad(4, afterFour);
    report("1801", afterOne, 500);
    rejectBad(1, afterOne);
    for (auto invalid : {"", "0801", "1800", "1805", "188402", "18848004", "18ffffffff0f"}) {
        report(invalid, unknown);
        report("1804", afterFour);
    }
    s.source.identity(id, 3000);
    s.unbound(u"身份已过期"_s);
    require(s.source.packet(topic, "1801"), "invalid stale-identity fixture");
    s.unbound(u"身份已过期"_s);
    s.source.identity(id);
    s.reading(u"未收到"_s, {}, u"—"_s, afterFour);
    s.source.identity(102 - id);
    s.unbound(u"身份不符"_s);
    require(s.source.packet(topic, "1804"), "invalid wrong-identity fixture");
    s.unbound(u"身份不符"_s);
    s.source.identity(id);
    s.reading();
    report("1804", afterFour);
    s.source.identity(std::nullopt);
    s.unbound(u"缺少编号"_s);
    s.source.identity(id);
    s.reading();

    GameData game;
    game.current_round = 1;
    game.current_stage = 4;
    game.stage_elapsed_sec = 59;
    s.source.send(game);
    s.reading(u"未收到"_s, {}, u"1 级"_s);
    require(s.source.core(full), "invalid core fixture");
    s.reading(u"已收到"_s, reported, u"1 级"_s);
    require(s.source.packet(topic, "1802"), "invalid success fixture");
    s.reading(u"已收到"_s, reported, u"1 级"_s, afterTwo);
    require(s.source.packet(topic, "1804"), "invalid completion fixture");
    s.reading(u"已收到"_s, reported, u"1 级"_s, afterFour);
    require(s.source.packet(topic, "1804", 3000), "invalid expired fixture");
    s.reading(u"已收到"_s, reported, u"1 级"_s);
    require(s.source.packet(topic, "1803"), "invalid restored success");
    s.reading(u"已收到"_s, reported, u"1 级"_s, afterThree);
    require(s.source.packet(topic, "1804"), "invalid restored completion");
    s.reading(u"已收到"_s, reported, u"1 级"_s, afterFour);
    require(s.source.packet(topic, "1803"), "invalid downward correction");
    s.reading(u"已收到"_s, reported, u"1 级"_s, afterThree);
    require(s.source.packet(topic, "1804"), "invalid second completion report");
    s.reading(u"已收到"_s, reported, u"1 级"_s, afterFour);
    s.source.send(game, 1000);
    s.reading(u"已收到"_s, reported, u"—"_s, afterFour);
    require(s.source.core(full, 3000), "invalid expired core fixture");
    s.reading(u"已过期"_s, {}, u"—"_s, afterFour);

    for (int round : {2, 1}) {
        GameData next;
        next.current_round = round;
        s.source.send(next);
        s.reading();
        report("1804", afterFour);
    }
    s.source.link(ConnectionState::RetryWaiting);
    s.unbound();
    s.source.link(ConnectionState::Connected);
    require(s.source.packet(topic, "1804"), "invalid reconnect fixture");
    s.unbound();
    s.source.identity(id);
    s.reading();
    report("1804", afterFour);
    s.session.stop();
    s.unbound();
    s.session.start();
    s.source.identity(id);
    s.reading();
}

void assemblyTime(int id)
{
    Station s;
    s.bind(id);
    GameData game;
    game.current_round = 1;
    game.current_stage = 4;
    game.stage_countdown_sec = 1; // Never infer the limit from time remaining.
    game.stage_elapsed_sec = 0;
    s.source.send(game);
    s.reading(u"未收到"_s, {}, u"1 级"_s);
    require(s.source.core({}), "empty independent core fixture rejected");
    Values omitted;
    omitted.fill(u"未提供"_s);
    s.reading(u"已收到"_s, omitted, u"1 级"_s);
    require(s.source.core(full), "invalid independent core fixture");
    s.reading(u"已收到"_s, reported, u"1 级"_s);
    ClientViewModel official(s.session, RunMode::Official, {}, {});
    ClientViewModel preview(s.session, RunMode::Preview, {}, {});
    const auto check = [&](std::optional<int> elapsed, const QString &limit, qint64 age = 0) {
        game.stage_elapsed_sec = elapsed;
        s.source.send(game, age);
        s.reading(u"已收到"_s, reported, limit);
        require(official.techCoreReading() == s.view.techCoreReading() && preview.techCoreReading().isEmpty(),
                "incorrect time limit display mode");
    };
    check(59, u"1 级"_s);
    check(60, u"2 级"_s);
    check(119, u"2 级"_s);
    check(120, u"3 级"_s);
    check(179, u"3 级"_s);
    check(180, u"4 级"_s);
    check(419, u"4 级"_s);
    require(!s.session.requestBusinessAction(), "time limit authorized an assembly");
    check(420, u"—"_s);
    check(-1, u"—"_s);
    game.is_paused = true;
    check(180, u"4 级"_s);
    check(59, u"1 级"_s);
    check(std::nullopt, u"—"_s);
    game.current_stage = 5;
    check(120, u"—"_s);
    game.current_stage = 4;
    check(120, u"3 级"_s);
    check(120, u"—"_s, 1000);
    check(120, u"3 级"_s);
    require(s.source.core(full, 3000), "expired independent core fixture rejected");
    s.reading(u"已过期"_s, {}, u"3 级"_s);
    game.current_round = 2;
    game.is_paused = false;
    game.stage_elapsed_sec = 0;
    s.source.send(game);
    s.reading(u"未收到"_s, {}, u"1 级"_s);
    s.source.identity(std::nullopt);
    s.unbound(u"缺少编号"_s);
    s.source.identity(102 - id);
    s.unbound(u"身份不符"_s);
    s.source.identity(id);
    s.reading(u"未收到"_s, {}, u"1 级"_s);
    s.source.identity(id, 3000);
    s.unbound(u"身份已过期"_s);
    s.source.identity(id);
    s.reading(u"未收到"_s, {}, u"1 级"_s);
    s.source.link(ConnectionState::RetryWaiting);
    s.unbound();
    s.source.link(ConnectionState::Connected);
    game.stage_elapsed_sec = 60;
    s.source.send(game);
    s.unbound();
    s.source.identity(id);
    s.reading(u"未收到"_s, {}, u"2 级"_s);
    s.session.stop();
    s.unbound();
}

void lifecycle(int id)
{
    Station s;
    s.bind(id);
    s.accept(full, reported, 2999);
    ClientViewModel official(s.session, RunMode::Official, {}, {});
    ClientViewModel preview(s.session, RunMode::Preview, {}, {});
    ClientViewModel invalid(s.session, std::nullopt, {}, {});
    const auto modes = [&] {
        require(official.techCoreReading() == s.view.techCoreReading() && preview.techCoreReading().isEmpty()
                && invalid.techCoreReading().isEmpty(), "incorrect core display mode");
    };
    modes();
    require(!s.session.requestBusinessAction(), "core report authorized a business action");
    require(s.source.core(full, 3000), "expired report rejected");
    s.reading(u"已过期"_s);
    require(s.session.basicState().techCoreMotionState.value.has_value(), "view discarded expired raw data");
    modes();
    s.accept();
    GameData game;
    for (int round : {1, 0, 1, 2}) {
        game.current_round = round;
        s.source.send(game);
        if (round == 2) s.reading();
        else s.reading(u"已收到"_s, reported);
    }
    s.accept();
    s.source.identity(std::nullopt);
    s.unbound(u"缺少编号"_s);
    s.source.identity(102 - id);
    require(s.source.core(full), "invalid mismatched fixture");
    s.unbound(u"身份不符"_s);
    s.source.identity(id);
    s.reading();
    s.accept();
    s.source.identity(id, 3000);
    s.unbound(u"身份已过期"_s);
    s.source.identity(id);
    s.reading();
    s.accept();
    s.source.link(ConnectionState::RetryWaiting);
    s.unbound();
    s.source.link(ConnectionState::Connected);
    require(s.source.core(full), "invalid reconnect fixture");
    s.source.identity(id);
    s.reading();
    s.accept();
    s.session.stop();
    s.unbound();
    s.session.configureIdentity(id, {}, OperatorSeat::Unspecified);
    s.expect({});
    modes();
    s.bind(102 - id);
    s.accept();
    modes();
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        visibility();
        reports();
        independentTopics();
        for (int id : {1, 101}) {
            assemblyResults(id);
            bufferEntries(id);
            assemblyProgress(id);
            assemblyTime(id);
            lifecycle(id);
        }
        std::cout << "Tech core motion state view checks passed\n";
        return 0;
    } catch (const std::exception &error) {
        std::cerr << "Tech core motion state view check failed: " << error.what() << '\n';
        return 1;
    }
}
