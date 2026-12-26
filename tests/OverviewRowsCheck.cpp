// Exercise the actual overview delegates with ordinary session notifications.
#include "application/ClientSession.h"
#include "presentation/ClientViewModel.h"

#include <QElapsedTimer>
#include <QGuiApplication>
#include <QPointer>
#include <QQmlApplicationEngine>
#include <QQuickItem>
#include <QQuickStyle>
#include <QQuickWindow>
#include <iostream>
#include <stdexcept>

using namespace rm27;

namespace {
void require(bool ok, const char *what)
{
    if (!ok) throw std::runtime_error(what);
}

class Source final : public application::IDataSource {
public:
    void start() override { emit connectionChanged(domain::ConnectionState::Connected, "ready"); }
    void stop() override {}
    void send(const domain::BasicMessage &value, qint64 age = 0) { emit basicMessageReceived(value, age); }
};

// Repeater delegates can be visual children without QObject ownership.
QQuickItem *find(QQuickItem *root, const QString &name)
{
    if (root->objectName() == name) return root;
    for (auto *item : root->childItems())
        if (auto *found = find(item, name)) return found;
    return nullptr;
}

void checkRows()
{
    Source source;
    application::ClientSession session(source);
    session.configureIdentity(3, "local", domain::OperatorSeat::Infantry);
    presentation::ClientViewModel view(session, domain::RunMode::Simulation, {}, {});
    QQmlApplicationEngine engine;
    QQmlEngine::setObjectOwnership(&view, QQmlEngine::CppOwnership);
    engine.setInitialProperties({{"viewModel", QVariant::fromValue(&view)}, {"visible", false}});
    engine.load(QUrl("qrc:/RM27/Client/Main.qml"));
    require(!engine.rootObjects().isEmpty(), "Client QML did not load");
    auto *window = qobject_cast<QQuickWindow *>(engine.rootObjects().first());
    require(window, "Missing application window");
    auto *overview = find(window->contentItem(), "overviewPage");
    require(overview, "Missing overview");
    const auto row = [overview](const QString &name) {
        auto *item = find(overview, name);
        if (!item) throw std::runtime_error(("Missing label " + name).toStdString());
        return item;
    };
    const auto expect = [&](const QString &name, const QString &value) {
        const auto actual = row(name)->property("text").toString();
        if (!actual.contains(value)) throw std::runtime_error((name + " unexpected text: " + actual).toStdString());
    };

    session.start();
    expect("RobotModuleStatusStatus", "未收到");
    domain::RobotStaticData identity;
    identity.robot_id = 3;
    source.send(identity);
    domain::RobotModuleData modules;
    modules.power_manager = 1;
    source.send(modules);
    domain::RobotDynamicData dynamic;
    dynamic.current_health = 300;
    source.send(dynamic);
    domain::GameData game;
    game.current_round = 1;
    game.current_stage = 1;
    game.stage_countdown_sec = 180;
    source.send(game);
    expect("module_power_manager", "在线（1）");
    expect("RobotModuleStatusStatus", "已收到");

    // Changing a clock, a health value or a receipt timestamp need not replace
    // either set of delegates. Keep weak references to catch deferred deletion.
    QPointer<QQuickItem> topic = row("RobotModuleStatusStatus");
    QPointer<QQuickItem> module = row("module_power_manager");
    int topicRebuilds = 0, moduleRebuilds = 0;
    int topicUpdates = 0, moduleUpdates = 0, diagnosticUpdates = 0;
    QObject watcher;
    using Model = presentation::ClientViewModel;
    QObject::connect(&view, &Model::visibleTopicRowsChanged, &watcher, [&] { ++topicUpdates; });
    QObject::connect(&view, &Model::moduleRowsChanged, &watcher, [&] { ++moduleUpdates; });
    QObject::connect(&view, &Model::topicStatesChanged, &watcher, [&] { ++diagnosticUpdates; });
    const auto checkTopics = [&] {
        const auto details = view.topicStates();
        const auto visible = view.visibleTopicRows();
        require(details.size() == visible.size(), "Topic membership diverged");
        for (qsizetype i = 0; i < details.size(); ++i) {
            auto entry = details[i].toMap();
            const auto time = entry.take("receivedAtMs");
            require(time.isValid() && entry == visible[i].toMap(), "Topic detail or diagnostic time lost");
            if (entry.value("topic") == "RobotModuleStatus")
                require(time.toLongLong() == session.basicState().robotModule.receivedAtMs, "Old receipt time");
        }
    };
    source.send(modules, 700);
    const auto previousTime = session.basicState().robotModule.receivedAtMs;
    checkTopics();
    source.send(modules);
    require(session.basicState().robotModule.receivedAtMs >= previousTime + 700, "Missing second receipt");
    checkTopics();
    qint64 notifyNs = 0;
    const auto update = [&](const domain::BasicMessage &message) {
        QElapsedTimer timer;
        timer.start();
        source.send(message);
        notifyNs += timer.nsecsElapsed();
        if (topic != row("RobotModuleStatusStatus")) {
            ++topicRebuilds;
            topic = row("RobotModuleStatusStatus");
        }
        if (module != row("module_power_manager")) {
            ++moduleRebuilds;
            module = row("module_power_manager");
        }
        QCoreApplication::sendPostedEvents(nullptr, QEvent::DeferredDelete);
    };
    for (int i = 1; i <= 60; ++i) {
        dynamic.current_health = 300 - i;
        update(dynamic);
        game.stage_countdown_sec = 180 - i;
        update(game);
    }
    std::cout << "120 notifications, topic replacements " << topicRebuilds
              << ", module replacements " << moduleRebuilds
              << ", synchronous dispatch " << notifyNs / 1000000. << " ms\n";
    require(diagnosticUpdates == 122, "Lost per-packet diagnostic notification");
    require(!topicUpdates && !moduleUpdates, "Unchanged overview rows notified QML");
    checkTopics();
    expect("healthValue", "240");
    expect("gameSummary", "剩余 120 秒");
    modules.power_manager = 0;
    source.send(modules);
    expect("module_power_manager", "离线（0）");
    require(moduleUpdates == 1 && !topicUpdates, "Module change invalidated receipt state");
    source.send(modules, 3000);
    expect("module_power_manager", "已过期");
    expect("RobotModuleStatusStatus", "已过期");
    source.send(modules);
    expect("RobotModuleStatusStatus", "已收到");
    require(moduleUpdates == 3 && topicUpdates == 2, "Stale or recovery notification missed");
    checkTopics();
    source.connectionChanged(domain::ConnectionState::RetryWaiting, "lost");
    checkTopics();
    expect("module_power_manager", "等待本机器人身份");
    expect("RobotModuleStatusStatus", "未收到");
    source.connectionChanged(domain::ConnectionState::Connected, "reconnected");
    source.send(identity);
    source.send(modules);
    expect("module_power_manager", "离线（0）");
    checkTopics();
    session.stop();
    expect("GameStatusStatus", "未收到");
    checkTopics();

    // A new seat can change both the length and membership of the topic list.
    require(find(overview, "RuneStatusSyncStatus"), "Missing infantry topic");
    session.configureIdentity(1, "local", domain::OperatorSeat::Heavy);
    checkTopics();
    require(!find(overview, "RuneStatusSyncStatus"), "Infantry topic survived seat change");
    expect("TechCoreMotionStateSyncStatus", "未收到");
    session.configureIdentity(6, "local", domain::OperatorSeat::Commander);
    checkTopics();
    require(!find(overview, "TechCoreMotionStateSyncStatus"), "Heavy topic survived seat change");
    expect("SentryStatusSyncStatus", "未收到");
    session.configureIdentity(103, "local", domain::OperatorSeat::Infantry);
    checkTopics();
    require(!find(overview, "SentryStatusSyncStatus"), "Commander topic survived seat change");
    expect("RuneStatusSyncStatus", "未收到");
    require(!topicRebuilds && !moduleRebuilds, "Unrelated messages recreated the overview rows");
}
} // namespace

int main(int argc, char **argv)
{
    // Parallel checkouts can embed different pages at the same qrc URL
    // and timestamp. Always exercise the QML bundled in this test binary.
    qputenv("QML_DISABLE_DISK_CACHE", "1");
    QGuiApplication app(argc, argv);
    QQuickStyle::setStyle("Basic");
    qmlRegisterUncreatableType<presentation::ClientViewModel>("RM27.Client", 1, 0, "ClientViewModel", "test");
    try {
        checkRows();
        return 0;
    } catch (const std::exception &failure) {
        std::cerr << failure.what() << '\n';
        return 1;
    }
}
