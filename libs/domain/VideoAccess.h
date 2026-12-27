#pragma once

#include "OperatorSeat.h"
#include "RunMode.h"

namespace rm27::domain {

// 当前附加预览开关只控制开发图源。它不提供官方视频授权。
inline bool canPreviewSimulation(OperatorSeat seat)
{
    return seat == OperatorSeat::Heavy || seat == OperatorSeat::Commander;
}

inline bool receivesVideo(OperatorSeat seat, std::optional<RunMode> mode, bool simulationPreview)
{
    if (!mode || *mode == RunMode::Preview) {
        return false;
    }
    if (seat == OperatorSeat::Infantry) {
        return true;
    }
    return *mode == RunMode::Simulation && simulationPreview && canPreviewSimulation(seat);
}

} // namespace rm27::domain
