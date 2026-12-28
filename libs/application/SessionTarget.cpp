#include "ClientSession.h"

#include "SampleFreshness.h"

namespace rm27::application {

bool ClientSession::acceptPosition(const domain::RobotPosition &report, const Reception &reception)
{
    const bool sentry = receivesSentryPosition();
    if (!reception.identityReady || (!sentry && !receivesOwnPosition())) {
        // 本机坐标沿用基础报文通知，哨兵坐标只在席位读数变化时通知。
        return !sentry;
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
    if (!reception.identityReady || !buff.robot_id || !domain::identifyRobot(*buff.robot_id)
        || buff.robot_id != basicState_.robotStatic.value->robot_id) {
        return false;
    }
    if (buff.buff_type == domain::BuffReadings::exchangeType) {
        exchangeBuffLife_ = basicState_.robotStatic.value->activeOnField() ? lifeGeneration_ : 0;
    }
    auto &reading = basicState_.buffs.forType(buff.buff_type);
    reading.sample = {buff, false, reception.receivedAtMs};
    refreshBuff(reading, reception.nowMs);
    return true;
}

} // namespace rm27::application
