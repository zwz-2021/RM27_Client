#include "ClientApplication.h"
#include "DisplayMetrics.h"
#include "HeavyControlFocus.h"
#include "LinkDiagnostics.h"
#include "VideoPlayback.h"

#include "application/ClientSession.h"
#include "config/AppConfig.h"
#include "diagnostics/JsonlLogger.h"
#include "presentation/ClientViewModel.h"
#include "presentation/ControllerMonitor.h"
#include "transport/ControllerSerial.h"
#include "transport/MockDataSource.h"
#include "transport/MqttDataSource.h"
#include "transport/UdpVideoReceiver.h"
#include "transport/UnavailableDataSource.h"

#include <QCommandLineParser>
#include <QDateTime>
#include <QDebug>
#include <QDir>
#include <QFileInfo>
#include <QFutureWatcher>
#include <QGuiApplication>
#include <QJsonDocument>
#include <QJsonObject>
#include <QPointer>
#include <QQmlApplicationEngine>
#include <QQuickStyle>
#include <QStandardPaths>
#include <QtConcurrentRun>
#include <QWindow>

#include <memory>
#include <optional>

namespace rm27::client {
namespace {

using application::ClientSession;
using presentation::ClientViewModel;
using transport::UdpVideoReceiver;
using video::UdpVideoState;
using Trace = VideoPlayback::Trace;

QString logDirectory(const QCommandLineParser &parser, const config::AppConfig &settings,
                     const QString &configPath)
{
    // 命令行相对路径基于当前工作目录；配置中的相对路径基于配置文件目录。
    if (parser.isSet(QStringLiteral("log-dir"))) {
        return QDir(parser.value(QStringLiteral("log-dir"))).absolutePath();
    }
    if (!settings.logging.directory.isEmpty()) {
        const QDir base = configPath.startsWith(":/")
            ? QDir::current() : QFileInfo(configPath).absoluteDir();
        return QDir::cleanPath(base.absoluteFilePath(settings.logging.directory));
    }
    return QDir(QStandardPaths::writableLocation(QStandardPaths::AppLocalDataLocation))
        .filePath(QStringLiteral("logs"));
}

QString assemblyPeaks(const video::VideoFrameAssemblyPeaks &peaks)
{
    const QJsonObject values{
        {QStringLiteral("frameBytes"), peaks.frameBytes},
        {QStringLiteral("frameFragments"), peaks.frameFragments},
        {QStringLiteral("pendingFrames"), peaks.pendingFrames},
        {QStringLiteral("bufferedBytes"), peaks.bufferedBytes},
        {QStringLiteral("bufferedFragments"), peaks.bufferedFragments},
    };
    return QString::fromUtf8(QJsonDocument(values).toJson(QJsonDocument::Compact));
}

void parseOptions(QCommandLineParser &parser, QGuiApplication &app)
{
    parser.setApplicationDescription(QStringLiteral("RM27 Client"));
    parser.addHelpOption();
    parser.addVersionOption();
    parser.addOption({QStringLiteral("config"), QStringLiteral("JSON configuration file"),
                      QStringLiteral("path"), QStringLiteral(":/RM27/Client/defaults.json")});
    parser.addOption({QStringLiteral("log-dir"), QStringLiteral("Override log directory"),
                      QStringLiteral("path")});
    parser.addOption({QStringLiteral("trace-simulated-video"),
                      QStringLiteral("Log up to 32 input assembly times and hashes, 32 decoded pixel hashes "
                                     "with first sink delivery times, assembly peaks, queue and display timing summaries for local simulation")});
    parser.addOption({QStringLiteral("trace-simulated-replay"),
                      QStringLiteral("Extend local simulation video tracing to 4096 inputs and pictures per reception")});
    parser.addOption({QStringLiteral("trace-simulated-timeline"),
                      QStringLiteral("Record bounded assembly and delivery times with ordered digests for long local replays")});
    parser.process(app);
}

Trace videoTrace(const QCommandLineParser &parser)
{
    if (parser.isSet(QStringLiteral("trace-simulated-timeline"))) {
        return Trace::Timeline;
    }
    if (parser.isSet(QStringLiteral("trace-simulated-replay"))) {
        return Trace::Replay;
    }
    return parser.isSet(QStringLiteral("trace-simulated-video")) ? Trace::Prefix : Trace::Off;
}

QString clientLogPath(const QCommandLineParser &parser, const config::AppConfig &settings,
                      const QString &configPath)
{
    const QString fileName = QStringLiteral("client-%1-%2.jsonl")
        .arg(QDateTime::currentDateTimeUtc().toString(QStringLiteral("yyyyMMdd-HHmmss-zzz")))
        .arg(QCoreApplication::applicationPid());
    return QDir(logDirectory(parser, settings, configPath)).filePath(fileName);
}

// 启动错误沿用首屏提示。运行中首次失败后停写，避免每条报文都重试或递归记录。
class ClientLog {
public:
    QString start(const QString &path, const config::ConfigResult &result)
    {
        const QString level = result.config ? QStringLiteral("info") : QStringLiteral("error");
        // 文本诊断按次限量，退出后由操作者决定是否保留整组文件。
        constexpr qint64 partLimitBytes = 4 * 1024 * 1024;
        open_ = logger_.open(path, partLimitBytes)
            && logger_.write(level, QStringLiteral("client.start"), result.error)
            && logger_.write(QStringLiteral("info"), QStringLiteral("client.build"),
                             QCoreApplication::applicationVersion());
        if (open_) {
            return result.error;
        }
        return result.error.isEmpty() ? logger_.errorString() : result.error + '\n' + logger_.errorString();
    }

    void bindErrors(ClientViewModel &viewModel)
    {
        viewModel_ = &viewModel;
    }

    void write(const QString &level, const QString &event, const QString &detail = {})
    {
        if (!open_ || logger_.write(level, event, detail)) {
            return;
        }
        open_ = false;
        const auto error = logger_.errorString();
        qWarning().noquote() << error;
        if (viewModel_) {
            viewModel_->setLogWriteError(error);
        }
    }

private:
    diagnostics::JsonlLogger logger_;
    // 退出时会话可能晚于展示模型销毁。
    QPointer<ClientViewModel> viewModel_;
    bool open_ = false;
};

std::unique_ptr<application::IDataSource> createSource(const config::ConfigResult &result)
{
    if (!result.config) {
        return std::make_unique<transport::UnavailableDataSource>();
    }
    const auto &settings = *result.config;
    if (settings.mode == domain::RunMode::Preview) {
        return std::make_unique<transport::MockDataSource>(settings.simulation.intervalMs);
    }
    const auto &mqtt = settings.mqtt;
    return std::make_unique<transport::MqttDataSource>(
        mqtt.host, mqtt.port, mqtt.robotId, mqtt.connectTimeoutMs, settings.seat);
}

void configureIdentity(ClientSession &session, const config::AppConfig &settings)
{
    const auto &mqtt = settings.mqtt;
    const QString source = settings.mode == domain::RunMode::Preview
        ? QStringLiteral("内置演示心跳（不连接 MQTT）")
        : QStringLiteral("MQTT %1:%2 · 连接机器人 clientID %3 · 终端 IP 由系统配置")
              .arg(mqtt.host).arg(mqtt.port).arg(mqtt.robotId);
    session.configureAccess(mqtt.robotId, source, settings.seat, settings.permissions);
}

void bindSessionLog(ClientSession &session, ClientLog &log)
{
    QObject::connect(&session, &ClientSession::stateChanged, &session, [&session, &log] {
        log.write(QStringLiteral("info"), QStringLiteral("session.state"), session.connectionDetail());
    });
    QObject::connect(&session, &ClientSession::diagnosticChanged, &session, [&session, &log] {
        log.write(QStringLiteral("warning"), QStringLiteral("session.diagnostic"), session.diagnostic());
    });
}

std::unique_ptr<VideoPlayback> createDecoder(UdpVideoReceiver &udp, ClientViewModel &viewModel,
                                             ClientLog &log, Trace trace, domain::RunMode mode)
{
    auto decoder = std::make_unique<VideoPlayback>(udp, trace, mode);
    QObject::connect(decoder.get(), &VideoPlayback::statusChanged,
                     &viewModel, &ClientViewModel::setVideoDecodeText);
    QObject::connect(decoder.get(), &VideoPlayback::decodeRateChanged,
                     &viewModel, &ClientViewModel::setVideoDecodeRateText);
    QObject::connect(decoder.get(), &VideoPlayback::presentationRateChanged,
                     &viewModel, &ClientViewModel::setVideoPresentationRateText);
    QObject::connect(decoder.get(), &VideoPlayback::receiveHealthChanged,
                     &viewModel, &ClientViewModel::setVideoReceiveHealth);
    QObject::connect(decoder.get(), &VideoPlayback::logRecord, &viewModel,
                     [&log](const QString &level, const QString &event, const QString &detail) {
        log.write(level, event, detail);
    });
    // UDP 接收器比展示模型活得久，视频控件可能已经随窗口卸载。
    viewModel.setVideoReader([&udp, output = QPointer<VideoPlayback>(decoder.get())] {
        if (!output) {
            return QVariantMap{};
        }
        return captureVideoReading(udp.diagnosticStatus(), output->diagnosticSnapshot(), output->currentDelivery());
    });
    return decoder;
}

void bindVideoReception(ClientSession &session, UdpVideoReceiver &udp, ClientViewModel &viewModel,
                        const config::AppConfig &settings, Trace trace, ClientLog &log)
{
    QObject::connect(&udp, &UdpVideoReceiver::statusChanged, &viewModel, [&udp, &viewModel, &log] {
        const auto &status = udp.status();
        viewModel.setUdpStatus(status);
        if (status.state == UdpVideoState::ReadFailed) {
            log.write(QStringLiteral("warning"), QStringLiteral("video.read_failed"), viewModel.udpBindingText());
        }
    });

    // MQTT 重订阅仍属同一次操作员会话。只在会话启动时按当前席位绑定一次 UDP。
    QObject::connect(&session, &ClientSession::stateChanged, &viewModel, [&, trace] {
        const auto &status = udp.status();
        if (session.active()) {
            if (!viewModel.videoReception() || status.state != UdpVideoState::Stopped) {
                return;
            }
            const auto &video = settings.video;
            const bool bound = udp.start(video.bindAddress, static_cast<quint16>(video.port), true);
            log.write(bound ? QStringLiteral("info") : QStringLiteral("warning"),
                      bound ? QStringLiteral("video.bound") : QStringLiteral("video.bind_failed"),
                      viewModel.udpBindingText());
            return;
        }
        if (status.state == UdpVideoState::Stopped) {
            return;
        }
        if (status.state != UdpVideoState::BindFailed) {
            // 刷新批次之间也可能停止，最后一次统计从接收器直接读取。
            viewModel.setUdpStatus(status);
            log.write(QStringLiteral("info"), QStringLiteral("video.assembly_summary"), viewModel.udpAssemblyText());
            if (trace != Trace::Off) {
                log.write(QStringLiteral("info"), QStringLiteral("video.assembly_peaks"),
                          assemblyPeaks(status.assembly.peaks));
            }
        }
        log.write(QStringLiteral("info"), QStringLiteral("video.stopped"),
                  QStringLiteral("有效包 %1 · 丢弃 %2").arg(status.validPackets).arg(status.droppedPackets()));
        udp.stop();
    });
}

void bindPersonalConfig(ClientSession &session, ClientViewModel &viewModel, application::IDataSource &source,
                        const config::ConfigResult &result, const QString &configPath, ClientLog &log)
{
    auto *mqtt = qobject_cast<transport::MqttDataSource *>(&source);
    if (!mqtt || !result.config || !config::isEditableConfigPath(configPath)) {
        return;
    }
    const auto seat = result.config->seat;
    if (seat != domain::OperatorSeat::Unspecified && seat != domain::OperatorSeat::Infantry) {
        return;
    }

    viewModel.setPersonalConfigEditor(QFileInfo(configPath).absoluteFilePath(),
        [&session, &log, configPath, mqtt, revision = result.revision](int robotId) mutable -> QString {
            const auto saved = config::saveInfantryConfig(configPath, robotId, revision);
            if (!saved.config) {
                log.write(QStringLiteral("warning"), QStringLiteral("config.save_failed"), saved.error);
                return saved.error;
            }
            // 保存成功后才替换内存身份，下一次保存必须基于这次写入的版本。
            revision = saved.revision;
            mqtt->setIdentityWhileStopped(robotId, saved.config->seat);
            configureIdentity(session, *saved.config);
            log.write(QStringLiteral("info"), QStringLiteral("config.saved"),
                      QStringLiteral("步兵只读 · MQTT clientID %1").arg(robotId));
            return {};
        });
}

bool loadWindow(QQmlApplicationEngine &engine, ClientViewModel &viewModel,
                VideoPlayback *decoder, QObject *controller, const config::WindowConfig &window)
{
    qmlRegisterUncreatableType<ClientViewModel>(
        "RM27.Client", 1, 0, "ClientViewModel", QStringLiteral("由应用组合根创建"));
    QQmlEngine::setObjectOwnership(&viewModel, QQmlEngine::CppOwnership);
    if (decoder) {
        QQmlEngine::setObjectOwnership(decoder, QQmlEngine::CppOwnership);
    }
    if (controller) {
        QQmlEngine::setObjectOwnership(controller, QQmlEngine::CppOwnership);
    }
    auto *displays = new DisplayMetrics(&engine);
    engine.setInitialProperties({
        {QStringLiteral("displayMetrics"), QVariant::fromValue(static_cast<QObject *>(displays))},
        {QStringLiteral("controller"), QVariant::fromValue(controller)},
        {QStringLiteral("viewModel"), QVariant::fromValue(&viewModel)},
        // 沿用既有 QML 属性名，指向当前会话共用的播放对象。
        {QStringLiteral("simulationVideo"), QVariant::fromValue(static_cast<QObject *>(decoder))},
        {QStringLiteral("title"), window.title},
        {QStringLiteral("width"), window.width},
        {QStringLiteral("height"), window.height}
    });
    engine.load(QUrl(QStringLiteral("qrc:/RM27/Client/Main.qml")));
    return !engine.rootObjects().isEmpty();
}

void bindWindowFocus(QGuiApplication &app, QObject *root, ClientSession &session, domain::OperatorSeat seat)
{
    auto *window = qobject_cast<QWindow *>(root);
    if (!window || (seat != domain::OperatorSeat::Heavy && seat != domain::OperatorSeat::Commander)) {
        return;
    }
    if (seat == domain::OperatorSeat::Heavy) {
        bindHeavyControlFocus(app, *window, session);
    }
    // 只跟踪顶层窗口。窗口内切换输入框不作废待确认操作。
    QObject::connect(window, &QWindow::activeChanged, &session, [window, &session] {
        if (!window->isActive()) {
            session.discardOperatorDrafts();
        }
    });
    QObject::connect(window, &QWindow::visibilityChanged, &session, [&session](QWindow::Visibility state) {
        if (state == QWindow::Minimized || state == QWindow::Hidden) {
            session.discardOperatorDrafts();
        }
    });
}

} // namespace

int ClientApplication::run(QGuiApplication &app)
{
    QQuickStyle::setStyle(QStringLiteral("Basic"));
    QCommandLineParser parser;
    parseOptions(parser, app);
    const QString configPath = parser.value(QStringLiteral("config"));
    const auto result = config::loadConfig(configPath);
    // 失败时只借用默认窗口尺寸，不能用默认连接替用户启动。
    const auto settings = result.config.value_or(config::AppConfig{});
    const auto mode = result.config ? std::optional<domain::RunMode>(settings.mode) : std::nullopt;
    const QString logPath = clientLogPath(parser, settings, configPath);
    ClientLog log;
    const QString startupError = log.start(logPath, result);

    // 逆序销毁。日志和数据源比会话活得久，QML 必须先于它引用的对象释放。
    auto source = createSource(result);
    UdpVideoReceiver udp;
    ClientSession session(*source);
    if (result.config) {
        configureIdentity(session, settings);
    }
    bindSessionLog(session, log);
    ClientViewModel viewModel(session, mode, startupError, logPath, nullptr, settings.video.operatorVideoEnabled());
    log.bindErrors(viewModel);
    const auto trace = mode == domain::RunMode::Simulation ? videoTrace(parser) : Trace::Off;
    std::unique_ptr<VideoPlayback> decoder;
    // 允许在停机时保存步兵身份后重新绑定。只有 UDP 绑定成功才启动解码线程。
    if (mode && *mode != domain::RunMode::Preview) {
        decoder = createDecoder(udp, viewModel, log, trace, *mode);
    }
    bindVideoReception(session, udp, viewModel, settings, trace, log);
    bindPersonalConfig(session, viewModel, *source, result, configPath, log);

    QFutureWatcher<SnapshotSaveResult> snapshotWriter;
    QObject::connect(&snapshotWriter, &QFutureWatcher<SnapshotSaveResult>::finished, &viewModel, [&] {
        const auto saved = snapshotWriter.result();
        viewModel.finishDiagnosticSnapshotSave(saved.success, saved.success ? saved.path : saved.error);
    });
    viewModel.setDiagnosticSnapshotSaver([&] {
        // 只在主线程取快照，后台任务仅持有路径和 JSON 副本。
        const auto snapshot = captureLinkDiagnostics(session,
            mode,
            udp.diagnosticStatus(), decoder ? decoder->diagnosticSnapshot() : QJsonObject{},
            settings.video.operatorVideoEnabled());
        const auto path = QFileInfo(logPath).absoluteDir().filePath(QStringLiteral("link-snapshot.json"));
        snapshotWriter.setFuture(QtConcurrent::run([path, snapshot] {
            return saveLinkDiagnostics(path, snapshot);
        }));
    });

    transport::ControllerSerial serial;
    presentation::ControllerMonitor monitor(serial);
    QObject::connect(&session, &ClientSession::stateChanged, &monitor, [&] {
        if (!session.active() || session.connectionState() == domain::ConnectionState::RetryWaiting) {
            monitor.close();
        }
    });

    QQmlApplicationEngine engine;
    auto *controller = viewModel.heavySeat() ? &monitor : nullptr;
    if (!loadWindow(engine, viewModel, decoder.get(), controller, settings.window)) {
        log.write(QStringLiteral("error"), QStringLiteral("client.qml_failed"));
        return 1;
    }
    if (mode && *mode != domain::RunMode::Preview) {
        bindWindowFocus(app, engine.rootObjects().constFirst(), session, settings.seat);
    }
    QObject::connect(&app, &QCoreApplication::aboutToQuit, &session, &ClientSession::stop);
    if (result.config) {
        session.start();
    }
    const int exitCode = app.exec();
    session.stop();
    snapshotWriter.waitForFinished();
    log.write(QStringLiteral("info"), QStringLiteral("client.stop"));
    return exitCode;
}

} // namespace rm27::client
