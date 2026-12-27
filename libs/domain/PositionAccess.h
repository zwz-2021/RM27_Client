#pragma once

#include "BasicData.h"
#include "OperatorSeat.h"

namespace rm27::domain {

// Local field data scope. Actual routing on official equipment is unverified.
inline bool isInfantryFieldSeat(OperatorSeat seat, int robotId)
{
    const auto identity = identifyRobot(static_cast<std::uint32_t>(robotId));
    return seat == OperatorSeat::Infantry && identity && identity->role == RobotRole::Infantry;
}

inline bool receivesPerformanceSelection(OperatorSeat seat, int robotId)
{
    return isInfantryFieldSeat(seat, robotId);
}

// Heavy-seat eligibility says nothing about assembly permission or phase.
inline bool isHeavySeat(OperatorSeat seat, int robotId)
{
    const auto identity = identifyRobot(static_cast<std::uint32_t>(robotId));
    return seat == OperatorSeat::Heavy && identity && identity->role == RobotRole::Heavy;
}

inline bool receivesTechCoreMotionState(OperatorSeat seat, int robotId)
{
    return isHeavySeat(seat, robotId);
}

// P-007: the local commander connects as the aerial seat even if it is not fielded.
inline bool isCommanderSeat(OperatorSeat seat, int robotId)
{
    const auto identity = identifyRobot(static_cast<std::uint32_t>(robotId));
    return seat == OperatorSeat::Commander && identity && identity->role == RobotRole::Aerial;
}

inline bool receivesOperatorPenalty(OperatorSeat seat, int robotId)
{
    return isHeavySeat(seat, robotId) || isCommanderSeat(seat, robotId);
}

inline bool receivesOwnPosition(OperatorSeat seat, int robotId)
{
    return isHeavySeat(seat, robotId);
}

inline bool receivesSentryPosition(OperatorSeat seat, int robotId)
{
    return isCommanderSeat(seat, robotId);
}

inline bool receivesPosition(OperatorSeat seat, int robotId)
{
    return receivesOwnPosition(seat, robotId) || receivesSentryPosition(seat, robotId);
}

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

inline bool receivesRuneStatus(OperatorSeat seat, int robotId)
{
    return isInfantryFieldSeat(seat, robotId);
}

} // namespace rm27::domain
