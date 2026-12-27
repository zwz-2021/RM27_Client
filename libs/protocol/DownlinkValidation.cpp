#include "DownlinkValidation.h"

#include "EventValidation.h"
#include "WireValidation.h"
#include "domain/MapClickReading.h"
#include "domain/PathGeometry.h"

#include <cmath>

namespace rm27::protocol::detail {
namespace {

// 没有附加值域约束的消息保留全部原始值。
template<class T>
QString checkValue(const T &)
{
    return {};
}

QString checkValue(const domain::GlobalUnitData &value)
{
    if (!value.robot_health.empty() && value.robot_health.size() != domain::healthSlots.size()) {
        return QStringLiteral("robot_health 必须为空或为协议规定的 %1 项。").arg(domain::healthSlots.size());
    }
    if (!value.robot_bullets.empty() && value.robot_bullets.size() != domain::bulletSlots.size()) {
        return QStringLiteral("robot_bullets 必须为空或为 P-002 指定的己方 %1 项。").arg(domain::bulletSlots.size());
    }
    return {};
}

QString checkValue(const domain::EventData &value)
{
    return validateEvent(value);
}

QString checkValue(const domain::CustomByteBlock &value)
{
    if (value.data && value.data->size() > domain::CustomByteBlock::maxDataBytes) {
        return byteBlockSizeError();
    }
    return {};
}

QString checkValue(const domain::PenaltyInfo &value)
{
    constexpr std::uint32_t firstPenaltyType = 1;
    constexpr std::uint32_t lastPenaltyType = 6;
    if (!value.penalty_type || *value.penalty_type < firstPenaltyType || *value.penalty_type > lastPenaltyType) {
        return QStringLiteral("penalty_type 应为 1 至 6 的判罚类型。");
    }
    return {};
}

QString checkValue(const domain::RobotStaticData &value)
{
    if (value.heat_cooldown_rate && !std::isfinite(*value.heat_cooldown_rate)) {
        return QStringLiteral("heat_cooldown_rate 不是有限数值。");
    }
    return {};
}

QString checkValue(const domain::RobotDynamicData &value)
{
    if ((value.current_heat && !std::isfinite(*value.current_heat))
        || (value.last_projectile_fire_rate && !std::isfinite(*value.last_projectile_fire_rate))) {
        return QStringLiteral("机器人热量或射速不是有限数值。");
    }
    return {};
}

QString checkValue(const domain::RobotPosition &value)
{
    // 有限但超出场地的坐标仍是有效原值，能否落图另行判断。
    return value.hasFiniteValues() ? QString{} : QStringLiteral("RobotPosition 的坐标和朝向必须是有限数值。");
}

QString checkValue(const domain::MapClickInfo &value)
{
    const auto issue = domain::mapClickProblem(value);
    if (!issue) {
        return {};
    }
    return *issue == domain::MarkerDataIssue::RecipientSize ? recipientSizeError()
        : QStringLiteral("MapClickInfo 的地图坐标必须为有限数值。");
}

QString checkValue(const domain::RadarInfoToClient &value)
{
    return value.robot_info.size() == domain::RadarInfoToClient::robotCount ? QString{} : radarCountError();
}

QString checkValue(const domain::RobotPathPlanInfo &value)
{
    const auto problem = domain::pathOffsetProblem(value);
    if (!problem) {
        return {};
    }
    if (problem->issue == domain::PathIssue::OffsetCount) {
        return QStringLiteral("RobotPathPlanInfo 的 offset_x、offset_y 必须各有 %1 项。")
            .arg(domain::RobotPathPlanInfo::offsetCount);
    }
    const auto column = problem->issue == domain::PathIssue::OffsetX
        ? QStringLiteral("offset_x") : QStringLiteral("offset_y");
    return QStringLiteral("RobotPathPlanInfo 的 %1 第 %2 项必须在 -128 到 127 之间。")
        .arg(column).arg(problem->index + 1);
}

QString checkValue(const domain::RuneStatusSync &value)
{
    // 同步报文没有大小机关字段，环数是否适用由 RuneReading 结合比赛阶段判断。
    if (value.average_rings && !std::isfinite(*value.average_rings)) {
        return QStringLiteral("RuneStatusSync.average_rings 必须为有限数值。");
    }
    return {};
}

QString checkValue(const domain::RobotModuleData &value)
{
    constexpr std::uint32_t maxModuleState = 2;
    for (const auto field : {value.power_manager, value.rfid, value.light_strip, value.small_shooter,
                             value.big_shooter, value.uwb, value.armor, value.video_transmission,
                             value.capacitor, value.main_controller}) {
        if (field && *field > maxModuleState) {
            return QStringLiteral("模块状态必须为 0、1 或 2。");
        }
    }
    // modular_42mm 表示安装权限，不采用模块在线状态的三值编码。
    if (value.modular_42mm && *value.modular_42mm > 1) {
        return QStringLiteral("42mm 安装权限必须为 0 或 1。");
    }
    return {};
}

} // namespace

QString validateDownlink(const domain::BasicMessage &message)
{
    return std::visit([](const auto &value) { return checkValue(value); }, message);
}

} // namespace rm27::protocol::detail
