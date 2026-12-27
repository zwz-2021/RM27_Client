#pragma once

#include "domain/MatchData.h"
#include "rm27_base.pb.h"

namespace rm27::protocol::detail {

// 内部转换只复制字段。调用前由编解码入口完成报文结构及并行数组长度校验。
domain::GameData fromWire(const wire::GameStatus &source);
wire::GameStatus toWire(const domain::GameData &source);
domain::GlobalUnitData fromWire(const wire::GlobalUnitStatus &source);
wire::GlobalUnitStatus toWire(const domain::GlobalUnitData &source);
domain::LogisticsData fromWire(const wire::GlobalLogisticsStatus &source);
wire::GlobalLogisticsStatus toWire(const domain::LogisticsData &source);
domain::GlobalSpecialMechanismData fromWire(const wire::GlobalSpecialMechanism &source);
wire::GlobalSpecialMechanism toWire(const domain::GlobalSpecialMechanismData &source);

} // namespace rm27::protocol::detail
