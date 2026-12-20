#include "application/ClientSession.h"

#include <QCoreApplication>
#include <QElapsedTimer>
#include <QEventLoop>
#include <QThread>
#include <QTimer>

#include <algorithm>
#include <cstdlib>
#include <iostream>
#include <optional>
#include <vector>

namespace {
using namespace rm27::domain;
using rm27::application::ClientSession;
using rm27::application::HeavyControlInput;

void require(bool ok, const char *reason)
{
    if (ok) return;
    // Failures can occur inside a Qt callback. Do not unwind through the event loop.
    std::cerr << reason << std::endl;
    std::exit(EXIT_FAILURE);
}

class Source final : public rm27::application::IDataSource {
public:
    void link(ConnectionState state) { emit connectionChanged(state, QStringLiteral("local")); }
    void start() override { link(ConnectionState::Connected); }
    void stop() override {}

    void refresh(int id, unsigned round = 1, unsigned stage = 4, qint64 age = 0)
    {
        RobotStaticData identity;
        identity.robot_id = id;
        identity.robot_type = 1;
        emit basicMessageReceived(identity);
        GameData game;
        game.current_round = round;
        game.current_stage = stage;
        game.is_paused = false;
        emit basicMessageReceived(game, age);
    }
};

struct Fixture {
    Source source;
    ClientSession session{source};
    HeavyControlInput &input = session.heavyControlInput();

    explicit Fixture(int id, OperatorSeat seat = OperatorSeat::Heavy)
    {
        session.configureIdentity(id, QStringLiteral("local"), seat);
        session.start();
        source.refresh(id);
        input.setFocused(true);
        input.setEnabled(true);
        input.setSourceAvailable(true);
    }

    void send(const QByteArray &bytes)
    {
        const auto ticket = input.beginSample();
        require(ticket && input.submit(*ticket, bytes), "valid sample rejected");
    }
};

void waitForQuit(QEventLoop &loop, int timeoutMs)
{
    // Retire the watchdog when the receiver ends the wait early.
    QTimer watchdog;
    watchdog.setSingleShot(true);
    watchdog.setTimerType(Qt::PreciseTimer);
    QObject::connect(&watchdog, &QTimer::timeout, &loop, &QEventLoop::quit);
    watchdog.start(timeoutMs);
    loop.exec();
}

void observeSilence()
{
    QEventLoop loop;
    waitForQuit(loop, 50);
}

QByteArray sample(int number)
{
    if (!number) return QByteArray("");
    QByteArray bytes(60, char(0xff));
    bytes[0] = char(number);
    bytes[1] = '\0';
    return bytes;
}

void overload(int id)
{
    Fixture f(id);
    f.send("before binding");
    const auto late = f.input.beginSample();
    QElapsedTimer clock;
    clock.start();
    QEventLoop loop;
    constexpr int target = 84;
    std::vector<qint64> arrivals;
    qint64 previousEnd = 0;
    qint64 minGap = 0;
    bool receiving = false;
    QTimer producer;
    producer.setTimerType(Qt::PreciseTimer);
    int ticks = 0;
    QByteArray latest = sample(0);
    QObject::connect(&producer, &QTimer::timeout, [&] {
        // The event loop may service the producer or the scheduler first.
        // Compare with the last submitted bytes, never a nominal timer count.
        ++ticks;
        latest = sample(int(arrivals.size()));
        latest[2] = char(ticks & 255);
        latest[3] = char((ticks >> 8) & 255);
        f.send(latest);
    });
    f.input.setReceiver([&](QByteArray bytes) {
        const auto now = clock.nsecsElapsed();
        const int n = int(arrivals.size());
        require(!receiving && n < target && bytes == latest, "recursive, repeated or stale delivery");
        receiving = true;
        if (n) {
            const auto gap = now - previousEnd;
            require(gap >= 13333334, "less than 1/75 second after receiver completion");
            minGap = n == 1 ? gap : std::min(minGap, gap);
        }
        if (n >= 75)
            require(now - arrivals[n - 75] >= 1000000000, "over 75 deliveries in one second");
        arrivals.push_back(now);
        if (n + 1 == target) {
            loop.quit();
        } else if (n) {
            // Saturate each waiting interval without relying on the OS timer resolution.
            f.source.refresh(id);
            for (int i = 0; i < 32; ++i) f.send("superseded");
            latest = sample(n + 1);
            f.send(latest);
            if (n == 16) producer.start(1);
            if (n == 70) producer.stop();
            require(!f.input.take(), "manual read bypassed scheduled delivery");
            if (n == 5) QThread::msleep(35); // No credit for time spent in a slow receiver.
        }
        receiving = false;
        previousEnd = clock.nsecsElapsed();
    });
    require(late && !f.input.submit(*late, "late"), "capture survived binding");
    f.send(latest);
    require(arrivals.size() == 1, "explicit empty data missing");
    f.session.stop();
    f.session.start();
    f.source.refresh(id);
    latest = sample(1);
    f.send(latest);
    QThread::msleep(65); // Starve the Qt timer for several periods, then resume.
    waitForQuit(loop, 8000);
    require(arrivals.size() == target && ticks > 0, "timer stalled or lost the latest sample");
    observeSilence();
    f.input.setReceiver({});
    std::cout << "Heavy " << id << " deliveries=" << arrivals.size() << " producerTicks=" << ticks
              << " minGapAfterCallbackNs=" << minGap
              << " spanNs=" << arrivals.back() - arrivals.front() << std::endl;
}

template<class Change>
void cancelPending(int id, const char *reason, Change change)
{
    Fixture f(id);
    std::optional<HeavyControlInput::Ticket> late;
    int received = 0;
    auto sink = [&](QByteArray bytes) {
        if (++received == 1) {
            require(bytes == "first", reason);
            f.send("pending");
            late = f.input.beginSample();
        } else {
            require(received == 2 && bytes == "fresh", reason);
        }
    };
    f.input.setReceiver(sink);
    f.send("first");
    require(received == 1 && late, "could not prepare a waiting sample and a pending capture");
    change(f);
    observeSilence();
    f.source.refresh(id);
    require(!f.input.submit(*late, "late"), reason);
    f.send("fresh");
    observeSilence();
    require(received == 2, reason);
    f.input.setReceiver({});
}

void switchInProbe(int id)
{
    Fixture f(id);
    int checks = 0;
    int deliveries = 0;
    f.input.setReceiver([](QByteArray) { require(false, "cancelled receiver called"); });
    f.input.setFocusProbe([&] {
        if (++checks == 3) { // Begin, submit, then take in the scheduler.
            f.input.setReceiver([&](QByteArray bytes) {
                require(bytes == "new source", "old sample reached new receiver");
                ++deliveries;
            });
            f.send("new source");
        }
        return true;
    });
    f.send("old source");
    observeSilence();
    require(deliveries == 1, "older take consumed the replacement sample");
}

void destroyPending(int id)
{
    int deliveries = 0;
    {
        Fixture f(id);
        f.input.setReceiver([&](QByteArray) {
            if (++deliveries == 1) f.send("pending");
        });
        f.send("one");
    }
    observeSilence();
    require(deliveries == 1, "callback survived its owning session");
}

void cancellation(int id)
{
    Fixture exchange(id);
    QEventLoop replacement;
    bool replaced = false;
    exchange.input.setReceiver([&](QByteArray) {
        exchange.send("pending");
        const auto late = exchange.input.beginSample();
        exchange.input.setReceiver({});
        require(!exchange.input.take(), "unbinding left a sample available for manual use");
        exchange.input.setReceiver([&](QByteArray bytes) {
            require(!replaced && bytes == "new receiver", "delivery crossed receiver boundary");
            replaced = true;
            replacement.quit();
        });
        require(late && !exchange.input.submit(*late, "late"), "ticket survived receiver switch");
        exchange.send("new receiver");
        require(!replaced, "recursive delivery after replacing receiver");
    });
    exchange.send("old receiver");
    waitForQuit(replacement, 2000);
    require(replaced, "replacement receiver stalled");
    exchange.input.setReceiver({});

    for (auto flag : {&HeavyControlInput::setFocused, &HeavyControlInput::setEnabled,
                      &HeavyControlInput::setSourceAvailable}) {
        cancelPending(id, "input flags", [flag](Fixture &f) {
            (f.input.*flag)(false);
            (f.input.*flag)(true);
        });
    }
    cancelPending(id, "expired wake after cancellation", [](Fixture &f) {
        QThread::msleep(40); // The old deadline has passed, without pumping Qt events.
        f.input.setFocused(false);
        f.input.setFocused(true);
    });
    cancelPending(id, "round", [id](Fixture &f) { f.source.refresh(id, 2); });
    cancelPending(id, "countdown", [id](Fixture &f) {
        f.source.refresh(id, 1, 3);
        f.source.refresh(id);
    });
    cancelPending(id, "reconnect", [id](Fixture &f) {
        f.source.link(ConnectionState::RetryWaiting);
        f.source.link(ConnectionState::Connected);
        f.source.refresh(id);
    });
    cancelPending(id, "restart", [id](Fixture &f) {
        f.session.stop();
        f.session.start();
        f.source.refresh(id);
    });
    cancelPending(id, "61-byte delivery", [](Fixture &f) {
        const auto ticket = f.input.beginSample();
        require(ticket && !f.input.submit(*ticket, QByteArray(61, 'x')), "oversize accepted");
    });
    cancelPending(id, "expired while waiting", [id](Fixture &f) {
        f.source.refresh(id, 1, 4, 600);
        QThread::msleep(450); // No event processing before the game sample expires.
    });
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    for (int id : {1, 101}) {
        overload(id);
        cancellation(id);
        switchInProbe(id);
        destroyPending(id);
    }
    for (auto seat : {OperatorSeat::Infantry, OperatorSeat::Unspecified, OperatorSeat::Heavy,
                      OperatorSeat::Commander}) {
        for (int id : {1, 101, 3, 103, 6, 106}) {
            if (seat == OperatorSeat::Heavy && (id == 1 || id == 101)) continue;
            Fixture f(id, seat);
            f.input.setReceiver([](QByteArray) { require(false, "unauthorized delivery"); });
            require(!f.input.beginSample(), "unauthorized capture");
        }
    }
    std::cout << "Heavy input cancellation and seat restrictions passed" << std::endl;
}
