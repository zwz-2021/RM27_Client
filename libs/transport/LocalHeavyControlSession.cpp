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
    domain::OperationGrants permissions;
    permissions.record(domain::Operation::CustomControl, seat, robotId);
    session_.configureAccess(robotId, QStringLiteral("本机重装上行联测"), seat, permissions);
    if (onSubmit) {
        QObject::connect(&session_, &application::ClientSession::heavyControlSubmitted,
                         &session_, std::move(onSubmit));
    }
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
