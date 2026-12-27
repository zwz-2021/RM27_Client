// 使用正式传输层、会话和 QML。文件命令只由此检查工具接收，不进入客户端。
#include "application/ClientSession.h"
#include "config/AppConfig.h"
#include "presentation/ClientViewModel.h"
#include "transport/MqttDataSource.h"
#include <QCommandLineParser>
#include <QElapsedTimer>
#include <QFile>
#include <QGuiApplication>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QKeyEvent>
#include <QQmlApplicationEngine>
#include <QQuickStyle>
#include <QQuickItem>
#include <QQuickWindow>
#include <QTest>
#include <QTimer>

using namespace rm27;
template <typename T> QJsonValue number(const std::optional<T> &v)
{
    return v ? QJsonValue(QString::number(*v)) : QJsonValue(QJsonValue::Null);
}
template <typename T> QJsonArray array(const std::vector<T> &values)
{
    QJsonArray result;
    for (const auto value : values) {
        result.append(qint64(value));
    }
    return result;
}

// 这里采集业务字段。正式诊断仅保留接收和时效标记。
void observeSelection(QJsonObject &row, const domain::BasicSample<domain::RobotPerformanceSelectionSync> &sample)
{
    const QJsonValue absent(QJsonValue::Null);
    QJsonObject fields;
    if (sample.value) {
        const auto &raw = *sample.value;
        if (raw.shooter) {
            fields.insert("shooter", qint64(*raw.shooter));
        }
        if (raw.chassis) {
            fields.insert("chassis", qint64(*raw.chassis));
        }
        if (raw.sentry_control) {
            fields.insert("sentry_control", qint64(*raw.sentry_control));
        }
    }
    row.insert("performanceSelection", sample.value ? QJsonValue(fields) : absent);
    row.insert("performanceAt", sample.value ? QJsonValue(qint64(sample.receivedAtMs)) : absent);
}

void observeResults(QJsonObject &row, const domain::SentryResultReadings &results)
{
    const auto fields = [](const domain::SentryCtrlResult &raw) {
        QJsonObject entry;
        if (raw.command_id) {
            entry.insert("command_id", qint64(*raw.command_id));
        }
        if (raw.result_code) {
            entry.insert("result_code", qint64(*raw.result_code));
        }
        return entry;
    };
    const QJsonValue absent(QJsonValue::Null);
    const auto &latest = results.latest;
    QJsonArray history;
    for (const auto &entry : results.history) {
        history.append(fields(entry));
    }
    row.insert("sentryResult", latest.value ? QJsonValue(fields(*latest.value)) : absent);
    row.insert("sentryResultAt", latest.value ? QJsonValue(qint64(latest.receivedAtMs)) : absent);
    row.insert("sentryResultCount", qint64(results.count));
    row.insert("sentryResultHistory", history);
}

void observeTechCore(QJsonObject &row, const domain::BasicSample<domain::TechCoreMotionStateSync> &sample)
{
    const QJsonValue absent(QJsonValue::Null);
    QJsonObject fields;
    if (sample.value) {
        const auto &raw = *sample.value;
        if (raw.maximum_difficulty_level) {
            fields.insert("maximum_difficulty_level", qint64(*raw.maximum_difficulty_level));
        }
        if (raw.basic_state) {
            fields.insert("basic_state", qint64(*raw.basic_state));
        }
        if (raw.putin_state) {
            fields.insert("putin_state", qint64(*raw.putin_state));
        }
        if (raw.move_state) {
            fields.insert("move_state", qint64(*raw.move_state));
        }
        if (raw.rotate_state) {
            fields.insert("rotate_state", qint64(*raw.rotate_state));
        }
        if (raw.enemy_core_status) {
            fields.insert("enemy_core_status", qint64(*raw.enemy_core_status));
        }
        if (raw.remain_time_all) {
            fields.insert("remain_time_all", qint64(*raw.remain_time_all));
        }
        if (raw.remain_time_step) {
            fields.insert("remain_time_step", qint64(*raw.remain_time_step));
        }
    }
    row.insert("techCoreMotionState", sample.value ? QJsonValue(fields) : absent);
    row.insert("techCoreMotionStateAt", sample.value ? QJsonValue(qint64(sample.receivedAtMs)) : absent);
}

void observeDart(QJsonObject &row, const domain::BasicSample<domain::DartSelectTargetStatusSync> &sample)
{
    const QJsonValue absent(QJsonValue::Null);
    QJsonObject fields;
    if (sample.value) {
        const auto &raw = *sample.value;
        if (raw.target_id) {
            fields.insert("target_id", qint64(*raw.target_id));
        }
        if (raw.open) {
            fields.insert("open", qint64(*raw.open));
        }
    }
    row.insert("dartStatus", sample.value ? QJsonValue(fields) : absent);
    row.insert("dartAt", sample.value ? QJsonValue(qint64(sample.receivedAtMs)) : absent);
}

void observeSentry(QJsonObject &row, const domain::BasicSample<domain::SentryStatusSync> &sample)
{
    const QJsonValue absent(QJsonValue::Null);
    QJsonObject fields;
    if (sample.value) {
        const auto &raw = *sample.value;
        if (raw.posture_id) {
            fields.insert("posture_id", qint64(*raw.posture_id));
        }
        if (raw.is_weakened) {
            fields.insert("is_weakened", *raw.is_weakened);
        }
        if (raw.is_powered) {
            fields.insert("is_powered", *raw.is_powered);
        }
    }
    row.insert("sentryStatus", sample.value ? QJsonValue(fields) : absent);
    row.insert("sentryAt", sample.value ? QJsonValue(qint64(sample.receivedAtMs)) : absent);
}

void observeRune(QJsonObject &row, const domain::BasicSample<domain::RuneReading> &sample)
{
    const QJsonValue absent(QJsonValue::Null);
    QJsonObject fields;
    if (sample.value) {
        const auto &raw = sample.value->raw();
        if (raw.rune_status) {
            fields.insert("rune_status", qint64(*raw.rune_status));
        }
        if (raw.activated_arms) {
            fields.insert("activated_arms", qint64(*raw.activated_arms));
        }
        if (raw.average_rings) {
            fields.insert("average_rings", *raw.average_rings);
        }
    }
    row.insert("rune", sample.value ? QJsonValue(fields) : absent);
    row.insert("runeAt", sample.value ? QJsonValue(qint64(sample.receivedAtMs)) : absent);
    const auto average = sample.value ? sample.value->validAverage() : std::nullopt;
    row.insert("runeValidAverage", average ? QJsonValue(*average) : absent);
}

class WindowInputs : public QObject {
public:
    int presses = 0;
    int releases = 0;
    int focusedReleases = 0;
    int moves = 0;

protected:
    bool eventFilter(QObject *recipient, QEvent *event) override
    {
        if (event->type() == QEvent::MouseMove) {
            ++moves;
        }
        if (event->type() == QEvent::KeyPress || event->type() == QEvent::KeyRelease) {
            if (static_cast<QKeyEvent *>(event)->key() == Qt::Key_W) {
                if (event->type() == QEvent::KeyPress) {
                    ++presses;
                } else {
                    ++releases;
                    if (recipient == QGuiApplication::focusWindow()) {
                        ++focusedReleases;
                    }
                }
            }
        }
        return false;
    }
};

static QJsonArray sceneBounds(QQuickItem *item)
{
    const auto rect = item->mapRectToScene(item->boundingRect());
    return {rect.left(), rect.top(), rect.right(), rect.bottom()};
}

static void collectPanelLabels(QQuickItem *parent, QJsonArray &labels)
{
    for (auto *item : parent->childItems()) {
        if (!item->isVisible()) {
            continue;
        }
        if (item->property("text").isValid()) {
            labels.append(QJsonObject{{"id", item->objectName()}, {"text", item->property("text").toString()},
                {"lines", item->property("lineCount").toInt()}, {"bounds", sceneBounds(item)},
                {"truncated", item->property("truncated").toBool()},
                {"width", item->property("contentWidth").toDouble()},
                {"height", item->property("contentHeight").toDouble()}});
        }
        collectPanelLabels(item, labels);
    }
}

// 检查脚本按既有顺序读取已收和过期列表，独立于工作台的展示顺序。
static QJsonObject sessionReadings(const domain::BasicState &s)
{
    QJsonArray topics, stale;
    const auto topic = [&](const char *name, const auto &sample) {
        if (sample.value) {
            topics.append(name);
        }
        if (sample.stale) {
            stale.append(name);
        }
    };
    topic("GameStatus", s.game);
    topic("GlobalUnitStatus", s.units);
    topic("GlobalLogisticsStatus", s.logistics);
    topic("RobotStaticStatus", s.robotStatic);
    topic("RobotDynamicStatus", s.robotDynamic);
    topic("RobotModuleStatus", s.robotModule);
    topic("RobotInjuryStat", s.robotInjury);
    topic("RobotRespawnStatus", s.robotRespawn);
    topic("GlobalSpecialMechanism", s.globalSpecialMechanism);
    topic("Event", s.event);
    topic("RuneStatusSync", s.rune);
    topic("RobotPerformanceSelectionSync", s.performanceSelection);
    topic("TechCoreMotionStateSync", s.techCoreMotionState);
    topic("SentryStatusSync", s.sentryStatus);
    topic("SentryCtrlResult", s.sentryResults.latest);
    topic("DartSelectTargetStatusSync", s.dartStatus);
    QJsonObject row{
        {"receivedRobotId",
            s.robotStatic.value && s.robotStatic.value->robot_id ? QJsonValue(int(*s.robotStatic.value->robot_id))
                                                                 : QJsonValue(QJsonValue::Null)},
        {"health",
            s.robotDynamic.value ? number(s.robotDynamic.value->current_health) : QJsonValue(QJsonValue::Null)},
        {"heat", s.robotDynamic.value ? number(s.robotDynamic.value->current_heat) : QJsonValue(QJsonValue::Null)},
        {"fireRate",
            s.robotDynamic.value && s.robotDynamic.value->last_projectile_fire_rate
                ? QJsonValue(double(*s.robotDynamic.value->last_projectile_fire_rate))
                : QJsonValue(QJsonValue::Null)},
        {"dynamicAt",
            s.robotDynamic.value ? QJsonValue(qint64(s.robotDynamic.receivedAtMs)) : QJsonValue(QJsonValue::Null)},
        {"totalEconomy",
            s.logistics.value ? number(s.logistics.value->total_economy_obtained) : QJsonValue(QJsonValue::Null)},
        {"gameCountdown", s.game.value ? number(s.game.value->stage_countdown_sec) : QJsonValue(QJsonValue::Null)},
        {"paused",
            s.game.value && s.game.value->is_paused ? QJsonValue(*s.game.value->is_paused)
                                                    : QJsonValue(QJsonValue::Null)},
        {"unitHealth", s.units.value ? array(s.units.value->robot_health) : QJsonArray()},
        {"unitBullets", s.units.value ? array(s.units.value->robot_bullets) : QJsonArray()}, {"topics", topics},
        {"staleTopics", stale}};
    observeRune(row, s.rune);
    observeSelection(row, s.performanceSelection);
    observeTechCore(row, s.techCoreMotionState);
    observeSentry(row, s.sentryStatus);
    observeDart(row, s.dartStatus);
    observeResults(row, s.sentryResults);
    return row;
}

static void observePanels(QJsonObject &row, QQuickWindow *window)
{
    for (const auto *key : {"performance", "sentry", "techCore", "dart", "sentryResult"}) {
        const auto section = QString::fromLatin1(key);
        auto *panel = window->findChild<QQuickItem *>(section + QStringLiteral("Panel"));
        row.insert(section + QStringLiteral("Visible"), panel && panel->isVisible());
    }
}

static QStringList nextCommand(const QString &path, int lastSequence)
{
    QFile control(path);
    if (!control.open(QIODevice::ReadOnly)) {
        return {};
    }
    // 返回前关闭文件，允许 Windows 驱动原子替换下一条命令。
    const auto parts = QString::fromUtf8(control.readAll()).trimmed().split(' ', Qt::SkipEmptyParts);
    if (parts.size() < 2 || parts[0].toInt() <= lastSequence) {
        return {};
    }
    return parts;
}

static bool isPanelCommand(const QString &name)
{
    static const QStringList sections{
        "rune", "performance", "sentry", "techCore", "dart", "sentryResult", "dynamic"};
    return (name.startsWith("show-") || name.startsWith("grab-")) && sections.contains(name.section('-', 1));
}

static QJsonObject inspectPanel(QQuickWindow *window, const QString &command, const QString &output, int sequence)
{
    const auto section = command.section('-', 1);
    auto *page = window->findChild<QQuickItem *>("overviewPage");
    auto *flick = page ? page->property("contentItem").value<QQuickItem *>() : nullptr;
    const auto name = section == "dynamic" ? QStringLiteral("dynamicSummary") : section + QStringLiteral("Panel");
    auto *panel = window->findChild<QQuickItem *>(name);
    // 动态摘要的标识位于卡片内的文本上，布局核对要取其父项。
    if (section == "dynamic" && panel) {
        panel = panel->parentItem();
    }
    if (!flick || !panel || !panel->isVisible()) {
        return {};
    }
    if (command.startsWith("show-")) {
        const auto delta = panel->mapToItem(flick, panel->boundingRect().center()).y() - flick->height() / 2;
        flick->setProperty("contentY", qMax(0., flick->property("contentY").toDouble() + delta));
        return {};
    }

    const auto image = window->grabWindow();
    QJsonArray labels;
    collectPanelLabels(panel, labels);
    const auto path = output + QStringLiteral(".%1.png").arg(sequence);
    return {{"labels", labels}, {"panel", sceneBounds(panel)}, {"viewport", sceneBounds(flick)},
        {"size", QJsonArray{image.width(), image.height()}}, {"scale", window->devicePixelRatio()},
        {"saved", image.save(path)}};
}

int main(int argc, char **argv)
{
    QGuiApplication app(argc, argv);
    QQuickStyle::setStyle("Basic");
    QCommandLineParser parser;
    parser.addHelpOption();
    for (const auto *name : {"config", "output", "control", "screenshot"}) {
        parser.addOption({QString::fromLatin1(name), QString::fromLatin1(name), "value"});
    }
    parser.process(app);
    QFile output(parser.value("output"));
    if (!output.open(QIODevice::WriteOnly | QIODevice::Truncate)) {
        return 2;
    }
    const auto result = config::loadConfig(parser.value("config"));
    if (!result.config) {
        qCritical().noquote() << result.error;
        return 5;
    }
    const auto &settings = *result.config;
    const auto &mqtt = settings.mqtt;
    const int robotId = mqtt.robotId;
    transport::MqttDataSource source(mqtt.host, mqtt.port, robotId, mqtt.connectTimeoutMs, settings.seat);
    application::ClientSession session(source);
    session.configureIdentity(robotId,
        QStringLiteral("MQTT %1:%2 · clientID %3").arg(mqtt.host).arg(mqtt.port).arg(robotId), settings.seat);
    presentation::ClientViewModel model(session, settings.mode, {}, {});
    qmlRegisterUncreatableType<presentation::ClientViewModel>(
        "RM27.Client", 1, 0, "ClientViewModel", "test composition");
    QQmlApplicationEngine engine;
    QQmlEngine::setObjectOwnership(&model, QQmlEngine::CppOwnership);
    engine.setInitialProperties(
        {{"viewModel", QVariant::fromValue(&model)}, {"title", "RM27 MQTT receive check"}});
    engine.load(QUrl("qrc:/RM27/Client/Main.qml"));
    if (engine.rootObjects().isEmpty()) {
        return 3;
    }
    auto *window = qobject_cast<QQuickWindow *>(engine.rootObjects().first());
    if (!window) {
        return 4;
    }
    QWindow focusPeer;
    focusPeer.setTitle(QStringLiteral("RM27 focus check"));
    focusPeer.setTransientParent(window);
    focusPeer.resize(160, 80);
    WindowInputs inputs;
    WindowInputs peerInputs;
    bool releaseInPeerPending = false;
    window->installEventFilter(&inputs);
    focusPeer.installEventFilter(&peerInputs);
    const auto click = [&](const char *name) {
        auto *item = window->findChild<QQuickItem *>(name);
        if (item && item->isEnabled() && item->isVisible()) {
            // 面板截图可能让工具栏滚出当前视口。
            if (auto *page = window->findChild<QQuickItem *>("overviewPage"); page && page->isVisible()) {
                auto *flick = page->property("contentItem").value<QQuickItem *>();
                if (flick && !flick->contains(item->mapToItem(flick, item->boundingRect().center()))) {
                    flick->setProperty("contentY", 0.);
                }
            }
            const auto center = item->mapToScene(item->boundingRect().center()).toPoint();
            QTest::mouseClick(window, Qt::LeftButton, Qt::NoModifier, center);
        }
    };
    QJsonObject panelLayout;
    QString layoutKey;
    int commandSeq = 0;
    bool captured = false;
    QByteArray previous;
    QElapsedTimer clock;
    clock.start();
    QTimer tick;
    constexpr int pollIntervalMs = 50;
    tick.setInterval(pollIntervalMs);
    const auto observe = [&] {
        const auto &s = session.basicState();
        QJsonObject row{{"commandSeq", commandSeq}, {"running", session.active()},
            {"connected",
                session.connectionState() == domain::ConnectionState::Connected
                    || session.connectionState() == domain::ConnectionState::Subscribing},
            {"subscriptionsReady", session.connectionState() == domain::ConnectionState::Connected},
            {"retryWaiting", session.connectionState() == domain::ConnectionState::RetryWaiting},
            {"connectionDetail", session.connectionDetail()},
            {"error",
                (session.connectionState() == domain::ConnectionState::RetryWaiting
                    || session.connectionState() == domain::ConnectionState::Unavailable)
                    ? session.connectionDetail()
                    : session.diagnostic()},
            {"robotId", robotId}, {"qmlLoaded", true}, {"windowFocused", QGuiApplication::focusWindow() == window},
            {"peerFocused", QGuiApplication::focusWindow() == &focusPeer}, {"wPresses", inputs.presses},
            {"wReleases", inputs.releases}, {"peerFocusedWReleases", peerInputs.focusedReleases},
            {"mouseMoves", inputs.moves}, {"source", session.sourceDescription()},
            {"ui", QJsonObject::fromVariantMap(model.basicEvidence())}};
        const auto values = sessionReadings(s);
        for (auto it = values.begin(); it != values.end(); ++it) {
            row.insert(it.key(), it.value());
        }
        observePanels(row, window);
        if (auto *health = window->findChild<QObject *>("healthValue")) {
            row.insert("qmlHealth", health->property("text").toString());
        }
        if (auto *summary = window->findChild<QQuickItem *>("dynamicSummary")) {
            row.insert("qmlDynamic", summary->property("text").toString());
        }
        if (auto *connection = window->findChild<QObject *>("connectionValue")) {
            row.insert("qmlConnection", connection->property("text").toString());
        }
        if (auto *seat = window->findChild<QQuickItem *>("seatLabel")) {
            row.insert("qmlSeat", seat->isVisible() ? seat->property("text").toString() : QString());
        }
        if (auto *action = window->findChild<QQuickItem *>("competitionActionButton")) {
            row.insert("actionAvailable", action->isVisible() && action->isEnabled());
        }
        if (auto *label = window->findChild<QQuickItem *>("actionFeedbackLabel")) {
            row.insert("qmlActionFeedback", label->isVisible() ? label->property("text").toString() : QString());
        }
        if (!captured && parser.isSet("screenshot") && row.value("health").toString() == "321"
            && !s.robotDynamic.stale) {
            const auto grab = window->grabWindow();
            if (!grab.isNull()) {
                captured = grab.save(parser.value("screenshot"));
            }
        }
        row.insert("screenshotSaved", captured);
        if (!panelLayout.isEmpty()) {
            row.insert(layoutKey, panelLayout);
        }
        const auto bytes = QJsonDocument(row).toJson(QJsonDocument::Compact);
        if (bytes != previous) {
            row.insert("elapsedMs", clock.elapsed());
            output.write(QJsonDocument(row).toJson(QJsonDocument::Compact) + '\n');
            output.flush();
            previous = bytes;
        }
    };
    QObject::connect(&tick, &QTimer::timeout, &app, [&] {
        const auto parts = nextCommand(parser.value("control"), commandSeq);
        if (!parts.empty()) {
            commandSeq = parts[0].toInt();
            if (parts[1] == "quit") {
                app.quit();
            } else if (parts[1] == "stop") {
                click("stopButton");
            } else if (parts[1] == "start") {
                click("startButton");
            } else if (parts[1] == "click-action") {
                click("competitionActionButton");
            } else if (parts[1] == "shortcut") {
                QTest::keyClick(window, Qt::Key_F6);
            } else if (parts[1] == "held-input") {
                QTest::keyPress(window, Qt::Key_W);
                QTest::mouseMove(window, QPoint(15, 15));
            } else if (parts[1] == "blur") {
                // 让对端窗口覆盖按住按键时的鼠标位置。
                focusPeer.setPosition(window->mapToGlobal(QPoint(0, 0)));
                focusPeer.show();
                focusPeer.raise();
                focusPeer.requestActivate();
            } else if (parts[1] == "focus") {
                releaseInPeerPending = false;
                focusPeer.hide();
                if (QGuiApplication::focusWindow() != window) {
                    window->requestActivate();
                }
            } else if (parts[1] == "release") {
                releaseInPeerPending = true;
            } else if (isPanelCommand(parts[1])) {
                layoutKey = parts[1].section('-', 1) + QStringLiteral("Layout");
                panelLayout = inspectPanel(window, parts[1], parser.value("output"), commandSeq);
            } else if (parts[1] == "resize" && parts.size() == 4) {
                window->resize(parts[2].toInt(), parts[3].toInt());
            }
        }
        // 焦点可能在命令到达前改变。确认对端获得焦点后只松键一次。
        if (releaseInPeerPending && focusPeer.isVisible()) {
            if (QGuiApplication::focusWindow() == &focusPeer) {
                releaseInPeerPending = false;
                QTest::keyRelease(&focusPeer, Qt::Key_W);
            } else {
                focusPeer.requestActivate();
            }
        }
        observe();
    });
    QObject::connect(&session, &application::ClientSession::basicStateChanged, &app, [&] {
        if (session.active()) {
            observe();
        }
    });
    QObject::connect(&session, &application::ClientSession::stateChanged, &app, observe);
    QObject::connect(&app, &QCoreApplication::aboutToQuit, &session, &application::ClientSession::stop);
    session.start();
    tick.start();
    const int exitCode = app.exec();
    session.stop();
    return exitCode;
}
