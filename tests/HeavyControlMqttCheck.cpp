#include "application/ClientSession.h"
#include "transport/LocalHeavyControlSession.h"

#include <QCommandLineParser>
#include <QCoreApplication>
#include <QElapsedTimer>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QThread>
#include <QTimer>
#include <iostream>
#include <optional>
#include <utility>

namespace {
using State = rm27::application::HeavyControlState;
using rm27::domain::OperatorSeat;

const char *stateName(State state)
{
    switch (state) {
    case State::SeatDenied: return "SeatDenied";
    case State::Stopped: return "Stopped";
    case State::WaitingForConnection: return "WaitingForConnection";
    case State::MissingIdentity: return "MissingIdentity";
    case State::ExpiredIdentity: return "ExpiredIdentity";
    case State::MissingGame: return "MissingGame";
    case State::ExpiredGame: return "ExpiredGame";
    case State::MissingStage: return "MissingStage";
    case State::UnknownStage: return "UnknownStage";
    case State::BeforeMatch: return "BeforeMatch";
    case State::Preparation: return "Preparation";
    case State::SelfCheck: return "SelfCheck";
    case State::Countdown: return "Countdown";
    case State::Settlement: return "Settlement";
    case State::MissingRound: return "MissingRound";
    case State::MissingPause: return "MissingPause";
    case State::Paused: return "Paused";
    case State::MatchInProgress: return "MatchInProgress";
    }
    return "Unknown";
}

// Only these fixed samples reach the normal capture and scheduling path.
std::optional<QByteArray> sample(const QByteArray &command)
{
    if (command == "queue-loss") return QByteArray::fromHex("a1");
    if (command == "inflight") return QByteArray::fromHex("b1");
    if (command == "empty") return QByteArray("");
    if (command == "zero") return QByteArray(1, '\0');
    if (command == "full" || command == "oversize") {
        auto bytes = QByteArray::fromHex("00ff807f01").repeated(12);
        if (command == "oversize") bytes.append('\0');
        return bytes;
    }
    return std::nullopt;
}
} // namespace

int main(int argc, char **argv)
{
    QCoreApplication app(argc, argv);
    QCommandLineParser parser;
    for (const auto &name : {"port", "robot-id", "seat", "commands"})
        parser.addOption({QString::fromLatin1(name), QString::fromLatin1(name), "value"});
    if (!parser.parse(app.arguments()) || !parser.positionalArguments().isEmpty()
        || parser.optionNames().size() != 4) return 2;
    const int port = parser.value("port").toInt();
    const int id = parser.value("robot-id").toInt();
    if (port < 1 || port > 65535 || id < 1) return 2;
    const auto role = parser.value("seat");
    OperatorSeat seat;
    if (role == "heavy") seat = OperatorSeat::Heavy;
    else if (role == "infantry") seat = OperatorSeat::Infantry;
    else if (role == "unspecified") seat = OperatorSeat::Unspecified;
    else return 2;
    QFile commands(parser.value("commands"));
    if (!QFileInfo(commands).isFile() || !commands.open(QIODevice::ReadOnly)) return 2;

    const auto waitingSample = QByteArray::fromHex("a2");
    const auto afterLossSample = QByteArray::fromHex("b2");
    std::optional<QString> afterLossError;
    std::optional<rm27::application::HeavyControlInput::Ticket> late;
    int pendingAttempts = 0;
    QString pendingError;
    QByteArray current;
    std::optional<QString> outcome;
    bool armStateCheck = false;
    bool insideStateCheck = false;
    std::optional<QString> stateError;
    rm27::transport::LocalHeavyControlSession link(port, id, seat, [&](const QString &error, const QByteArray &data) {
        if (data == waitingSample) {
            pendingError = error;
            if (++pendingAttempts > 1 || error.isEmpty()) app.exit(9);
            return;
        }
        if (data == afterLossSample) {
            if (afterLossError || error.isEmpty()) app.exit(16);
            afterLossError = error;
            return;
        }
        if (insideStateCheck) { stateError = error; return; }
        if (current.isEmpty() || outcome) { app.exit(3); return; }
        outcome = error;
        if (current == "queue-loss" && error.isEmpty()) {
            // Reentry guarantees that the second sample waits for the scheduler.
            // Leave another capture unfinished until the new connection is ready.
            auto &input = link.session().heavyControlInput();
            const auto next = input.beginSample();
            if (!next || !input.submit(*next, waitingSample)) { app.exit(10); return; }
            late = input.beginSample();
            if (!late) app.exit(11);
        }
    });
    auto &session = link.session();
    auto &input = session.heavyControlInput();
    input.setEnabled(true);
    input.setSourceAvailable(true);
    input.setFocused(true);

    // The first attempt is deliberately made from a synchronous observer.
    // The session already sees the new state, but the MQTT drain is not done.
    QObject::connect(&session, &rm27::application::ClientSession::basicStateChanged, &app, [&] {
        if (!armStateCheck || session.heavyControlState() != State::MatchInProgress) return;
        armStateCheck = false;
        insideStateCheck = true;
        const auto ticket = input.beginSample();
        if (!ticket || !input.submit(*ticket, QByteArray(1, '\0')) || !stateError) app.exit(8);
        insideStateCheck = false;
    });

    QElapsedTimer elapsed;
    elapsed.start();
    const auto reply = [&](const QString &result, const QString &detail = {}) {
        QJsonObject row{{"command", QString::fromLatin1(current)}, {"result", result},
                        {"state", QString::fromLatin1(stateName(session.heavyControlState()))},
                        {"connected", session.connectionState() == rm27::domain::ConnectionState::Connected},
                        {"retrying", session.connectionState() == rm27::domain::ConnectionState::RetryWaiting},
                        {"pendingAttempts", pendingAttempts}, {"pendingError", pendingError}};
        if (!detail.isEmpty()) row.insert("detail", detail);
        if (current == "inflight" && afterLossError) row.insert("afterLossError", *afterLossError);
        if (current == "status" && stateError) {
            row.insert("duringStateChange", *stateError);
            stateError.reset();
        }
        std::cout << QJsonDocument(row).toJson(QJsonDocument::Compact).constData() << std::endl;
        current.clear();
        outcome.reset();
        elapsed.restart();
    };

    // Hold only this test's Qt loop. Wait for Paho itself to observe the
    // closed socket and allow the scheduler interval to elapse.
    const auto waitForTransportLoss = [&] {
        QElapsedTimer wait;
        wait.start();
        while (link.transportConnected()) {
            if (wait.hasExpired(5000)) { app.exit(15); return false; }
            QThread::msleep(2);
        }
        // A delayed write may have finished just before disconnection.
        QThread::msleep(20); // Longer than 1/75 s from either completion.
        return true;
    };

    QByteArray partial;
    QTimer poll;
    QObject::connect(&poll, &QTimer::timeout, &app, [&] {
        // One command at a time, including a submission deferred by the rate limit.
        if (current.isEmpty()) {
            if (elapsed.hasExpired(30000)) { app.exit(4); return; }
            partial += commands.readLine(32);
            if (commands.error() != QFileDevice::NoError || partial.size() > 16) {
                app.exit(5);
                return;
            }
            if (!partial.endsWith('\n')) return;
            partial.chop(1);
            if (partial.endsWith('\r')) partial.chop(1);
            current.swap(partial);
            elapsed.restart();
            if (current == "late") {
                const auto capture = std::exchange(late, std::nullopt);
                if (!capture) { app.exit(12); return; }
                if (!input.submit(*capture, QByteArray::fromHex("a3"))) { reply("denied"); return; }
            } else if (const auto bytes = sample(current)) {
                if (current == "queue-loss" && late) {
                    app.exit(13);
                    return;
                }
                const auto ticket = input.beginSample();
                if (!ticket || !input.submit(*ticket, *bytes)) { reply("denied"); return; }
            } else {
                if (current == "start") session.start();
                else if (current == "stop" || current == "quit") session.stop();
                else if (current == "focus" || current == "blur") input.setFocused(current == "focus");
                else if (current == "arm-status") armStateCheck = true;
                else if (current != "status") { app.exit(6); return; }
                const bool quit = current == "quit";
                reply("ok");
                if (quit) app.quit();
                return;
            }
        }
        if (outcome) {
            if (current == "queue-loss" && outcome->isEmpty()) {
                if (!late || pendingAttempts) { app.exit(14); return; }
                reply("queued");
                waitForTransportLoss();
            } else if (current == "inflight" && outcome->isEmpty()) {
                if (!waitForTransportLoss()) return;
                // The session still appears ready. Only the transport can
                // refuse the next write before Qt drains the loss event.
                const auto ticket = input.beginSample();
                if (!ticket || !input.submit(*ticket, afterLossSample) || !afterLossError) {
                    app.exit(17);
                    return;
                }
                reply("submitted");
            } else {
                reply(outcome->isEmpty() ? "submitted" : "failed", *outcome);
            }
        } else if (elapsed.hasExpired(2000)) {
            reply("failed", QStringLiteral("等待本地提交结果超时"));
            app.exit(7); // Never associate a late callback with a later command.
        }
    });
    poll.start(5);
    const int result = app.exec();
    session.stop();
    return result;
}
