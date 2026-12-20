#include "transport/LocalHeavyControlSession.h"

#include <QCommandLineParser>
#include <QCoreApplication>
#include <QJsonArray>
#include <QJsonDocument>
#include <QJsonObject>
#include <QThread>
#include <QTimer>
#include <QtEndian>

#include <array>
#include <chrono>
#include <iostream>
#include <optional>

namespace {
using Clock = std::chrono::steady_clock;
using namespace std::chrono_literals;
using rm27::application::ClientSession;
using rm27::application::HeavyControlState;

struct Phase {
    const char *name;
    std::chrono::milliseconds duration;
    int hz; // Zero selects a burst on every producer tick.
};
constexpr std::array phases{Phase{"normal", 2400ms, 25}, Phase{"limit", 3200ms, 75},
                            Phase{"overload", 4000ms, 0}};
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    QCommandLineParser parser;
    for (const auto &name : {"port", "robot-id"})
        parser.addOption({QString::fromLatin1(name), QString::fromLatin1(name), "value"});
    if (!parser.parse(app.arguments()) || !parser.positionalArguments().isEmpty()
        || parser.optionNames().size() != 2) return 2;
    const int port = parser.value("port").toInt();
    const int robot = parser.value("robot-id").toInt();
    if (port < 1 || port > 65535 || (robot != 1 && robot != 101)) return 2;

    const auto origin = Clock::now();
    const auto ns = [origin](Clock::time_point time) -> qint64 {
        return std::chrono::duration_cast<std::chrono::nanoseconds>(time - origin).count();
    };
    QJsonArray periods, attempts, writes, stall;
    int latest = 0, accepted = 0;
    rm27::transport::LocalHeavyControlSession link(port, robot, rm27::domain::OperatorSeat::Heavy,
        [&](const QString &error, const QByteArray &data) {
            if (data.size() != 60) { app.exit(3); return; }
            const auto seq = qFromBigEndian<quint32>(data.constData());
            attempts.append(QJsonObject{{"seq", int(seq)}, {"latest", latest},
                                        {"atNs", ns(Clock::now())}, {"error", error}});
            if (error.isEmpty()) ++accepted;
        });
    auto &session = link.session();
    auto &input = session.heavyControlInput();
    input.setEnabled(true);
    input.setSourceAvailable(true);
    input.setFocused(true);

    // Record the Paho callback's timestamp, never the time of this poll.
    std::optional<Clock::time_point> previous;
    const auto observeWrite = [&] {
        if (const auto time = link.lastWrite(); time && time != previous) {
            writes.append(ns(*time));
            previous = time;
        }
    };
    // A scheduled pull can run before the next producer tick after a stall.
    input.setFocusProbe([&] { observeWrite(); return true; });
    // The prefix identifies a test sample only. It has no robot-side meaning.
    QByteArray data = QByteArray(4, '\0') + QByteArray::fromHex("00ff807f").repeated(14);
    std::size_t phase = 0;
    int first = 1;
    qint64 lastSlot = -1;
    Clock::time_point start;
    bool started = false;
    QTimer producer;
    producer.setTimerType(Qt::PreciseTimer);
    QObject::connect(&session, &ClientSession::basicStateChanged, &producer, [&] {
        if (started || session.heavyControlState() != HeavyControlState::MatchInProgress) return;
        started = true;
        // Leave the synchronous MQTT drain before the first sample.
        QTimer::singleShot(25, &producer, [&] {
            start = Clock::now();
            producer.start(1);
        });
    });
    QObject::connect(&producer, &QTimer::timeout, &app, [&] {
        observeWrite();
        if (phase == phases.size()) return;
        const auto now = Clock::now();
        if (now - start >= phases[phase].duration) {
            periods.append(QJsonObject{{"name", QString::fromLatin1(phases[phase].name)},
                                       {"startNs", ns(start)}, {"endNs", ns(now)},
                                       {"first", first}, {"last", latest}});
            if (++phase == phases.size()) {
                // Keep observing completions while the last sample drains.
                QTimer::singleShot(200, &app, &QCoreApplication::quit);
                return;
            }
            start = now;
            first = latest + 1;
            lastSlot = -1;
        }
        const int hz = phases[phase].hz;
        if (hz) {
            // Sample each due slot at most once. Never replay missed slots.
            const auto slot = (ns(now) - ns(start)) * hz / 1'000'000'000;
            if (slot == lastSlot) return;
            lastSlot = slot;
        } else if (stall.isEmpty() && now - start >= 2s) {
            stall.append(ns(Clock::now()));
            QThread::msleep(130);
            stall.append(ns(Clock::now()));
        }
        for (int i = 0; i < (hz ? 1 : 8); ++i) {
            const auto ticket = input.beginSample();
            qToBigEndian<quint32>(++latest, data.data());
            if (!ticket || !input.submit(*ticket, data)) { app.exit(4); return; }
        }
    });
    QTimer::singleShot(18000, &app, [&] { app.exit(5); });
    session.start();
    const int result = app.exec();
    observeWrite();
    session.stop();
    input.setFocusProbe({});
    const QJsonObject trace{{"robot", robot}, {"phases", periods}, {"attempts", attempts},
                            {"writesNs", writes}, {"stall", stall}};
    std::cout << QJsonDocument(trace).toJson(QJsonDocument::Compact).constData() << std::endl;
    if (result) return result;
    if (writes.size() != accepted) {
        std::cerr << "Observed " << writes.size() << " writes for " << accepted << " submissions\n";
        return 6;
    }
    return 0;
}
