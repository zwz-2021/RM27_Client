#include "LocalHeavyControlSession.h"
#include "application/HeavyControlScheduler.h"

#include <MQTTAsync.h>
#include <utility>

namespace rm27::transport {

LocalHeavyControlSession::LocalHeavyControlSession(int port, int robotId, domain::OperatorSeat seat,
                                                   OnSubmit onSubmit)
    : source_(QStringLiteral("127.0.0.1"), port, robotId, 4000, seat)
{
    source_.controlWrites_ = std::make_shared<application::HeavyControlWriteClock>();
    session_.configureIdentity(robotId, QStringLiteral("本机重装上行联测"), seat);
    session_.heavyControlInput().setReceiver([this, report = std::move(onSubmit)](QByteArray data) {
        const auto error = session_.heavyControlState() == application::HeavyControlState::MatchInProgress
            ? source_.submitLocalHeavyControl(session_.robotId(), data)
            : QStringLiteral("重装身份或比赛阶段不满足联测条件。");
        if (report) report(error, data);
    }, source_.controlWrites_);
}

std::optional<std::chrono::steady_clock::time_point> LocalHeavyControlSession::lastWrite() const
{
    return source_.controlWrites_->last();
}

bool LocalHeavyControlSession::transportConnected() const
{
    return source_.client_ && MQTTAsync_isConnected(source_.client_);
}

} // namespace rm27::transport
