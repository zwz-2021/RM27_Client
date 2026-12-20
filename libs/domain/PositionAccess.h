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

inline bool receivesRuneStatus(OperatorSeat seat, int robotId)
{
    return isInfantryFieldSeat(seat, robotId);
}

} // namespace rm27::domain
