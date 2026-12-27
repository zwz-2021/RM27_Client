#include "SeatFields.h"
#include "OptionalScalar.h"
#include "PerformanceFields.h"

namespace rm27::protocol::detail {

domain::TechCoreMotionStateSync fromWire(const wire::TechCoreMotionStateSync &source)
{
    domain::TechCoreMotionStateSync result;
    result.maximum_difficulty_level =
        readScalar(source.has_maximum_difficulty_level(), source.maximum_difficulty_level());
    result.basic_state = readScalar(source.has_basic_state(), source.basic_state());
    result.putin_state = readScalar(source.has_putin_state(), source.putin_state());
    result.move_state = readScalar(source.has_move_state(), source.move_state());
    result.rotate_state = readScalar(source.has_rotate_state(), source.rotate_state());
    result.enemy_core_status = readScalar(source.has_enemy_core_status(), source.enemy_core_status());
    result.remain_time_all = readScalar(source.has_remain_time_all(), source.remain_time_all());
    result.remain_time_step = readScalar(source.has_remain_time_step(), source.remain_time_step());
    return result;
}

wire::TechCoreMotionStateSync toWire(const domain::TechCoreMotionStateSync &source)
{
    wire::TechCoreMotionStateSync result;
    if (source.maximum_difficulty_level) {
        result.set_maximum_difficulty_level(*source.maximum_difficulty_level);
    }
    if (source.basic_state) {
        result.set_basic_state(*source.basic_state);
    }
    if (source.putin_state) {
        result.set_putin_state(*source.putin_state);
    }
    if (source.move_state) {
        result.set_move_state(*source.move_state);
    }
    if (source.rotate_state) {
        result.set_rotate_state(*source.rotate_state);
    }
    if (source.enemy_core_status) {
        result.set_enemy_core_status(*source.enemy_core_status);
    }
    if (source.remain_time_all) {
        result.set_remain_time_all(*source.remain_time_all);
    }
    if (source.remain_time_step) {
        result.set_remain_time_step(*source.remain_time_step);
    }
    return result;
}

domain::RobotPerformanceSelectionSync fromWire(const wire::RobotPerformanceSelectionSync &source)
{
    return performanceFields<domain::RobotPerformanceSelectionSync>(source);
}

wire::RobotPerformanceSelectionSync toWire(const domain::RobotPerformanceSelectionSync &source)
{
    return performanceWire<wire::RobotPerformanceSelectionSync>(source);
}

domain::RuneStatusSync fromWire(const wire::RuneStatusSync &source)
{
    domain::RuneStatusSync result;
    result.rune_status = readScalar(source.has_rune_status(), source.rune_status());
    result.activated_arms = readScalar(source.has_activated_arms(), source.activated_arms());
    result.average_rings = readScalar(source.has_average_rings(), source.average_rings());
    return result;
}

wire::RuneStatusSync toWire(const domain::RuneStatusSync &source)
{
    wire::RuneStatusSync result;
    if (source.rune_status) {
        result.set_rune_status(*source.rune_status);
    }
    if (source.activated_arms) {
        result.set_activated_arms(*source.activated_arms);
    }
    if (source.average_rings) {
        result.set_average_rings(*source.average_rings);
    }
    return result;
}

domain::SentryStatusSync fromWire(const wire::SentryStatusSync &source)
{
    domain::SentryStatusSync result;
    result.posture_id = readScalar(source.has_posture_id(), source.posture_id());
    result.is_weakened = readScalar(source.has_is_weakened(), source.is_weakened());
    result.is_powered = readScalar(source.has_is_powered(), source.is_powered());
    return result;
}

wire::SentryStatusSync toWire(const domain::SentryStatusSync &source)
{
    wire::SentryStatusSync result;
    if (source.posture_id) {
        result.set_posture_id(*source.posture_id);
    }
    if (source.is_weakened) {
        result.set_is_weakened(*source.is_weakened);
    }
    if (source.is_powered) {
        result.set_is_powered(*source.is_powered);
    }
    return result;
}

domain::DartSelectTargetStatusSync fromWire(const wire::DartSelectTargetStatusSync &source)
{
    domain::DartSelectTargetStatusSync result;
    result.target_id = readScalar(source.has_target_id(), source.target_id());
    result.open = readScalar(source.has_open(), source.open());
    return result;
}

wire::DartSelectTargetStatusSync toWire(const domain::DartSelectTargetStatusSync &source)
{
    wire::DartSelectTargetStatusSync result;
    if (source.target_id) {
        result.set_target_id(*source.target_id);
    }
    if (source.open) {
        result.set_open(*source.open);
    }
    return result;
}

domain::SentryCtrlResult fromWire(const wire::SentryCtrlResult &source)
{
    domain::SentryCtrlResult result;
    result.command_id = readScalar(source.has_command_id(), source.command_id());
    result.result_code = readScalar(source.has_result_code(), source.result_code());
    return result;
}

wire::SentryCtrlResult toWire(const domain::SentryCtrlResult &source)
{
    wire::SentryCtrlResult result;
    if (source.command_id) {
        result.set_command_id(*source.command_id);
    }
    if (source.result_code) {
        result.set_result_code(*source.result_code);
    }
    return result;
}

} // namespace rm27::protocol::detail
