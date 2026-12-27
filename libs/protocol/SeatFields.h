#pragma once

#include "domain/SeatStatusData.h"
#include "rm27_base.pb.h"

namespace rm27::protocol::detail {

// 按下行类型复制字段。性能同步与请求的字段相同，接收同步不能视作某次请求已成功。
domain::TechCoreMotionStateSync fromWire(const wire::TechCoreMotionStateSync &source);
wire::TechCoreMotionStateSync toWire(const domain::TechCoreMotionStateSync &source);
domain::RobotPerformanceSelectionSync fromWire(const wire::RobotPerformanceSelectionSync &source);
wire::RobotPerformanceSelectionSync toWire(const domain::RobotPerformanceSelectionSync &source);
domain::RuneStatusSync fromWire(const wire::RuneStatusSync &source);
wire::RuneStatusSync toWire(const domain::RuneStatusSync &source);
domain::SentryStatusSync fromWire(const wire::SentryStatusSync &source);
wire::SentryStatusSync toWire(const domain::SentryStatusSync &source);
domain::DartSelectTargetStatusSync fromWire(const wire::DartSelectTargetStatusSync &source);
wire::DartSelectTargetStatusSync toWire(const domain::DartSelectTargetStatusSync &source);
domain::SentryCtrlResult fromWire(const wire::SentryCtrlResult &source);
wire::SentryCtrlResult toWire(const domain::SentryCtrlResult &source);

} // namespace rm27::protocol::detail
