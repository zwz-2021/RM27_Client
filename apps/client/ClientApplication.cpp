#include "ClientApplication.h"
#include "ConnectionPicker.h"
#include "DisplayMetrics.h"
#include "HeavyControlFocus.h"
#include "LinkDiagnostics.h"
#include "LinkRecorder.h"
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

#include <QCommandLineParser>
#include <QDateTime>
#include <QDebug>
#include <QDir>
#include <QFileInfo>
#include <QGuiApplication>
#include <QJsonDocument>
#include <QJsonObject>
#include <QPointer>
#include <QQmlApplicationEngine>
#include <QQuickStyle>
#include <QStandardPaths>
#include <QWindow>

#include <memory>
#include <optional>
#include <utility>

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
                      QStringLiteral("path")});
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
        viewModel.setLogWriteError(writeError_);
    }

    void write(const QString &level, const QString &event, const QString &detail = {})
    {
        if (!open_ || logger_.write(level, event, detail)) {
            return;
        }
        open_ = false;
        writeError_ = logger_.errorString();
        qWarning().noquote() << writeError_;
        if (viewModel_) {
            viewModel_->setLogWriteError(writeError_);
        }
    }

private:
    diagnostics::JsonlLogger logger_;
    // 退出时会话可能晚于展示模型销毁。
    QPointer<ClientViewModel> viewModel_;
    QString writeError_;
    bool open_ = false;
};

std::unique_ptr<application::IDataSource> createSource(const config::AppConfig &settings)
{
    if (settings.mode == domain::RunMode::Preview) {
        return std::make_unique<transport::MockDataSource>(settings.simulation.intervalMs);
    }
    const auto &mqtt = settings.mqtt;
    return std::make_unique<transport::MqttDataSource>(
        mqtt.host, mqtt.port, mqtt.robotId, mqtt.connectTimeoutMs, settings.seat);
}

ClientSession &configureIdentity(ClientSession &session, const config::AppConfig &settings,
                                 const QByteArray &revision)
{
    const auto &mqtt = settings.mqtt;
    const QString source = settings.mode == domain::RunMode::Preview
        ? QStringLiteral("内置演示心跳（不连接 MQTT）")
        : QStringLiteral("MQTT %1:%2 · 连接机器人 clientID %3 · 终端 IP 由系统配置")
              .arg(mqtt.host).arg(mqtt.port).arg(mqtt.robotId);
    if (settings.mode == domain::RunMode::Preview || settings.permissions == domain::OperationGrants{}) {
        session.configureIdentity(mqtt.robotId, source, settings.seat);
    } else {
        session.configureAccess(mqtt.robotId, source, settings.seat, settings.permissions,
                                config::connectionProfileCheck(settings.mode, mqtt.robotId, revision));
    }
    return session;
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

bool loadWindow(QQmlApplicationEngine &engine, ClientViewModel &viewModel,
                VideoPlayback *decoder, QObject *controller, const config::AppConfig &settings)
{
    const auto &window = settings.window;
    QQmlEngine::setObjectOwnership(&viewModel, QQmlEngine::CppOwnership);
    if (decoder) {
        QQmlEngine::setObjectOwnership(decoder, QQmlEngine::CppOwnership);
    }
    if (controller) {
        QQmlEngine::setObjectOwnership(controller, QQmlEngine::CppOwnership);
    }
    auto *displays = new DisplayMetrics(&engine);
    engine.setInitialProperties({
        {QStringLiteral("connectionParameters"), connectionParameters(settings)},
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

// 每次确认创建一组独立对象。各回调只引用本组成员，不读取之后的选机状态。
class Workbench final {
public:
    Workbench(config::AppConfig settings, const QByteArray &revision, ClientLog &log, const QString &logPath,
              const QString &startupError, Trace trace)
        : settings_(std::move(settings)), source_(createSource(settings_)), session_(*source_),
          viewModel_(configureIdentity(session_, settings_, revision), settings_.mode, startupError,
                     logPath, nullptr, settings_.video.operatorVideoEnabled()),
          recorder_(viewModel_, [this] {
              return captureLinkDiagnostics(session_, settings_.mode, udp_.diagnosticStatus(),
                  decoder_ ? decoder_->diagnosticSnapshot() : QJsonObject{},
                  settings_.video.operatorVideoEnabled());
          }), monitor_(serial_, session_)
    {
        bindSessionLog(session_, log);
        log.bindErrors(viewModel_);
        if (settings_.mode != domain::RunMode::Preview) {
            decoder_ = createDecoder(udp_, viewModel_, log, trace, settings_.mode);
        }
        bindVideoReception(session_, udp_, viewModel_, settings_, trace, log);
        QObject::connect(&session_, &ClientSession::stateChanged, &monitor_, [this] {
            if (!session_.active() || session_.connectionState() == domain::ConnectionState::RetryWaiting) {
                monitor_.close();
            }
        });
    }

    bool open(QGuiApplication &app)
    {
        auto *controller = viewModel_.heavySeat() ? &monitor_ : nullptr;
        if (!loadWindow(engine_, viewModel_, decoder_.get(), controller, settings_)) {
            return false;
        }
        if (settings_.mode != domain::RunMode::Preview) {
            bindWindowFocus(app, engine_.rootObjects().constFirst(), session_, settings_.seat);
        }
        QObject::connect(&app, &QCoreApplication::aboutToQuit, &session_, &ClientSession::stop);
        session_.start();
        return true;
    }

    ~Workbench()
    {
        session_.retire();
        monitor_.close();
    }

    ClientViewModel *viewModel() { return &viewModel_; }

private:
    // 逆序销毁。先释放引用播放和状态对象的 QML，数据源须活到会话结束。
    const config::AppConfig settings_;
    std::unique_ptr<application::IDataSource> source_;
    UdpVideoReceiver udp_;
    ClientSession session_;
    ClientViewModel viewModel_;
    std::unique_ptr<VideoPlayback> decoder_;
    LinkRecorder recorder_;
    transport::ControllerSerial serial_;
    presentation::ControllerMonitor monitor_;
    QQmlApplicationEngine engine_;
};

void bindReselection(std::unique_ptr<Workbench> &workbench, QWindow &window,
                     ConnectionPicker &picker, ClientLog &log)
{
    // 点击回调返回后才能销毁发出信号的 QML 树。弱引用同时挡住旧窗口的迟到事件。
    QPointer<ClientViewModel> current(workbench->viewModel());
    QObject::connect(current.data(), &ClientViewModel::reselectionRequested, &window, [&, current] {
        if (!current || !workbench || current.data() != workbench->viewModel()) {
            return;
        }
        const bool quitOnClose = QGuiApplication::quitOnLastWindowClosed();
        QGuiApplication::setQuitOnLastWindowClosed(false);
        workbench.reset();
        picker.clearTarget();
        window.showNormal();
        window.requestActivate();
        QGuiApplication::setQuitOnLastWindowClosed(quitOnClose);
        log.write(QStringLiteral("info"), QStringLiteral("client.reselect"));
    }, Qt::QueuedConnection);
}

} // namespace

int ClientApplication::run(QGuiApplication &app)
{
    QQuickStyle::setStyle(QStringLiteral("Basic"));
    qmlRegisterUncreatableType<ClientViewModel>(
        "RM27.Client", 1, 0, "ClientViewModel", QStringLiteral("由应用组合根创建"));
    QCommandLineParser parser;
    parseOptions(parser, app);
    const auto configPath = parser.value(QStringLiteral("config"));
    const auto sample = parser.isSet(QStringLiteral("config"))
        ? std::optional(config::loadConfig(configPath)) : std::nullopt;
    const auto result = sample.value_or(config::ConfigResult{config::AppConfig{}, {}, {}});
    const auto logPath = clientLogPath(parser, result.config.value_or(config::AppConfig{}), configPath);
    ClientLog log;
    const auto startupError = log.start(logPath, result);

    ConnectionPicker picker(sample);
    QQmlApplicationEngine launcher;
    std::unique_ptr<Workbench> workbench;
    const auto open = [&](const config::ConfigResult &profile) {
        const auto &settings = *profile.config;
        const auto trace = settings.mode == domain::RunMode::Simulation ? videoTrace(parser) : Trace::Off;
        workbench = std::make_unique<Workbench>(settings, profile.revision, log, logPath, startupError, trace);
        if (!workbench->open(app)) {
            log.write(QStringLiteral("error"), QStringLiteral("client.qml_failed"));
            return false;
        }
        return true;
    };

    // 只有显式开发预览可以直接打开工作台，预览没有网络和外设。
    if (sample && sample->config && sample->config->mode == domain::RunMode::Preview) {
        if (!open(*sample)) {
            return 1;
        }
    } else {
        QQmlEngine::setObjectOwnership(&picker, QQmlEngine::CppOwnership);
        launcher.setInitialProperties({{"picker", QVariant::fromValue(static_cast<QObject *>(&picker))}});
        launcher.load(QUrl(QStringLiteral("qrc:/RM27/Client/ConnectionWindow.qml")));
        auto *window = qobject_cast<QWindow *>(launcher.rootObjects().value(0));
        if (!window) {
            log.write(QStringLiteral("error"), QStringLiteral("client.picker_failed"));
            return 1;
        }
        QObject::connect(&picker, &ConnectionPicker::connectionRequested, window, [&, window] {
            const auto profile = picker.profile();
            if (workbench || !profile.config) {
                return;
            }
            if (!open(profile)) {
                app.exit(1);
                return;
            }
            bindReselection(workbench, *window, picker, log);
            window->hide();
        });
    }

    const int exitCode = app.exec();
    workbench.reset();
    log.write(QStringLiteral("info"), QStringLiteral("client.stop"));
    return exitCode;
}

} // namespace rm27::client
