#pragma once

#include "EventData.h"
#include "FieldBounds.h"
#include "MatchData.h"
#include "RobotIdentity.h"
#include "RobotStatusData.h"
#include "SeatStatusData.h"

#include <array>
#include <cstdint>
#include <optional>
#include <string>
#include <variant>
#include <vector>

namespace rm27::domain {

// §2.2.13. World coordinates (m) and heading (degrees, north = 0).
struct RobotPosition {
    std::optional<float> x, y, z, yaw;
    std::optional<std::uint32_t> robot_id;

    bool hasFiniteValues() const;
    bool outsideField() const;
};

struct Buff {
    std::optional<std::uint32_t> robot_id;
    std::optional<std::uint32_t> buff_type;
    std::optional<std::int32_t> buff_level;
    std::optional<std::uint32_t> buff_max_time;
    std::optional<std::uint32_t> buff_left_time;
};

struct PenaltyInfo {
    std::optional<std::uint32_t> penalty_type;
    std::optional<std::uint32_t> penalty_effect_sec;
    std::optional<std::uint32_t> total_penalty_num;
};

struct CustomByteBlock {
    static constexpr int maxDataBytes = 300;
    std::optional<std::string> data;
};

using BasicMessage = std::variant<GameData, GlobalUnitData, LogisticsData,
                                  RobotStaticData, RobotDynamicData, RobotModuleData,
                                  RobotInjuryData, RobotRespawnData, GlobalSpecialMechanismData, EventData,
                                  RuneStatusSync, RobotPerformanceSelectionSync,
                                  RobotPosition, Buff, PenaltyInfo, CustomByteBlock, SentryStatusSync, SentryCtrlResult, DartSelectTargetStatusSync,
                                  TechCoreMotionStateSync>;

} // namespace rm27::domain
