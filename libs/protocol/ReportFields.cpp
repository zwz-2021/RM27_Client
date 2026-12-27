#include "ReportFields.h"
#include "OptionalScalar.h"

namespace rm27::protocol::detail {

domain::EventData fromWire(const wire::Event &source)
{
    domain::EventData result;
    result.event_id = readScalar(source.has_event_id(), source.event_id());
    if (source.has_param()) {
        result.param = source.param();
    }
    return result;
}

wire::Event toWire(const domain::EventData &source)
{
    wire::Event result;
    if (source.event_id) {
        result.set_event_id(*source.event_id);
    }
    if (source.param) {
        result.set_param(*source.param);
    }
    return result;
}

domain::Buff fromWire(const wire::Buff &source)
{
    domain::Buff result;
    result.robot_id = readScalar(source.has_robot_id(), source.robot_id());
    result.buff_type = readScalar(source.has_buff_type(), source.buff_type());
    result.buff_level = readScalar(source.has_buff_level(), source.buff_level());
    result.buff_max_time = readScalar(source.has_buff_max_time(), source.buff_max_time());
    result.buff_left_time = readScalar(source.has_buff_left_time(), source.buff_left_time());
    return result;
}

wire::Buff toWire(const domain::Buff &source)
{
    wire::Buff result;
    if (source.robot_id) {
        result.set_robot_id(*source.robot_id);
    }
    if (source.buff_type) {
        result.set_buff_type(*source.buff_type);
    }
    if (source.buff_level) {
        result.set_buff_level(*source.buff_level);
    }
    if (source.buff_max_time) {
        result.set_buff_max_time(*source.buff_max_time);
    }
    if (source.buff_left_time) {
        result.set_buff_left_time(*source.buff_left_time);
    }
    return result;
}

domain::PenaltyInfo fromWire(const wire::PenaltyInfo &source)
{
    domain::PenaltyInfo result;
    result.penalty_type = readScalar(source.has_penalty_type(), source.penalty_type());
    result.penalty_effect_sec = readScalar(source.has_penalty_effect_sec(), source.penalty_effect_sec());
    result.total_penalty_num = readScalar(source.has_total_penalty_num(), source.total_penalty_num());
    return result;
}

wire::PenaltyInfo toWire(const domain::PenaltyInfo &source)
{
    wire::PenaltyInfo result;
    if (source.penalty_type) {
        result.set_penalty_type(*source.penalty_type);
    }
    if (source.penalty_effect_sec) {
        result.set_penalty_effect_sec(*source.penalty_effect_sec);
    }
    if (source.total_penalty_num) {
        result.set_total_penalty_num(*source.total_penalty_num);
    }
    return result;
}

domain::CustomByteBlock fromWire(const wire::CustomByteBlock &source)
{
    domain::CustomByteBlock result;
    if (source.has_data()) {
        result.data = source.data();
    }
    return result;
}

wire::CustomByteBlock toWire(const domain::CustomByteBlock &source)
{
    wire::CustomByteBlock result;
    if (source.data) {
        result.set_data(*source.data);
    }
    return result;
}

} // namespace rm27::protocol::detail
