#pragma once

#include "FieldBounds.h"

#include <cstdint>
#include <optional>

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

} // namespace rm27::domain
