#pragma once

#include "domain/ReportData.h"
#include "rm27_base.pb.h"

namespace rm27::protocol::detail {

// 同步复制事件、增益、判罚和二进制块，不缓存通知或推导剩余时间。
domain::EventData fromWire(const wire::Event &source);
wire::Event toWire(const domain::EventData &source);
domain::Buff fromWire(const wire::Buff &source);
wire::Buff toWire(const domain::Buff &source);
domain::PenaltyInfo fromWire(const wire::PenaltyInfo &source);
wire::PenaltyInfo toWire(const domain::PenaltyInfo &source);
domain::CustomByteBlock fromWire(const wire::CustomByteBlock &source);
wire::CustomByteBlock toWire(const domain::CustomByteBlock &source);

} // namespace rm27::protocol::detail
