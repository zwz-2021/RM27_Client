#pragma once

#include "RobotIdentity.h"

namespace rm27::domain {

// 本机席位独立于 MQTT 身份。切换显示布局不能改变机器人编号或授予操作权限。
enum class OperatorSeat { Unspecified, Infantry, Heavy, Commander };

// P-007 指挥席沿用空中机器人编号 6/106，不依赖空中系统是否上场。
// 这里只匹配配置，实际收发还需检查连接、实收身份和逐项授权。
inline bool seatIdentityMatches(OperatorSeat seat, int robotId)
{
    const auto identity = identifyRobot(static_cast<std::uint32_t>(robotId));
    if (!identity) {
        return false;
    }
    switch (seat) {
    case OperatorSeat::Infantry: return identity->role == RobotRole::Infantry;
    case OperatorSeat::Heavy: return identity->role == RobotRole::Heavy;
    case OperatorSeat::Commander: return identity->role == RobotRole::Aerial;
    case OperatorSeat::Unspecified: return false;
    }
    return false;
}

inline bool isInfantryFieldSeat(OperatorSeat seat, int robotId)
{
    return seat == OperatorSeat::Infantry && seatIdentityMatches(seat, robotId);
}

inline bool isHeavySeat(OperatorSeat seat, int robotId)
{
    return seat == OperatorSeat::Heavy && seatIdentityMatches(seat, robotId);
}

inline bool isCommanderSeat(OperatorSeat seat, int robotId)
{
    return seat == OperatorSeat::Commander && seatIdentityMatches(seat, robotId);
}

// 步兵席始终只读。重装与指挥仅进入后续条件检查，不能据此直接发送。
inline bool isOperatorSeat(OperatorSeat seat, int robotId)
{
    return isHeavySeat(seat, robotId) || isCommanderSeat(seat, robotId);
}

} // namespace rm27::domain
