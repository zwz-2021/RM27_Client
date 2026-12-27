#pragma once

#include "FieldBounds.h"
#include "MapClickRules.h"

#include <cstdint>
#include <optional>
#include <string>

namespace rm27::domain {

// §2.2.13 坐标单位为米，yaw 为度，正北为 0。坐标不随观察席位旋转。
struct RobotPosition {
    std::optional<float> x;
    std::optional<float> y;
    std::optional<float> z;
    std::optional<float> yaw;
    std::optional<std::uint32_t> robot_id; // 缺失时不能用连接身份补齐。

    // 仅检查已提供的值。绘图还需判断 X、Y 是否同时存在以及归属是否正确。
    bool hasFiniteValues() const;
    bool outsideField() const;
};

// §2.2.17 下行同步，不能当作上行请求的逐条回执。
struct MapClickInfo {
    static constexpr int recipientBytes = mapClickRecipientBytes;
    std::optional<std::uint32_t> is_send_all;
    std::optional<std::string> robot_id; // 二进制编号列表，保留顺序和补零。
    std::optional<std::uint32_t> mode;
    std::optional<std::uint32_t> enemy_id;
    std::optional<std::uint32_t> ascii;
    std::optional<std::uint32_t> type;
    std::optional<float> map_x; // 场地坐标，米。
    std::optional<float> map_y;
};

} // namespace rm27::domain
