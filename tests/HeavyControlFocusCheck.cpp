#include "HeavyControlFocus.h"
#include "application/ClientSession.h"
#include <QByteArray>
#include <QGuiApplication>
#include <QTest>
#include <QTimer>
#include <QWindow>
#include <iostream>
#include <memory>
#include <stdexcept>

namespace {
using namespace rm27::domain;
using rm27::application::ClientSession;
using rm27::application::HeavyControlState;

void require(bool ok, const char *reason)
{
    if (!ok) throw std::runtime_error(reason);
}

class Source final : public rm27::application::IDataSource {
public:
    void start() override { emit connectionChanged(ConnectionState::Connected, QStringLiteral("test")); }
    void stop() override {}

    void refresh(int id)
    {
        RobotStaticData identity;
        identity.robot_id = id;
        identity.robot_type = id % 100;
        emit basicMessageReceived(identity);
        GameData game;
        game.current_round = 1;
        game.current_stage = 4;
        game.is_paused = false;
        emit basicMessageReceived(game);
    }
};

void activate(QWindow &window)
{
    window.show();
    window.raise();
    window.requestActivate();
    require(QTest::qWaitFor([&] {
        return QGuiApplication::applicationState() == Qt::ApplicationActive
            && QGuiApplication::focusWindow() == &window && window.isExposed();
    }, 5000), "the requested test window did not gain desktop focus");
}

void exercise(QGuiApplication &app, int id, OperatorSeat seat)
{
    Source source;
    ClientSession session(source);
    session.configureIdentity(id, QStringLiteral("focus test"), seat);
    auto &input = session.heavyControlInput();
    auto owner = std::make_unique<QWindow>();
    owner->setTitle(QStringLiteral("RM27 input window %1").arg(id));
    owner->resize(360, 160);
    QWindow peer;
    peer.setTitle(QStringLiteral("RM27 focus peer"));
    peer.resize(320, 140);
    // A direct observer can run before our window binding has processed a
    // focus change. The old input and even a new capture must be denied there.
    bool probe = false;
    bool observed = false;
    bool leaked = false;
    QObject early;
    QObject::connect(&app, &QGuiApplication::focusWindowChanged, &early, [&](QWindow *now) {
        if (!probe || now == owner.get()) return;
        observed = true;
        leaked |= input.take().has_value();
        leaked |= input.beginSample().has_value();
    });
    // The normal composition root may bind a window that is already visible.
    if (id == 1) activate(*owner);
    rm27::client::bindHeavyControlFocus(app, *owner, session);
    session.start();
    input.setEnabled(true);
    input.setSourceAvailable(true);
    if (id != 1) activate(*owner);
    source.refresh(id);
    require(QGuiApplication::focusWindow() == owner.get(), "owner is not focused");
    if (seat != OperatorSeat::Heavy) {
        require(session.heavyControlState() == HeavyControlState::SeatDenied
                && !input.beginSample() && !input.take(), "focus authorized a read-only seat");
        return;
    }

    // Keep match prerequisites valid even during a slow desktop focus change.
    // Expiry at any transition would make an empty sample inconclusive.
    bool expired = false;
    QTimer heartbeat;
    QObject::connect(&heartbeat, &QTimer::timeout, &session, [&] {
        if (session.heavyControlState() != HeavyControlState::MatchInProgress) expired = true;
        source.refresh(id);
    });
    heartbeat.start(150);
    const auto checkMatch = [&] {
        require(!expired && session.heavyControlState() == HeavyControlState::MatchInProgress,
                "match or identity expired during the focus test");
    };
    const auto queue = [&](const QByteArray &data) {
        checkMatch();
        const auto ticket = input.beginSample();
        require(ticket && input.submit(*ticket, data), "focused input was rejected");
    };
    const QByteArray oldData = QByteArray::fromHex("00ff80");
    const QByteArray newData(60, 'N');

    // Do not poll the input while blurred. The actual focus event must clear it.
    queue(oldData);
    activate(peer);
    activate(*owner);
    checkMatch();
    require(!input.take(), "pending input survived a complete focus round trip");

    const auto late = input.beginSample();
    require(late.has_value(), "could not start a sample before losing focus");
    activate(peer);
    activate(*owner);
    checkMatch();
    require(!input.submit(*late, oldData) && !input.take(), "late input survived refocus");

    activate(peer);
    checkMatch();
    require(!input.beginSample(), "peer focus accepted new input");
    activate(*owner);
    queue(newData);
    require(input.take() == newData && !input.take(), "new input was lost or replayed");

    queue(oldData);
    probe = true;
    activate(peer);
    probe = false;
    checkMatch();
    require(observed && !leaked, "input accessible from the first focus-loss callback");
    activate(*owner);
    checkMatch();

    queue(oldData);
    const auto beforeMinimize = input.beginSample();
    require(beforeMinimize.has_value(), "could not capture before minimizing");
    owner->showMinimized();
    require(QTest::qWaitFor([&] { return owner->visibility() == QWindow::Minimized; }, 5000),
            "minimize did not reach Qt");
    checkMatch();
    owner->showNormal();
    activate(*owner);
    checkMatch();
    require(!input.take() && !input.submit(*beforeMinimize, oldData),
            "minimized window restored an old sample or ticket");

    queue(oldData);
    owner->hide();
    require(!owner->isVisible() && !input.beginSample(), "hidden owner accepted input");
    activate(*owner);
    checkMatch();
    require(!input.take(), "old data returned after showing the owner");
    queue(QByteArray{});
    const auto empty = input.take();
    require(empty && empty->isEmpty() && !input.take(), "explicit empty input was lost or repeated");

    queue(oldData);
    owner.reset();
    activate(peer);
    checkMatch();
    require(!input.take() && !input.beginSample(), "destroyed window left an active input");
    std::cout << "Heavy " << id << " passed focus loss, late delivery, minimize, hide, restore and destruction\n";
}

void sessionDestroyedFirst(QGuiApplication &app)
{
    Source source;
    QWindow owner;
    QWindow peer;
    owner.setTitle(QStringLiteral("RM27 focus lifetime"));
    peer.setTitle(QStringLiteral("RM27 lifetime peer"));
    owner.resize(320, 140);
    peer.resize(300, 160);
    activate(owner);
    {
        ClientSession session(source);
        session.configureIdentity(101, QStringLiteral("lifetime"), OperatorSeat::Heavy);
        rm27::client::bindHeavyControlFocus(app, owner, session);
        session.start();
        source.refresh(101);
        auto &input = session.heavyControlInput();
        input.setSourceAvailable(true);
        input.setEnabled(true);
        const auto ticket = input.beginSample();
        require(ticket && input.submit(*ticket, "old"), "lifetime setup failed");
    }
    // Both the event filter and signal connections must end with the session.
    activate(peer);
    owner.hide();
    activate(owner);
    std::cout << "Window remained usable after session destruction\n";
}
} // namespace

int main(int argc, char **argv)
{
    QGuiApplication app(argc, argv);
    app.setQuitOnLastWindowClosed(false);
    try {
        require(app.platformName() != QStringLiteral("offscreen")
                && app.platformName() != QStringLiteral("minimal"), "a real desktop is required");
        sessionDestroyedFirst(app);
        exercise(app, 1, OperatorSeat::Heavy);
        exercise(app, 101, OperatorSeat::Heavy);
        exercise(app, 1, OperatorSeat::Infantry);
        exercise(app, 103, OperatorSeat::Infantry);
        exercise(app, 101, OperatorSeat::Unspecified);
        std::cout << "Focused infantry and unspecified seats rejected input\n";
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
    return 0;
}
