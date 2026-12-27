#pragma once

#include <algorithm>
#include <array>
#include <cstdint>
#include <optional>

namespace rm27::domain {

enum class Team { Red, Blue };
enum class RobotRole { Heavy, Reserved, Infantry, Aerial, Sentry, Dart, Radar, Base, Outpost };

inline constexpr int blueRobotIdOffset = 100;

// 附录二按阵营内编号 1～11 排列。编号 2 保留，10 和 11 是场地设施。
inline constexpr std::array<RobotRole, 11> rolesByNumber{
    RobotRole::Heavy, RobotRole::Reserved,
    RobotRole::Infantry, RobotRole::Infantry, RobotRole::Infantry,
    RobotRole::Aerial, RobotRole::Sentry, RobotRole::Dart, RobotRole::Radar,
    RobotRole::Base, RobotRole::Outpost,
};

struct RobotIdentity {
    std::uint32_t id;
    Team team;
    RobotRole role;

    std::uint32_t teamNumber() const
    {
        return team == Team::Blue ? id - blueRobotIdOffset : id;
    }
};

// 可配置的接收身份比可识别的编号少。入选此表不代表获得操作授权。
inline constexpr std::array<int, 16> mqttRobotIds{
    1, 3, 4, 5, 6, 7, 8, 9, 101, 103, 104, 105, 106, 107, 108, 109,
};

inline bool isMqttRobotId(int robotId)
{
    return std::find(mqttRobotIds.begin(), mqttRobotIds.end(), robotId) != mqttRobotIds.end();
}

inline std::optional<RobotRole> roleForNumber(std::uint32_t number)
{
    if (number == 0 || number > rolesByNumber.size()) {
        return std::nullopt;
    }
    return rolesByNumber[number - 1];
}

// 只对定义范围内的完整 ID 判阵营。不能直接取余，否则 201 也会被认成重装。
inline std::optional<RobotIdentity> identifyRobot(std::uint32_t id)
{
    const bool blue = id > blueRobotIdOffset;
    const auto role = roleForNumber(blue ? id - blueRobotIdOffset : id);
    if (!role) {
        return std::nullopt;
    }
    return RobotIdentity{id, blue ? Team::Blue : Team::Red, *role};
}

// P-003 只解释 RobotStaticStatus.robot_type，不能用于其他报文的 type。
inline std::optional<RobotRole> robotRoleFromStaticType(std::uint32_t type)
{
    // 这版接收端只用 1～9 作类型回退。完整 ID 仍可识别场地设施。
    constexpr std::uint32_t lastRobotType = 9;
    if (type > lastRobotType) {
        return std::nullopt;
    }
    return roleForNumber(type);
}

} // namespace rm27::domain
