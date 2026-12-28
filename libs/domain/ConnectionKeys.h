#pragma once

#include "OperatorSeat.h"
#include "RunMode.h"

namespace rm27::domain {

// 配置和运行信息共用外部键，中文席位名仅用于显示。
inline constexpr const char *seatKey(OperatorSeat seat)
{
    switch (seat) {
    case OperatorSeat::Heavy: return "heavy";
    case OperatorSeat::Commander: return "commander";
    case OperatorSeat::Infantry: return "infantry";
    case OperatorSeat::Unspecified: break;
    }
    return "unspecified";
}

inline constexpr const char *modeKey(RunMode mode)
{
    switch (mode) {
    case RunMode::Official: return "official";
    case RunMode::Simulation: return "simulation";
    case RunMode::Preview: return "preview";
    }
    return "unavailable";
}

} // namespace rm27::domain
