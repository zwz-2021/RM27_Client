#pragma once

#include "RobotStatusData.h"

namespace rm27::domain {

using ModuleMember = std::optional<std::uint32_t> RobotModuleData::*;

// 制作规范表 3-3（第 47～48 页）。适用只描述应核对的字段，不保证收到过数据或设备在线。
// 缺少有效角色时返回空，不能把身份未知标成模块不适用。
inline std::optional<bool> moduleApplicable(std::optional<RobotRole> role, ModuleMember member)
{
    if (!role || *role == RobotRole::Reserved || *role == RobotRole::Base || *role == RobotRole::Outpost) {
        return std::nullopt;
    }
    using Data = RobotModuleData;
    if (member == &Data::main_controller || member == &Data::power_manager) {
        return true;
    }
    if (member == &Data::big_shooter || member == &Data::modular_42mm) {
        return *role == RobotRole::Heavy;
    }
    if (member == &Data::small_shooter) {
        return *role == RobotRole::Infantry || *role == RobotRole::Sentry;
    }
    const bool ground = *role == RobotRole::Heavy || *role == RobotRole::Infantry || *role == RobotRole::Sentry;
    if (member == &Data::video_transmission) {
        return ground || *role == RobotRole::Aerial;
    }
    return ground;
}

} // namespace rm27::domain
