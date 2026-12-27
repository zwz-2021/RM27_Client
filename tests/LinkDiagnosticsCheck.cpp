#include "LinkDiagnostics.h"
#include "application/ClientSession.h"
#include "presentation/ClientViewModel.h"
#include "video/UdpVideoStatus.h"

#include <QCoreApplication>
#include <QDateTime>
#include <QDir>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonParseError>
#include <QTemporaryDir>
#include <iostream>
#include <limits>
#include <stdexcept>
#ifdef Q_OS_WIN
#include <qt_windows.h>
#endif

using namespace rm27;

namespace {

void require(bool ok, const char *message)
{
    if (!ok) throw std::runtime_error(message);
}

class Source final : public application::IDataSource {
public:
    void start() override {}
    void stop() override {}
};

QByteArray get(const QString &path)
{
    QFile file(path);
    require(file.open(QIODevice::ReadOnly), "read saved snapshot");
    return file.readAll();
}

QJsonObject child(const QJsonObject &root, const char *name)
{
    return root.value(QLatin1String(name)).toObject();
}

void checkCapture()
{
    Source source;
    application::ClientSession session(source);
    session.configureIdentity(3, "private-host.example:3333 secret=do-not-export", domain::OperatorSeat::Infantry);
    video::UdpVideoStatus udp;
    auto capture = [&] { return client::captureLinkDiagnostics(session, domain::RunMode::Simulation, udp, {}); };
    auto snapshot = capture();
    require(snapshot.value("schema_version").toInt() == 1 && snapshot.size() == 9, "schema version or top-level contract");
    const auto local = QDateTime::fromString(snapshot.value("sampled_at_local").toString(), Qt::ISODateWithMs);
    const auto utc = QDateTime::fromString(snapshot.value("sampled_at_utc").toString(), Qt::ISODateWithMs);
    require(local.isValid() && utc.isValid() && local.toMSecsSinceEpoch() == utc.toMSecsSinceEpoch(),
            "sample timestamps disagree");
    require(snapshot.value("sampled_at_utc").toString().endsWith('Z'), "UTC timestamp not explicit");
    require(child(snapshot, "udp").value("state") == "stopped"
        && child(snapshot, "udp").value("valid_packets_last_second").isNull()
        && child(snapshot, "udp").value("last_valid_packet_age_ms").isNull()
        && child(snapshot, "assembly").value("completed_frames_last_second").isNull(), "stopped or missing data look measured");
    const auto missing = child(child(snapshot, "mqtt"), "topics");
    require(missing.size() == 12 && missing.contains("RobotPerformanceSelectionSync")
        && missing.contains("RuneStatusSync") && missing.contains("Event"), "MQTT topic set");
    for (auto it = missing.begin(); it != missing.end(); ++it)
        require(!it.value().toObject().value("received").toBool() && it.value().toObject().value("stale").isNull(), "missing MQTT sample");
    require(child(snapshot, "decode").value("state") == "not_available"
        && child(snapshot, "decode").value("has_frame").isNull(), "no decoder represented as measured output");

    session.start();
    udp.state = video::UdpVideoState::Bound;
    snapshot = capture();
    require(child(snapshot, "mqtt").value("state") == "connecting"
        && child(snapshot, "session").value("active").toBool()
        && child(snapshot, "udp").value("valid_packets_last_second") == "0"
        && child(snapshot, "assembly").value("completed_frames_last_second") == "0", "bound no-data state");
    source.connectionChanged(domain::ConnectionState::Subscribing, "private connection detail");
    require(child(capture(), "mqtt").value("state") == "subscribing", "subscribing state lost");
    source.connectionChanged(domain::ConnectionState::Connected, "private connection detail");
    domain::RobotStaticData identity;
    identity.robot_id = 3;
    source.basicMessageReceived(identity);
    const auto rune = [&] { return child(child(child(capture(), "mqtt"), "topics"), "RuneStatusSync"); };
    source.basicMessageReceived(domain::RuneStatusSync{2, 4, 7.25f});
    require(rune().size() == 2 && rune().value("received") == true && rune().value("stale") == false,
            "rune not received or business fields exported");
    source.basicMessageReceived(domain::RuneStatusSync{}, 3000);
    require(rune().size() == 2 && rune().value("received") == true && rune().value("stale") == true,
            "empty or expired rune sample lost");
    const auto selection = [&] {
        return child(child(child(capture(), "mqtt"), "topics"), "RobotPerformanceSelectionSync");
    };
    require(!selection().value("received").toBool(), "identity or rune implied a performance selection");
    source.basicMessageReceived(domain::RobotPerformanceSelectionSync{1, 2, 0});
    require(selection().size() == 2 && selection().value("received") == true
            && selection().value("stale") == false, "performance receipt lost or business data exported");
    source.basicMessageReceived(domain::RobotPerformanceSelectionSync{}, 3000);
    require(selection().size() == 2 && selection().value("received") == true
            && selection().value("stale") == true, "empty, stale performance report lost");
    domain::RobotDynamicData dynamic;
    dynamic.current_health = 987654321;
    source.basicMessageReceived(dynamic, 1000);
    source.basicMessageReceived(domain::RobotModuleData{}, 3000);
    source.basicMessageReceived(domain::RobotInjuryData{}, 3000);
    source.basicMessageReceived(domain::RobotRespawnData{}, 3000);
    source.basicMessageReceived(domain::GlobalSpecialMechanismData{}, 3000);
    source.basicMessageReceived(domain::EventData{5, "2"}, 5000);
    source.basicMessageReceived(domain::GameData{}, 0);
    source.diagnosticReceived("do-not-export-raw-diagnostic");
    udp.validPackets = std::numeric_limits<quint64>::max();
    udp.validPacketsLastSecond = 4;
    udp.shortPackets = 2;
    udp.completedFramesLastSecond = 1;
    udp.assembly.completedFrames = 12;
    udp.assembly.timeoutFrames = 1;
    udp.assembly.bufferedBytes = 1234;
    udp.bindAddress = "192.168.12.2";
    udp.bindPort = 3334;
    udp.lastSourceAddress = "192.168.12.1";
    udp.lastSourcePort = 44321;
    udp.lastValidPacketAt.start();
    udp.lastPacketBytes = 11;
    udp.lastHeader = video::UdpVideoHeader{65535, 2, 128};
    udp.lastFrame = video::UdpFrameInfo{65534, 1234, "private-sender", 5555};
    const QJsonObject decode{
        {"state", "playing"}, {"phase", "decoding"}, {"decoded_frames_total", "18446744073709551615"},
        {"decoded_frames_last_second", "3"}, {"presented_frames_last_second", "2"},
        {"dropped_frames_total", "1"}, {"other_source_frames_total", "0"},
        {"pending_frames", 2}, {"pending_bytes", 1234}, {"width", 1920}, {"height", 1080},
        {"has_frame", true}, {"frame_stale", false}, {"sink_attached", true},
        {"error_present", false}, {"diagnostic_present", true},
        {"private_key", "do-not-export-private-key"}, {"error", "C:/private/file.mp4"}};
    snapshot = client::captureLinkDiagnostics(session, domain::RunMode::Simulation, udp, decode);
    const auto mqtt = child(snapshot, "mqtt");
    const auto topics = child(mqtt, "topics");
    require(mqtt.value("state") == "connected" && mqtt.value("diagnostic_present").toBool()
        && child(topics, "RobotDynamicStatus").value("received").toBool()
        && child(topics, "RobotDynamicStatus").value("stale").toBool()
        && child(topics, "RobotModuleStatus").value("received").toBool()
        && child(topics, "RobotModuleStatus").value("stale").toBool()
        && child(topics, "RobotInjuryStat").value("received").toBool()
        && child(topics, "RobotInjuryStat").value("stale").toBool()
        && child(topics, "RobotRespawnStatus").value("received").toBool()
        && child(topics, "RobotRespawnStatus").value("stale").toBool()
        && child(topics, "GlobalSpecialMechanism").value("received").toBool()
        && child(topics, "GlobalSpecialMechanism").value("stale").toBool()
        && child(topics, "Event").value("received").toBool()
        && !child(topics, "Event").value("stale").toBool()
        && !child(topics, "GameStatus").value("stale").toBool(), "MQTT accepted/stale state lost");
    const auto wire = child(snapshot, "udp");
    require(wire.value("valid_packets_total") == "18446744073709551615"
        && wire.value("valid_packets_last_second") == "4" && wire.value("short_packets_total") == "2"
        && wire.value("last_valid_packet_age_ms").toInteger(-1) >= 0
        && child(wire, "last_header").value("frame_id").toInt() == 65535, "UDP counts or packet metadata");
    const auto assembly = child(snapshot, "assembly");
    require(assembly.value("completed_frames_total") == "12"
        && assembly.value("completed_frames_last_second") == "1"
        && assembly.value("buffered_bytes").toInt() == 1234
        && child(assembly, "last_frame").value("bytes").toInt() == 1234, "assembly counts");
    auto decoded = child(snapshot, "decode");
    require(decoded.size() == 16 && decoded.value("state") == "playing"
        && decoded.value("decoded_frames_total") == "18446744073709551615"
        && decoded.value("width").toInt() == 1920 && decoded.value("presented_frames_last_second") == "2",
        "decode whitelist or counts");
    const auto bytes = QJsonDocument(snapshot).toJson();
    for (const auto secret : {"private-host", "do-not-export", "192.168.12", "44321", "private-sender", "C:/private", "987654321"})
        require(!bytes.contains(secret), "private configuration, payload or free-text escaped whitelist");
    require(bytes.size() < client::MaxLinkSnapshotBytes, "normal snapshot exceeds file budget");

    auto requireBaseTopics = [](const QJsonObject &value) {
        const auto base = child(child(value, "mqtt"), "topics");
        require(base.size() == 10 && !base.contains("RuneStatusSync")
            && !base.contains("RobotPerformanceSelectionSync") && !base.contains("SentryStatusSync")
            && !base.contains("TechCoreMotionStateSync")
            && !base.contains("SentryCtrlResult") && !base.contains("DartSelectTargetStatusSync"),
                "rune diagnostics shown for an ineligible source or seat");
    };
    // Active official reception has no local simulation assembly/decoding contract.
    const auto official = client::captureLinkDiagnostics(session, domain::RunMode::Official, udp, decode);
    require(child(official, "udp").value("state") == "bound"
        && child(official, "assembly").value("state") == "not_available"
        && child(official, "assembly").value("completed_frames_total").isNull()
        && child(official, "decode").value("decoded_frames_total").isNull(), "official source falsely claims simulation decode");
    for (const auto mode : {std::optional<domain::RunMode>{domain::RunMode::Preview}, std::optional<domain::RunMode>{}}) {
        const auto unavailable = client::captureLinkDiagnostics(session, mode, udp, decode);
        requireBaseTopics(unavailable);
        require(child(unavailable, "mqtt").value("state") == "not_available"
            && child(unavailable, "udp").value("valid_packets_total").isNull()
            && child(unavailable, "decode").value("state") == "not_available", "unavailable source marked live");
    }
    // No decode string or nested value can become a free-text export channel.
    const auto invalidDecode = client::captureLinkDiagnostics(session, domain::RunMode::Simulation, udp,
        {{"state", "secret"}, {"phase", "secret"}, {"decoded_frames_total", "secret"},
         {"pending_bytes", "secret"}, {"error_present", QJsonObject{{"private", "secret"}}}});
    require(!QJsonDocument(invalidDecode).toJson().contains("secret"), "invalid decode values escaped schema");

    for (const auto state : {video::UdpVideoState::BindFailed, video::UdpVideoState::ReadFailed}) {
        udp.state = state;
        udp.error = "private-path-and-socket-address";
        const auto failed = capture();
        require(child(failed, "udp").value("error_present").toBool()
            && child(failed, "udp").value("valid_packets_last_second").isNull()
            && child(failed, "assembly").value("completed_frames_last_second").isNull()
            && !QJsonDocument(failed).toJson().contains("private-path"), "UDP failure absent or leaked detail");
    }
    source.connectionChanged(domain::ConnectionState::RetryWaiting, "retry detail");
    require(child(capture(), "mqtt").value("state") == "retry_waiting"
        && !child(child(child(capture(), "mqtt"), "topics"), "RobotDynamicStatus").value("received").toBool(),
        "retry retained stale connection data");
    require(!selection().value("received").toBool() && selection().value("stale").isNull(),
            "retry inherited a performance selection");
    source.connectionChanged(domain::ConnectionState::Unavailable, "unavailable detail");
    require(child(capture(), "mqtt").value("state") == "unavailable", "unavailable MQTT state");
    session.stop();
    udp = {};
    require(!child(capture(), "session").value("active").toBool()
        && child(capture(), "udp").value("valid_packets_total") == "0", "stop reset");
    session.start();
    udp.state = video::UdpVideoState::Bound;
    require(child(capture(), "udp").value("valid_packets_last_second") == "0"
        && child(capture(), "udp").value("last_header").isNull(), "restart retained old UDP state");
    session.stop();
    session.configureIdentity(3, "private", domain::OperatorSeat::Unspecified);
    requireBaseTopics(capture());
    session.configureIdentity(1, "private", domain::OperatorSeat::Infantry);
    requireBaseTopics(capture());
    session.configureIdentity(3, "private", domain::OperatorSeat::Heavy);
    requireBaseTopics(capture());
    for (int robotId : {1, 101}) {
        session.configureIdentity(robotId, "private", domain::OperatorSeat::Heavy);
        const auto heavy = capture();
        const auto core = [&] {
            return child(child(child(capture(), "mqtt"), "topics"), "TechCoreMotionStateSync");
        };
        const auto preview = client::captureLinkDiagnostics(session, domain::RunMode::Preview, udp, {});
        requireBaseTopics(preview);
        auto topics = child(child(heavy, "mqtt"), "topics");
        require(topics.contains("Buff"), "missing heavy exchange buff topic");
        topics.remove("Buff");
        require(topics.contains("RobotPosition"), "missing heavy position");
        require(topics.contains("CustomByteBlock"), "missing operator downlink");
        topics.remove("CustomByteBlock");
        require(topics.contains("PenaltyInfo"), "missing operator penalty notification");
        topics.remove("PenaltyInfo");
        topics.remove("RobotPosition");
        topics.remove("TechCoreMotionStateSync");
        require(topics == child(child(preview, "mqtt"), "topics"), "unexpected heavy topics");
        const QJsonObject absent{{"received", false}, {"stale", QJsonValue::Null}};
        const QJsonObject received{{"received", true}, {"stale", false}};
        require(core() == absent, "missing heavy topic or false receipt before connection");
        require(child(heavy, "session").value("seat") == "heavy"
                && child(heavy, "udp").value("state") == "not_available", "heavy diagnostics");
        require(!session.requestBusinessAction() && session.actionFeedback().contains(QStringLiteral("重装席")),
                "stopped heavy seat must reject business actions");
        session.start();
        source.connectionChanged(domain::ConnectionState::Connected, "connected");
        source.basicMessageReceived(domain::TechCoreMotionStateSync{});
        require(core() == absent, "core sample accepted before identity");
        identity.robot_id = robotId;
        source.basicMessageReceived(identity);
        require(core() == absent, "identity implied a core sample");
        source.basicMessageReceived(domain::TechCoreMotionStateSync{
            3987641211U, 3987641212U, 3987641213U, 3987641214U,
            3987641215U, 3987641216U, 3987641217U, 3987641218U});
        require(core() == received, "unexpected core flags or private fields");
        const auto encoded = QJsonDocument(capture()).toJson();
        for (const auto field : {"398764121", "maximum_difficulty_level", "basic_state", "putin_state",
                                 "move_state", "rotate_state", "enemy_core_status", "remain_time_all", "remain_time_step"})
            require(!encoded.contains(field), "core data escaped diagnostics whitelist");
        source.basicMessageReceived(domain::TechCoreMotionStateSync{}, 3000);
        require(core() == QJsonObject{{"received", true}, {"stale", true}}, "empty stale core sample lost");
        source.basicMessageReceived(domain::TechCoreMotionStateSync{});
        require(core() == received, "fresh empty core sample not reported");
        source.connectionChanged(domain::ConnectionState::RetryWaiting, "retry");
        require(core() == absent, "retry retained a core sample");
        session.stop();
        require(core() == absent, "stop retained a core sample");
        session.configureIdentity(robotId, "private", domain::OperatorSeat::Unspecified);
        requireBaseTopics(capture());
    }
    for (int robotId : {6, 106}) {
        session.configureIdentity(robotId, "private", domain::OperatorSeat::Commander);
        const auto commander = capture();
        const auto status = [&] {
            return child(child(child(capture(), "mqtt"), "topics"), "SentryStatusSync");
        };
        const auto result = [&] {
            return child(child(child(capture(), "mqtt"), "topics"), "SentryCtrlResult");
        };
        const auto dart = [&] {
            return child(child(child(capture(), "mqtt"), "topics"), "DartSelectTargetStatusSync");
        };
        auto topics = child(child(commander, "mqtt"), "topics");
        require(topics.contains("RobotPosition"), "missing commander sentry position");
        require(topics.contains("CustomByteBlock"), "missing operator downlink");
        topics.remove("CustomByteBlock");
        require(topics.contains("PenaltyInfo"), "missing operator penalty notification");
        topics.remove("PenaltyInfo");
        topics.remove("RobotPosition");
        topics.remove("SentryStatusSync");
        topics.remove("SentryCtrlResult");
        topics.remove("DartSelectTargetStatusSync");
        const auto preview = client::captureLinkDiagnostics(session, domain::RunMode::Preview, udp, {});
        requireBaseTopics(preview);
        require(topics == child(child(preview, "mqtt"), "topics"), "unexpected commander topics");
        const QJsonObject absent{{"received", false}, {"stale", QJsonValue::Null}};
        require(status() == absent && result() == absent && dart() == absent,
                "missing commander topic or false receipt before connection");
        require(child(commander, "session").value("seat") == "commander"
                && child(commander, "udp").value("state") == "not_available", "commander diagnostics");
        require(!session.requestBusinessAction() && session.actionFeedback().contains(QStringLiteral("指挥席")),
                "stopped commander seat must reject business actions");
        session.start();
        source.connectionChanged(domain::ConnectionState::Connected, "connected");
        identity.robot_id = robotId;
        source.basicMessageReceived(identity);
        require(status() == absent && result() == absent, "identity implied a sentry report");
        source.basicMessageReceived(domain::SentryStatusSync{3987641201U, false, true});
        require(result() == absent, "a sentry posture implied a result");
        source.basicMessageReceived(domain::SentryCtrlResult{3987641202U, 3987641203U});
        const QJsonObject received{{"received", true}, {"stale", false}};
        require(result() == received && dart() == absent, "unexpected result or dart flags");
        source.basicMessageReceived(domain::DartSelectTargetStatusSync{3987641204U, 3987641205U});
        require(dart() == received, "unexpected dart flags or private fields");
        const auto populated = capture();
        require(status() == QJsonObject{{"received", true}, {"stale", false}},
                "sentry receipt lost or business fields exported");
        const auto encoded = QJsonDocument(populated).toJson();
        for (const auto field : {"3987641201", "posture_id", "is_weakened", "is_powered",
                                 "3987641202", "3987641203", "command_id", "result_code",
                                 "3987641204", "3987641205", "target_id", "\"open\""})
            require(!encoded.contains(field), "commander business data escaped whitelist");
        source.basicMessageReceived(domain::SentryStatusSync{}, 3000);
        require(status() == QJsonObject{{"received", true}, {"stale", true}}, "empty stale sentry report lost");
        require(result() == received && dart() == received, "expired posture marked another report stale");
        source.basicMessageReceived(domain::DartSelectTargetStatusSync{}, 3000);
        require(dart() == QJsonObject{{"received", true}, {"stale", true}}, "empty stale dart report lost");
        source.basicMessageReceived(domain::SentryCtrlResult{});
        require(result() == received, "empty result missing from diagnostics");
        session.stop();
        require(status() == absent && result() == absent && dart() == absent, "stop retained commander report");
        session.configureIdentity(robotId, "private", domain::OperatorSeat::Unspecified);
        const auto unspecified = capture();
        requireBaseTopics(unspecified);
        require(child(unspecified, "session").value("seat") == "unspecified",
                "diagnostics inferred commander seat from aerial ID");
    }
    session.configureIdentity(1, "private", domain::OperatorSeat::Unspecified);
    require(child(capture(), "udp").value("state") == "not_available", "unconfigured seat claims UDP");
}

void checkSave()
{
    QTemporaryDir directory;
    require(directory.isValid(), "temporary directory");
    const auto path = directory.filePath(QStringLiteral("中文 目录/link-snapshot.json"));
    const QJsonObject first{{"schema_version", 1}, {"sequence", 1}};
    const auto saved = client::saveLinkDiagnostics(path, first);
    require(saved.success && saved.path == path && saved.error.isEmpty(), "initial save in Unicode directory");
    QJsonParseError parseError;
    require(QJsonDocument::fromJson(get(path), &parseError).object() == first
        && parseError.error == QJsonParseError::NoError, "invalid saved JSON");
    const QJsonObject second{{"schema_version", 1}, {"sequence", 2}};
    require(client::saveLinkDiagnostics(path, second).success
        && QJsonDocument::fromJson(get(path)).object() == second, "replace existing snapshot");
    const auto good = get(path);
    const auto tooLarge = client::saveLinkDiagnostics(path,
        {{"too_large", QString(client::MaxLinkSnapshotBytes, QChar('x'))}});
    require(!tooLarge.success && !tooLarge.error.isEmpty() && get(path) == good, "oversized snapshot altered previous file");
    const auto noDirectory = client::saveLinkDiagnostics(path + "/child.json", first);
    require(!noDirectory.success && !noDirectory.error.isEmpty() && get(path) == good, "file used as parent directory");
    const auto directoryTarget = client::saveLinkDiagnostics(directory.path(), first);
    require(!directoryTarget.success && !directoryTarget.error.isEmpty(), "directory used as file");
    require(!client::saveLinkDiagnostics({}, first).success, "empty destination accepted");
#ifdef Q_OS_WIN
    // Keep the existing snapshot readable while denying atomic replacement.
    HANDLE held = CreateFileW(reinterpret_cast<LPCWSTR>(path.utf16()), GENERIC_READ,
        FILE_SHARE_READ | FILE_SHARE_WRITE, nullptr, OPEN_EXISTING, FILE_ATTRIBUTE_NORMAL, nullptr);
    require(held != INVALID_HANDLE_VALUE, "hold snapshot without delete sharing");
    const auto blocked = client::saveLinkDiagnostics(path, first);
    CloseHandle(held);
    require(!blocked.success && !blocked.error.isEmpty() && get(path) == good, "failed atomic replacement damaged old snapshot");
#endif
    require(client::saveLinkDiagnostics(path, first).success
        && QJsonDocument::fromJson(get(path)).object() == first, "retry after failure");
    const auto files = QDir(QFileInfo(path).absolutePath()).entryList(QDir::Files | QDir::Hidden | QDir::System);
    require(files == QStringList{QStringLiteral("link-snapshot.json")}, "repeated/failed saves accumulated files");
}

void checkRepeatedRequests()
{
    Source source;
    application::ClientSession session(source);
    presentation::ClientViewModel view(session, domain::RunMode::Simulation, {}, {});
    int calls = 0;
    view.setDiagnosticSnapshotSaver([&] { ++calls; });
    view.saveDiagnosticSnapshot();
    require(view.snapshotSaving() && calls == 1, "first save request not started");
    view.saveDiagnosticSnapshot();
    view.saveDiagnosticSnapshot();
    require(view.snapshotSaving() && calls == 1, "busy save queued duplicate work");
    view.finishDiagnosticSnapshotSave(true, "saved");
    require(!view.snapshotSaving() && !view.snapshotSaveFeedback().isEmpty(), "success did not finish request");
    view.saveDiagnosticSnapshot();
    require(view.snapshotSaving() && calls == 2, "success prevented another save");
    view.finishDiagnosticSnapshotSave(false, "failure");
    require(!view.snapshotSaving() && !view.snapshotSaveFeedback().isEmpty(), "failure left request busy");
    view.saveDiagnosticSnapshot();
    require(view.snapshotSaving() && calls == 3, "failure prevented retry");
    view.finishDiagnosticSnapshotSave(true, "saved after failure");
}

} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    try {
        checkCapture();
        checkSave();
        checkRepeatedRequests();
        std::cout << "PASS: typed snapshot states, private-data whitelist, 64-bit counts, bounded atomic save and failure recovery\n";
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
