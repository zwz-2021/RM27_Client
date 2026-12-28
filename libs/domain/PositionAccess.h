#pragma once

#include "OperatorSeat.h"

namespace rm27::domain {

// 位置报文另含对象编号，接收席位与坐标所属机器人须分别核对。
inline bool receivesOwnPosition(OperatorSeat seat, int robotId)
{
    return isInfantryFieldSeat(seat, robotId) || isHeavySeat(seat, robotId);
}

// P-007 指挥席与哨兵同阵营，分别使用空中机器人和哨兵的绝对编号。
inline std::uint32_t sentryRobotId(Team team)
{
    constexpr std::uint32_t sentryNumber = 7;
    return team == Team::Blue ? sentryNumber + blueRobotIdOffset : sentryNumber;
}

inline bool receivesSentryPosition(OperatorSeat seat, int robotId)
{
    return isCommanderSeat(seat, robotId);
}

inline bool receivesPosition(OperatorSeat seat, int robotId)
{
    return receivesOwnPosition(seat, robotId) || receivesSentryPosition(seat, robotId);
}

// 步兵扩展数据只读。会话还需核实新鲜静态身份，不能把订阅成功当成数据有效。
inline bool receivesPathPlan(OperatorSeat seat, int robotId)
{
    return isInfantryFieldSeat(seat, robotId);
}

// REQ-042/043 指挥席也显示实收标记，能否收到自己的请求内容由服务器分发决定。
inline bool receivesMapClick(OperatorSeat seat, int robotId)
{
    return isInfantryFieldSeat(seat, robotId) || isCommanderSeat(seat, robotId);
}

inline bool receivesRadar(OperatorSeat seat, int robotId)
{
    return isInfantryFieldSeat(seat, robotId);
}

// §2.2.24 步兵读本机性能，指挥席只判读同一主题中的哨兵方式。订阅不授予发送许可。
inline bool receivesPerformanceSelection(OperatorSeat seat, int robotId)
{
    return isInfantryFieldSeat(seat, robotId) || isCommanderSeat(seat, robotId);
}

inline bool receivesRuneStatus(OperatorSeat seat, int robotId)
{
    return isInfantryFieldSeat(seat, robotId);
}

// 科技核心状态不等于装配许可。
inline bool receivesTechCoreMotionState(OperatorSeat seat, int robotId)
{
    return isHeavySeat(seat, robotId);
}

// 指挥席可见同步和反馈，不据此推定可发指令。
inline bool receivesSentryStatus(OperatorSeat seat, int robotId)
{
    return isCommanderSeat(seat, robotId);
}

inline bool receivesSentryCtrlResult(OperatorSeat seat, int robotId)
{
    return isCommanderSeat(seat, robotId);
}

inline bool receivesDartStatus(OperatorSeat seat, int robotId)
{
    return isCommanderSeat(seat, robotId);
}

} // namespace rm27::domain
