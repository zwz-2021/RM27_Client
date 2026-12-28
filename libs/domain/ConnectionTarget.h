#pragma once

#include "OperatorSeat.h"

#include <array>

namespace rm27::domain {

// P-011 选机范围小于可解析的机器人清单。指挥手用空中编号接入，不能改用哨兵编号。
struct ConnectionTarget {
    int teamNumber;
    OperatorSeat seat;
    const char *title;

    constexpr int robotId(Team team) const
    {
        return teamNumber + (team == Team::Blue ? blueRobotIdOffset : 0);
    }
};

inline constexpr std::array<ConnectionTarget, 4> connectionTargets{{
    {1, OperatorSeat::Heavy, "重装"},
    {3, OperatorSeat::Infantry, "步兵 1"},
    {4, OperatorSeat::Infantry, "步兵 2"},
    {6, OperatorSeat::Commander, "指挥手"},
}};

// 已知角色未必可选。拒绝未列入表中的编号和与协议角色不符的映射。
inline const ConnectionTarget *connectionTargetFor(int robotId)
{
    const auto identity = identifyRobot(static_cast<std::uint32_t>(robotId));
    if (identity) {
        for (const auto &target : connectionTargets) {
            if (target.robotId(identity->team) == robotId && seatIdentityMatches(target.seat, robotId)) {
                return &target;
            }
        }
    }
    return nullptr;
}

} // namespace rm27::domain
