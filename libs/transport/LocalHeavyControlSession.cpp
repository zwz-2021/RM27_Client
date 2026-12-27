#include "LocalHeavyControlSession.h"
#include "MqttConnection.h"
#include "application/HeavyControlWriteClock.h"

#include <utility>

namespace rm27::transport {
namespace {

constexpr int connectTimeoutMs = 4000;

} // namespace

LocalHeavyControlSession::LocalHeavyControlSession(int port, int robotId, domain::OperatorSeat seat,
                                                   OnSubmit onSubmit)
    : source_(QStringLiteral("127.0.0.1"), port, robotId, connectTimeoutMs, seat)
{
    source_.controlWrites_ = std::make_shared<application::HeavyControlWriteClock>();
    session_.configureIdentity(robotId, QStringLiteral("本机重装上行联测"), seat);
    session_.heavyControlInput().setReceiver([this, report = std::move(onSubmit)](QByteArray data) {
        const auto error = submit(data);
        if (report) {
            report(error, data);
        }
    }, source_.controlWrites_);
}

QString LocalHeavyControlSession::submit(const QByteArray &data)
{
    if (session_.heavyControlState() != application::HeavyControlState::MatchInProgress) {
        return QStringLiteral("重装身份或比赛阶段不满足联测条件。");
    }
    return source_.submitLocalHeavyControl(session_.robotId(), data);
}

std::optional<std::chrono::steady_clock::time_point> LocalHeavyControlSession::lastWrite() const
{
    return source_.controlWrites_->last();
}

bool LocalHeavyControlSession::transportConnected() const
{
    return source_.connection_ && source_.connection_->transportConnected();
}

} // namespace rm27::transport
