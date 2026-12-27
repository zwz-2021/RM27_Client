#include "MapFields.h"
#include "OptionalScalar.h"

namespace rm27::protocol::detail {

domain::RobotPosition fromWire(const wire::RobotPosition &source)
{
    domain::RobotPosition result;
    result.x = readScalar(source.has_x(), source.x());
    result.y = readScalar(source.has_y(), source.y());
    result.z = readScalar(source.has_z(), source.z());
    result.yaw = readScalar(source.has_yaw(), source.yaw());
    result.robot_id = readScalar(source.has_robot_id(), source.robot_id());
    return result;
}

wire::RobotPosition toWire(const domain::RobotPosition &source)
{
    wire::RobotPosition result;
    if (source.x) {
        result.set_x(*source.x);
    }
    if (source.y) {
        result.set_y(*source.y);
    }
    if (source.z) {
        result.set_z(*source.z);
    }
    if (source.yaw) {
        result.set_yaw(*source.yaw);
    }
    if (source.robot_id) {
        result.set_robot_id(*source.robot_id);
    }
    return result;
}

domain::RobotPathPlanInfo fromWire(const wire::RobotPathPlanInfo &source)
{
    domain::RobotPathPlanInfo result;
    result.intention = readScalar(source.has_intention(), source.intention());
    result.start_pos_x = readScalar(source.has_start_pos_x(), source.start_pos_x());
    result.start_pos_y = readScalar(source.has_start_pos_y(), source.start_pos_y());
    result.offset_x.assign(source.offset_x().begin(), source.offset_x().end());
    result.offset_y.assign(source.offset_y().begin(), source.offset_y().end());
    result.sender_id = readScalar(source.has_sender_id(), source.sender_id());
    return result;
}

wire::RobotPathPlanInfo toWire(const domain::RobotPathPlanInfo &source)
{
    wire::RobotPathPlanInfo result;
    if (source.intention) {
        result.set_intention(*source.intention);
    }
    if (source.start_pos_x) {
        result.set_start_pos_x(*source.start_pos_x);
    }
    if (source.start_pos_y) {
        result.set_start_pos_y(*source.start_pos_y);
    }
    for (const auto value : source.offset_x) {
        result.add_offset_x(value);
    }
    for (const auto value : source.offset_y) {
        result.add_offset_y(value);
    }
    if (source.sender_id) {
        result.set_sender_id(*source.sender_id);
    }
    return result;
}

domain::MapClickInfo fromWire(const wire::MapClickInfo &source)
{
    domain::MapClickInfo result;
    result.is_send_all = readScalar(source.has_is_send_all(), source.is_send_all());
    if (source.has_robot_id()) {
        result.robot_id = source.robot_id();
    }
    result.mode = readScalar(source.has_mode(), source.mode());
    result.enemy_id = readScalar(source.has_enemy_id(), source.enemy_id());
    result.ascii = readScalar(source.has_ascii(), source.ascii());
    result.type = readScalar(source.has_type(), source.type());
    result.map_x = readScalar(source.has_map_x(), source.map_x());
    result.map_y = readScalar(source.has_map_y(), source.map_y());
    return result;
}

wire::MapClickInfo toWire(const domain::MapClickInfo &source)
{
    wire::MapClickInfo result;
    if (source.is_send_all) {
        result.set_is_send_all(*source.is_send_all);
    }
    if (source.robot_id) {
        result.set_robot_id(*source.robot_id);
    }
    if (source.mode) {
        result.set_mode(*source.mode);
    }
    if (source.enemy_id) {
        result.set_enemy_id(*source.enemy_id);
    }
    if (source.ascii) {
        result.set_ascii(*source.ascii);
    }
    if (source.type) {
        result.set_type(*source.type);
    }
    if (source.map_x) {
        result.set_map_x(*source.map_x);
    }
    if (source.map_y) {
        result.set_map_y(*source.map_y);
    }
    return result;
}

domain::RadarInfoToClient fromWire(const wire::RadarInfoToClient &source)
{
    domain::RadarInfoToClient result;
    result.robot_info.reserve(source.robot_info_size());
    for (const auto &robot : source.robot_info()) {
        result.robot_info.push_back({robot.target_pos_x(), robot.target_pos_y(), robot.is_high_light()});
    }
    return result;
}

wire::RadarInfoToClient toWire(const domain::RadarInfoToClient &source)
{
    wire::RadarInfoToClient result;
    for (const auto &robot : source.robot_info) {
        // 缺位置也要发送空子消息，避免后续机器人的槽位前移。
        auto *entry = result.add_robot_info();
        entry->set_target_pos_x(robot.target_pos_x);
        entry->set_target_pos_y(robot.target_pos_y);
        entry->set_is_high_light(robot.is_high_light);
    }
    return result;
}

} // namespace rm27::protocol::detail
