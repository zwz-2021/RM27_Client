#pragma once

#include "EventData.h"

#include <cstdint>
#include <optional>
#include <string>

namespace rm27::domain {

// §2.2.14 等级按类型解释，防御值允许为负。两个时长均为实收秒数。
struct Buff {
    std::optional<std::uint32_t> robot_id;
    std::optional<std::uint32_t> buff_type;
    std::optional<std::int32_t> buff_level;
    std::optional<std::uint32_t> buff_max_time;
    std::optional<std::uint32_t> buff_left_time;
};

// 触发通知。静默不代表处罚结束或连接中断。
struct PenaltyInfo {
    std::optional<std::uint32_t> penalty_type;
    std::optional<std::uint32_t> penalty_effect_sec;
    std::optional<std::uint32_t> total_penalty_num;
};

// §2.2.20 最多 2.4 kbit，只计 data 的内容。缺失、空块和一个零字节各不相同。
struct CustomByteBlock {
    static constexpr int maxDataBytes = 300;
    std::optional<std::string> data; // 自有二进制副本，不按文本解析。
};

} // namespace rm27::domain
