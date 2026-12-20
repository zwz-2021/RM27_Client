#include "application/ClientSession.h"
#include "transport/LocalHeavyControlSession.h"

#include <QCommandLineParser>
#include <QCoreApplication>
#include <QElapsedTimer>
#include <QFile>
#include <QFileInfo>
#include <QJsonDocument>
#include <QJsonObject>
#include <QTimer>
#include <iostream>
#include <optional>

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

    QByteArray current;
    std::optional<QString> outcome;
    bool armStateCheck = false;
    bool insideStateCheck = false;
    std::optional<QString> stateError;
    rm27::transport::LocalHeavyControlSession link(port, id, seat, [&](const QString &error, const QByteArray &) {
        if (insideStateCheck) { stateError = error; return; }
        if (current.isEmpty() || outcome) { app.exit(3); return; }
        outcome = error;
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
                        {"connected", session.connectionState() == rm27::domain::ConnectionState::Connected}};
        if (!detail.isEmpty()) row.insert("detail", detail);
        if (current == "status" && stateError) {
            row.insert("duringStateChange", *stateError);
            stateError.reset();
        }
        std::cout << QJsonDocument(row).toJson(QJsonDocument::Compact).constData() << std::endl;
        current.clear();
        outcome.reset();
        elapsed.restart();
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
            if (const auto bytes = sample(current)) {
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
            reply(outcome->isEmpty() ? "submitted" : "failed", *outcome);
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
