#include "ClientSession.h"

#include "SampleFreshness.h"

namespace rm27::application {

bool ClientSession::acceptPosition(const domain::RobotPosition &report, const Reception &reception)
{
    const bool sentry = receivesSentryPosition();
    if (!reception.identityReady || (!sentry && !receivesOwnPosition())) {
        return false;
    }

    // §2.2.13 与 P-007。指挥席 6/106 接收己方 7/107 的位置，不能把连接身份当成坐标归属。
    const auto receiver = basicState_.robotStatic.value->identity();
    if (!receiver) {
        return false;
    }
    const auto expectedId = sentry ? domain::sentryRobotId(receiver->team) : receiver->id;
    auto &reading = sentry ? basicState_.sentryPosition : basicState_.robotPosition;
    reading.update(report, expectedId, reception.receivedAtMs, reception.expired(slowSampleMs));
    return true;
}

bool ClientSession::acceptBuff(const domain::Buff &buff, const Reception &reception)
{
    // §2.2.14 必须由报文明确给出目标，不用当前席位补齐缺失编号。
    if (!reception.identityReady || !domain::isHeavySeat(seat_, robotId_)
        || buff.robot_id != basicState_.robotStatic.value->robot_id) {
        return false;
    }
    basicState_.lastBuff = {buff, reception.expired(slowSampleMs), reception.receivedAtMs};
    auto &reading = basicState_.buffs.select(buff.buff_type.value_or(0));
    reading.sample = basicState_.lastBuff;
    refreshBuff(reading, reception.nowMs);
    return true;
}

} // namespace rm27::application
