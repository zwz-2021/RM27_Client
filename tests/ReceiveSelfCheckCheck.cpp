#include "application/ClientSession.h"
#include "presentation/ClientViewModel.h"

#include <QCoreApplication>
#include <QEventLoop>
#include <QTimer>
#include <iostream>
#include <stdexcept>

using namespace rm27;

namespace {

void require(bool passed, const char *reason)
{
    if (!passed) throw std::runtime_error(reason);
}

class Source final : public application::IDataSource {
public:
    void start() override { emit connectionChanged(domain::ConnectionState::Connected, "ready"); }
    void stop() override { emit basicMessageReceived(domain::RobotModuleData{}); }
    void send(const domain::BasicMessage &message, qint64 ageMs = 0) { emit basicMessageReceived(message, ageMs); }
};

QVariantMap row(const presentation::ClientViewModel &view, const QString &id)
{
    for (const auto &value : view.selfCheckRows()) {
        const auto result = value.toMap();
        if (result.value("id") == id) return result;
    }
    throw std::runtime_error(("missing self-check row: " + id).toStdString());
}

void state(const presentation::ClientViewModel &view, const QString &id, const QString &expected)
{
    const auto value = row(view, id);
    if (value.value("state") != expected)
        throw std::runtime_error((id + ": expected " + expected + ", got " + value.value("text").toString()).toStdString());
    require(!value.value("reason").toString().isEmpty(), "check has no observable reason");
}

void waitMs(int milliseconds)
{
    QEventLoop wait;
    QTimer::singleShot(milliseconds, &wait, &QEventLoop::quit);
    wait.exec();
}

domain::RobotModuleData onlineModules()
{
    domain::RobotModuleData values;
    values.power_manager = values.rfid = values.light_strip = values.small_shooter = 1;
    values.uwb = values.armor = values.video_transmission = values.capacitor = values.main_controller = 1;
    // Explicitly bad-looking, but inapplicable values must not fail infantry.
    values.big_shooter = 0;
    values.modular_42mm = 0;
    return values;
}

void checkStateAndLifecycle()
{
    Source source;
    application::ClientSession session(source);
    session.configureIdentity(3, "local test", domain::OperatorSeat::Infantry);
    presentation::ClientViewModel view(session, domain::RunMode::Simulation, {}, {});
    const QStringList primary{"mqtt", "identity", "modules", "udp", "assembly", "decode", "delivery"};
    for (const auto &id : primary) state(view, id, "stopped");
    for (const auto &id : {"controller", "authorization", "physical_installation", "official_video", "field_conditions"})
        state(view, id, "unverified");

    session.start();
    state(view, "mqtt", "ready");
    for (const auto &id : {"identity", "modules", "udp", "assembly", "decode"}) state(view, id, "missing");
    source.send(onlineModules());
    state(view, "modules", "missing"); // Unbound data is never replayed.

    domain::RobotStaticData identity;
    identity.robot_id = 3;
    source.send(identity);
    state(view, "identity", "ready");
    state(view, "modules", "missing");
    state(view, "module_big_shooter", "not_applicable");
    state(view, "module_modular_42mm", "not_applicable");
    source.send(onlineModules());
    state(view, "modules", "ready");
    state(view, "module_power_manager", "ready");
    auto values = onlineModules();
    values.power_manager = 0;
    values.rfid = 2;
    values.armor.reset();
    source.send(values);
    state(view, "modules", "error");
    state(view, "module_power_manager", "error");
    state(view, "module_rfid", "error");
    state(view, "module_armor", "missing");
    require(row(view, "module_power_manager").value("reason").toString().contains("离线（0）")
        && row(view, "module_rfid").value("reason").toString().contains("安装不规范"), "0 and 2 reasons conflated");
    source.send(domain::RobotModuleData{});
    state(view, "modules", "missing");
    source.send(onlineModules(), 3000);
    state(view, "modules", "stale");
    source.send(onlineModules());
    source.send(identity, 3000);
    state(view, "identity", "stale");
    state(view, "modules", "stale");
    state(view, "module_power_manager", "stale"); // Even a still-fresh module needs current identity.
    source.send(identity);
    state(view, "modules", "ready");
    identity.robot_id = 103;
    source.send(identity);
    state(view, "identity", "error");
    state(view, "modules", "error");
    require(row(view, "identity").value("reason").toString().contains("103"), "rejected identity not explained");
    identity.robot_id.reset();
    source.send(identity);
    state(view, "identity", "error");
    require(row(view, "identity").value("reason").toString().contains("未提供"), "missing wire identity not explained");
    identity.robot_id = 3;
    source.send(identity);
    state(view, "modules", "missing");
    source.send(onlineModules());

    video::UdpVideoStatus udp;
    udp.state = video::UdpVideoState::Bound;
    udp.shortPackets = 200;
    // Totals and cached frame metadata are deliberately nonzero. Freshness
    // must use current timestamps, not historical success or bad packet traffic.
    udp.validPackets = 100;
    udp.assembly.completedFrames = 100;
    udp.lastFrame = video::UdpFrameInfo{1, 100, "127.0.0.1", 10001};
    view.setUdpStatus(udp);
    state(view, "udp", "missing");
    state(view, "assembly", "missing");
    udp.lastValidPacketAt.start();
    view.setUdpStatus(udp);
    state(view, "udp", "ready");
    state(view, "assembly", "missing");
    require(row(view, "assembly").value("reason").toString().contains("已有有效包"), "packet vs frame boundary hidden");
    udp.lastCompletedFrameAt.start();
    view.setUdpStatus(udp);
    view.setVideoReceiveHealth({video::VideoReceiveState::Waiting, true, {}});
    state(view, "assembly", "ready");
    state(view, "decode", "missing");
    require(row(view, "decode").value("reason").toString().contains("参数集和关键帧"), "decode starting point hidden");
    view.setVideoReceiveHealth({video::VideoReceiveState::Playing, false, {}});
    state(view, "decode", "ready");
    // Receiving a periodic score does not establish link, identity or video health.
    {
        const auto rows = view.selfCheckRows();
        const auto summary = view.selfCheckSummary();
        for (const auto age : {0, 3000}) {
            source.send(domain::RuneStatusSync{2, 4, 7.25f}, age);
            const auto &rune = session.basicState().rune;
            require(rune.value && rune.stale == (age == 3000), "expected live then expired rune");
            require(view.selfCheckRows() == rows && view.selfCheckSummary() == summary,
                    "rune affected the receive self-check");
            source.send(domain::RobotPerformanceSelectionSync{1, 2, 0}, age);
            const auto &selection = session.basicState().performanceSelection;
            require(selection.value && selection.stale == (age == 3000), "expected live then expired selection");
            require(view.selfCheckRows() == rows && view.selfCheckSummary() == summary,
                    "performance selection affected the receive self-check");
        }
    }
    // MQTT recovery is independent of the still-running UDP/decoder path.
    source.connectionChanged(domain::ConnectionState::RetryWaiting, "broker disconnected");
    state(view, "mqtt", "error");
    state(view, "identity", "missing");
    state(view, "modules", "missing");
    state(view, "udp", "ready");
    state(view, "assembly", "ready");
    state(view, "decode", "ready");
    source.connectionChanged(domain::ConnectionState::Connected, "reconnected");
    source.send(onlineModules());
    state(view, "modules", "missing");
    source.send(identity);
    source.send(onlineModules());
    state(view, "modules", "ready");

    waitMs(1250); // The ViewModel's real timer must expire idle UDP and assembly.
    state(view, "udp", "stale");
    state(view, "assembly", "stale");
    view.setVideoReceiveHealth({video::VideoReceiveState::Stale, false, {}});
    state(view, "decode", "stale");
    udp.lastValidPacketAt.start();
    view.setUdpStatus(udp);
    state(view, "udp", "ready");
    state(view, "assembly", "stale");
    state(view, "decode", "stale");
    view.setVideoReceiveHealth({video::VideoReceiveState::Stale, true, {}});
    require(row(view, "decode").value("reason").toString().contains("旧画面已过期"), "old frame restored by new undecodable input");
    udp.lastCompletedFrameAt.start();
    view.setUdpStatus(udp);
    view.setVideoReceiveHealth({video::VideoReceiveState::Playing, false, {}});
    state(view, "assembly", "ready");
    state(view, "decode", "ready");
    view.setVideoReceiveHealth({video::VideoReceiveState::Error, false, "FFmpeg test failure"});
    state(view, "decode", "error");
    require(row(view, "decode").value("reason").toString().contains("FFmpeg test failure"), "decoder error missing");
    for (const auto failure : {video::UdpVideoState::BindFailed, video::UdpVideoState::ReadFailed}) {
        udp.state = failure;
        udp.error = QStringLiteral("test socket failure");
        view.setUdpStatus(udp);
        for (const auto &id : {"udp", "assembly", "decode"}) state(view, id, "error");
    }
    session.stop();
    for (const auto &id : primary) state(view, id, "stopped");
    // Mirror composition-root teardown/start. Late producer updates while
    // stopped cannot relabel rows as ready and a restart starts with no samples.
    view.setVideoReceiveHealth({video::VideoReceiveState::Playing, false, {}});
    state(view, "decode", "stopped");
    view.setVideoReceiveHealth({});
    view.setUdpStatus({});
    session.start();
    for (const auto &id : {"identity", "modules", "udp", "assembly", "decode"}) state(view, id, "missing");
    require(view.selfCheckSummary().contains("不代表比赛合格"), "self-check claims competition approval");
    session.stop();
}

void checkHeavy(int robot, domain::RunMode mode)
{
    Source source;
    application::ClientSession session(source);
    session.configureIdentity(robot, "local test", domain::OperatorSeat::Heavy);
    presentation::ClientViewModel view(session, mode, {}, {});
    require(view.selfCheckRows().size() == 19, "unexpected heavy check count");
    for (const auto &id : {"mqtt", "identity", "modules"}) state(view, id, "stopped");
    for (const auto &id : {"controller", "authorization", "physical_installation", "official_video", "field_conditions"})
        state(view, id, "unverified");
    require(row(view, "controller").value("reason").toString().contains("重装席"), "wrong controller scope");

    session.start();
    state(view, "mqtt", "ready");
    auto values = onlineModules();
    values.small_shooter = 2; // Not fitted to heavy in fabrication table 3-3.
    values.big_shooter = 1;
    source.send(values);
    state(view, "identity", "missing");
    domain::RobotStaticData identity;
    identity.robot_id = robot;
    identity.robot_type = 3; // P-003: a matching ID still defines the role.
    source.send(identity);
    state(view, "modules", "missing");
    state(view, "module_small_shooter", "not_applicable");
    for (unsigned permission : {0u, 1u}) {
        values.modular_42mm = permission;
        source.send(values);
        state(view, "module_big_shooter", "ready");
        state(view, "module_modular_42mm", "reported");
        state(view, "modules", "ready");
        const auto reason = row(view, "module_modular_42mm").value("reason").toString();
        require(reason.startsWith(permission ? "拥有安装权限（1）" : "未拥有安装权限（0）"),
                "installation permission misreported");
        require(view.selfCheckSummary().startsWith("就绪 12 项 · 待处理 0 项 · 不适用 1 项 · 未验证 5 项 · 已收到权限值 1 项"),
                "permission counted as a healthy or broken device");
    }

    // Video inputs outside this seat cannot supply a check result.
    const auto ready = view.selfCheckRows();
    video::UdpVideoStatus udp;
    udp.state = video::UdpVideoState::Bound;
    udp.lastValidPacketAt.start();
    udp.lastCompletedFrameAt.start();
    view.setUdpStatus(udp);
    view.setVideoReceiveHealth({video::VideoReceiveState::Playing, false, {}});
    require(view.selfCheckRows() == ready, "infantry video state reached the heavy check");
    values.big_shooter = 2;
    values.power_manager = 0;
    values.armor.reset();
    source.send(values);
    state(view, "modules", "error");
    state(view, "module_modular_42mm", "reported");
    state(view, "module_big_shooter", "error");
    state(view, "module_power_manager", "error");
    state(view, "module_armor", "missing");
    require(row(view, "modules").value("reason").toString().startsWith("2 个"), "inapplicable fault counted");

    values.big_shooter = values.power_manager = values.armor = 1;
    values.modular_42mm.reset();
    source.send(values);
    state(view, "module_modular_42mm", "missing");
    state(view, "modules", "missing");
    values.modular_42mm = 1;
    source.send(values, 3000);
    state(view, "modules", "stale");
    state(view, "module_modular_42mm", "stale");
    state(view, "module_small_shooter", "not_applicable");
    source.send(values);
    source.send(identity, 3000);
    state(view, "identity", "stale");
    state(view, "modules", "stale");

    identity.robot_id = 102 - robot;
    source.send(identity);
    state(view, "identity", "error");
    state(view, "module_modular_42mm", "error");
    identity.robot_id = robot;
    source.send(identity);
    state(view, "modules", "missing");
    source.send(values);
    source.connectionChanged(domain::ConnectionState::RetryWaiting, "retry");
    state(view, "mqtt", "error");
    state(view, "identity", "missing");
    source.start();
    source.send(identity);
    state(view, "modules", "missing");
    source.send(values);
    require(view.selfCheckRows() == ready, "new heavy samples did not restore reception");
    session.stop();
    for (const auto &id : {"mqtt", "identity", "modules", "module_modular_42mm"}) state(view, id, "stopped");
    session.configureIdentity(3, "invalid heavy", domain::OperatorSeat::Heavy);
    require(view.selfCheckRows().isEmpty(), "heavy check accepted a mismatched seat");
    session.configureIdentity(6, "commander", domain::OperatorSeat::Commander);
    state(view, "identity", "stopped");
    require(row(view, "controller").value("reason").toString().contains("指挥席"),
            "heavy guidance survived a switch to commander");
    session.configureIdentity(robot, "preview", domain::OperatorSeat::Heavy);
    presentation::ClientViewModel preview(session, domain::RunMode::Preview, {}, {});
    require(preview.selfCheckRows().isEmpty(), "heavy preview claimed reception");
}

void checkCommander(int robot, domain::RunMode mode)
{
    Source source;
    application::ClientSession session(source);
    session.configureIdentity(robot, "commander", domain::OperatorSeat::Commander);
    presentation::ClientViewModel view(session, mode, {}, {});
    require(view.selfCheckRows().size() == 19, "unexpected commander check count");
    for (const auto &id : {"mqtt", "identity", "modules"}) state(view, id, "stopped");
    session.start();
    state(view, "mqtt", "ready");
    source.send(onlineModules());
    state(view, "identity", "missing");
    domain::RobotStaticData identity;
    identity.robot_id = robot;
    identity.robot_type = 7; // P-003: the sentry type must not override the aerial ID.
    source.send(identity);
    state(view, "modules", "missing");
    state(view, "module_video_transmission", "missing");

    // Fabrication table 3-3 and communication §2.2.12: independently exercise
    // missing, offline, online and invalid installation on each aerial field.
    using Value = decltype(domain::RobotModuleData::power_manager);
    const Value options[] = {std::nullopt, 0u, 1u, 2u};
    const auto expected = [](Value value) {
        if (!value) return "missing";
        return *value == 1 ? "ready" : "error";
    };
    for (auto power : options) {
        for (auto video : options) {
            for (auto main : options) {
                auto values = onlineModules();
                values.power_manager = power;
                values.video_transmission = video;
                values.main_controller = main;
                values.armor = 2;
                values.modular_42mm = 1;
                source.send(values);
                state(view, "module_power_manager", expected(power));
                state(view, "module_video_transmission", expected(video));
                state(view, "module_main_controller", expected(main));
                for (const auto &id : {"rfid", "light_strip", "small_shooter", "big_shooter",
                                       "uwb", "armor", "capacitor", "modular_42mm"})
                    state(view, QStringLiteral("module_") + id, "not_applicable");
                int ready = 0, faults = 0;
                for (auto value : {power, video, main}) {
                    if (value == 1) ++ready;
                    else if (value) ++faults;
                }
                state(view, "modules", faults ? "error" : ready == 3 ? "ready" : "missing");
                const int total = 2 + ready + (ready == 3 ? 1 : 0);
                const auto summary = QStringLiteral("就绪 %1 项 · 待处理 %2 项 · 不适用 8 项 · 未验证 5 项。")
                                         .arg(total).arg(6 - total);
                require(view.selfCheckSummary().startsWith(summary), "wrong commander summary");
            }
        }
    }

    source.send(onlineModules());
    const auto ready = view.selfCheckRows();
    for (const auto &id : {"controller", "authorization", "physical_installation", "official_video", "field_conditions"})
        state(view, id, "unverified");
    require(row(view, "official_video").value("reason").toString().contains("图传模块在线不能证明有画面"),
            "commander inferred video from module health");
    video::UdpVideoStatus udp;
    udp.state = video::UdpVideoState::Bound;
    udp.lastValidPacketAt.start();
    udp.lastCompletedFrameAt.start();
    view.setUdpStatus(udp);
    view.setVideoReceiveHealth({video::VideoReceiveState::Playing, false, {}});
    require(view.selfCheckRows() == ready, "infantry receiver affected commander self-check");
    source.send(onlineModules(), 3000);
    state(view, "modules", "stale");
    state(view, "module_main_controller", "stale");
    state(view, "module_modular_42mm", "not_applicable");
    source.send(identity, 3000);
    state(view, "identity", "stale");
    identity.robot_id = 112 - robot;
    source.send(identity);
    state(view, "identity", "error");
    identity.robot_id = robot;
    source.send(identity);
    state(view, "modules", "missing");
    source.send(onlineModules());
    require(view.selfCheckRows() == ready, "commander data did not recover");
    session.stop();
    state(view, "module_video_transmission", "stopped");
    for (int invalid : {1, 3, 7, 46, 56, 107}) {
        session.configureIdentity(invalid, "wrong seat", domain::OperatorSeat::Commander);
        require(view.selfCheckRows().isEmpty(), "non-aerial ID claimed commander coverage");
    }
    session.configureIdentity(robot, "preview", domain::OperatorSeat::Commander);
    presentation::ClientViewModel preview(session, domain::RunMode::Preview, {}, {});
    require(preview.selfCheckRows().isEmpty(), "commander preview claimed reception");
}

void checkScope()
{
    Source source;
    application::ClientSession session(source);
    session.configureIdentity(3, "official", domain::OperatorSeat::Infantry);
    presentation::ClientViewModel official(session, domain::RunMode::Official, {}, {});
    session.start();
    state(official, "assembly", "missing");
    state(official, "decode", "missing");
    state(official, "delivery", "missing");
    session.stop();
    session.configureIdentity(3, "preview", domain::OperatorSeat::Unspecified);
    require(official.selfCheckRows().isEmpty(), "unsupported seat claimed covered");
    presentation::ClientViewModel preview(session, domain::RunMode::Preview, {}, {});
    require(preview.selfCheckRows().isEmpty(), "preview heartbeat treated as real self-check");
}

} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        checkStateAndLifecycle();
        checkScope();
        checkHeavy(1, domain::RunMode::Simulation);
        checkHeavy(101, domain::RunMode::Official);
        checkCommander(6, domain::RunMode::Simulation);
        checkCommander(106, domain::RunMode::Official);
        std::cout << "PASS: receive self-check identity/module states, independent links, video freshness, failures, scope and restart\n";
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
