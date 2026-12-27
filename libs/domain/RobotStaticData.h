#pragma once

#include "RobotIdentity.h"

#include <cstdint>
#include <optional>

namespace rm27::domain {

// §2.2.10 公开字段与协议逐一对应。缺失、显式零、未知编号分别保留，不填充连接身份。
struct RobotStaticData {
    std::optional<std::uint32_t> connection_state;
    std::optional<std::uint32_t> field_state;
    std::optional<std::uint32_t> alive_state;
    std::optional<std::uint32_t> robot_id;
    std::optional<std::uint32_t> robot_type;
    std::optional<std::uint32_t> performance_system_shooter;
    std::optional<std::uint32_t> performance_system_chassis;
    std::optional<std::uint32_t> level;
    std::optional<std::uint32_t> max_health;
    std::optional<std::uint32_t> max_heat;
    std::optional<float> heat_cooldown_rate;          // 每秒冷却量
    std::optional<std::uint32_t> max_power;           // W
    std::optional<std::uint32_t> max_buffer_energy;   // J
    std::optional<std::uint32_t> max_chassis_energy;  // 保留原值，单位待确认

    // 缺失、未知或未定义的状态不满足任一判定。
    bool reportsAlive() const
    {
        return alive_state == 1;
    }

    bool reportsDeath() const
    {
        return alive_state == 2;
    }

    // §2.2.10 的在场编码为 0。三项都明确才可把动态报文关联到当前这次存活。
    bool activeOnField() const
    {
        return connection_state == 1 && field_state == 0 && reportsAlive();
    }

    // 只有实收的有效编号能确定身份与阵营。
    std::optional<RobotIdentity> identity() const
    {
        return robot_id ? identifyRobot(*robot_id) : std::nullopt;
    }

    std::optional<RobotRole> role() const
    {
        if (const auto robot = identity()) {
            return robot->role;
        }
        return robot_type ? robotRoleFromStaticType(*robot_type) : std::nullopt;
    }

    // P-003 比较阵营内编号。即使 104 与类型 3 都是步兵，编号仍不一致。
    bool hasTypeMismatch() const
    {
        const auto robot = identity();
        return robot && robot_type && *robot_type != robot->teamNumber();
    }
};

} // namespace rm27::domain
