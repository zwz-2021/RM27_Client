#pragma once

#include "domain/FieldData.h"
#include "rm27_base.pb.h"

namespace rm27::protocol::detail {

// 保留原始场地单位，不在编解码时换算、旋转或裁切。转换后的数据按值持有。
domain::RobotPosition fromWire(const wire::RobotPosition &source);
wire::RobotPosition toWire(const domain::RobotPosition &source);
domain::RobotPathPlanInfo fromWire(const wire::RobotPathPlanInfo &source);
wire::RobotPathPlanInfo toWire(const domain::RobotPathPlanInfo &source);
domain::MapClickInfo fromWire(const wire::MapClickInfo &source);
wire::MapClickInfo toWire(const domain::MapClickInfo &source);
domain::RadarInfoToClient fromWire(const wire::RadarInfoToClient &source);
wire::RadarInfoToClient toWire(const domain::RadarInfoToClient &source);

} // namespace rm27::protocol::detail
