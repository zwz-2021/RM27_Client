#include "RadarReading.h"

#include <cstddef>

namespace rm27::domain {
namespace {

// P-001 雷达先敌后己，顺序与全局血量相反。固定编号在编译期核对，收包时不猜阵营。
constexpr auto radarRobots(Team receiver)
{
    const auto allies = fieldRobotIds(receiver);
    const auto opponents = fieldRobotIds(receiver == Team::Red ? Team::Blue : Team::Red);
    std::array<RobotIdentity, RadarInfoToClient::robotCount> robots{};
    static_assert(robots.size() == allies.size() + opponents.size());
    for (std::size_t index = 0; index < allies.size(); ++index) {
        robots[index] = identifyRobot(opponents[index]).value();
        robots[opponents.size() + index] = identifyRobot(allies[index]).value();
    }
    return robots;
}

constexpr auto redReceiverTargets = radarRobots(Team::Red);
constexpr auto blueReceiverTargets = radarRobots(Team::Blue);

} // namespace

RadarHighlight RadarTarget::highlight() const
{
    switch (raw.is_high_light) {
    case 0: return RadarHighlight::None;
    case 1: return RadarHighlight::Highlighted;
    case 2: return RadarHighlight::PositionOffline;
    default: return RadarHighlight::Unknown;
    }
}

FieldPoint RadarTarget::metres() const
{
    constexpr double centimetresPerMetre = 100.0;
    return {raw.target_pos_x / centimetresPerMetre, raw.target_pos_y / centimetresPerMetre};
}

RadarPointState RadarTarget::pointState() const
{
    // 位置缺失的占位与原点处未高亮目标的线上字节相同。
    if (raw.target_pos_x == 0 && raw.target_pos_y == 0 && raw.is_high_light == 0) {
        return RadarPointState::AmbiguousZero;
    }
    return metres().insideField() ? RadarPointState::InField : RadarPointState::OutsideField;
}

std::variant<RadarReading, RadarIssue> readRadar(const RadarInfoToClient &sample, std::optional<Team> receiver)
{
    if (receiver != Team::Red && receiver != Team::Blue) {
        return RadarIssue::ReceiverTeam;
    }
    if (sample.robot_info.size() != RadarInfoToClient::robotCount) {
        return RadarIssue::EntryCount;
    }
    const auto &robots = *receiver == Team::Red ? redReceiverTargets : blueReceiverTargets;
    RadarReading result{*receiver, {}};
    for (std::size_t index = 0; index < robots.size(); ++index) {
        result.targets[index] = {robots[index], sample.robot_info[index]};
    }
    return result;
}

} // namespace rm27::domain
