#pragma once

#include "FieldData.h"
#include "MatchData.h"
#include "ReportData.h"
#include "RobotStatusData.h"
#include "SeatStatusData.h"

#include <variant>

namespace rm27::domain {

// MQTT 下行数据的公开入口。字段按各自报文保留原值，接收时间和过期状态见 BasicSample。
using BasicMessage = std::variant<
    GameData, GlobalUnitData, LogisticsData,
    RobotStaticData, RobotDynamicData, RobotModuleData,
    RobotInjuryData, RobotRespawnData, GlobalSpecialMechanismData,
    EventData, RuneStatusSync, RobotPerformanceSelectionSync,
    RobotPosition, Buff, PenaltyInfo,
    CustomByteBlock, SentryStatusSync, SentryCtrlResult,
    DartSelectTargetStatusSync, TechCoreMotionStateSync,
    RobotPathPlanInfo, MapClickInfo, RadarInfoToClient>;

} // namespace rm27::domain
