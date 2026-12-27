#pragma once

#include "domain/RobotStatusData.h"
#include "rm27_base.pb.h"

namespace rm27::protocol::detail {

// 单机五类消息各自独立转换。保留协议类型和存在性，不从其他消息补默认值。
domain::RobotStaticData fromWire(const wire::RobotStaticStatus &source);
wire::RobotStaticStatus toWire(const domain::RobotStaticData &source);
domain::RobotDynamicData fromWire(const wire::RobotDynamicStatus &source);
wire::RobotDynamicStatus toWire(const domain::RobotDynamicData &source);
domain::RobotModuleData fromWire(const wire::RobotModuleStatus &source);
wire::RobotModuleStatus toWire(const domain::RobotModuleData &source);
domain::RobotInjuryData fromWire(const wire::RobotInjuryStat &source);
wire::RobotInjuryStat toWire(const domain::RobotInjuryData &source);
domain::RobotRespawnData fromWire(const wire::RobotRespawnStatus &source);
wire::RobotRespawnStatus toWire(const domain::RobotRespawnData &source);

} // namespace rm27::protocol::detail
