#pragma once

#include "FieldBounds.h"
#include "MapClickRules.h"

#include <cstdint>
#include <optional>
#include <string>
#include <vector>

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

// §2.2.16 和 P-004 起点与增量均为分米。两轴按下标配对，每个点相对同一个起点。
// 先保留 int32 再校验有符号范围，避免 128 等非法值缩窄为负数。
struct RobotPathPlanInfo {
    static constexpr int offsetCount = 49;
    static constexpr std::int32_t minOffsetDm = -128;
    static constexpr std::int32_t maxOffsetDm = 127;

    std::optional<std::uint32_t> intention;
    std::optional<std::uint32_t> start_pos_x;
    std::optional<std::uint32_t> start_pos_y;
    std::vector<std::int32_t> offset_x;
    std::vector<std::int32_t> offset_y;
    std::optional<std::uint32_t> sender_id;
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

// P-001 雷达子项沿用 proto3 隐式零值，坐标单位为厘米。按接收方阵营先敌后己解释八项。
struct RadarSingleRobotInfo {
    std::uint32_t target_pos_x = 0;
    std::uint32_t target_pos_y = 0;
    std::uint32_t is_high_light = 0;
};

struct RadarInfoToClient {
    static constexpr int robotCount = 8;
    std::vector<RadarSingleRobotInfo> robot_info;
};

} // namespace rm27::domain
