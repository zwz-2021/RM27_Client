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

} // namespace rm27::protocol::detail
