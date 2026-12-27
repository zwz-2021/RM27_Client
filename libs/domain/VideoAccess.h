#pragma once

#include "OperatorSeat.h"
#include "RunMode.h"

namespace rm27::domain {

// Existing infantry feeds follow the selected source. An additional seat
// must explicitly opt in to simulation. This cannot enable official video.
inline bool canPreviewSimulation(OperatorSeat seat)
{
    return seat == OperatorSeat::Heavy || seat == OperatorSeat::Commander;
}

inline bool receivesVideo(OperatorSeat seat, std::optional<RunMode> mode, bool simulationPreview)
{
    if (!mode || *mode == RunMode::Preview) return false;
    if (seat == OperatorSeat::Infantry) return true;
    return *mode == RunMode::Simulation && simulationPreview && canPreviewSimulation(seat);
}

} // namespace rm27::domain
