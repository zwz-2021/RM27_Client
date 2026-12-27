#pragma once

#include "MapClickRules.h"

namespace rm27::domain {

// §2.2.18 终端上行请求，字段逐项保留是否提供。发送资格由会话另行核对。
struct MapClickCmd {
    static constexpr int recipientBytes = mapClickRecipientBytes;
    std::optional<std::uint32_t> is_send_all;
    std::optional<std::string> robot_id; // 原始七字节，包括末尾补零
    std::optional<std::uint32_t> mode;
    std::optional<std::uint32_t> enemy_id;
    std::optional<std::uint32_t> ascii;
    std::optional<std::uint32_t> type;
    std::optional<float> map_x; // 旋转显示前的场地坐标，米
    std::optional<float> map_y;
};

} // namespace rm27::domain
