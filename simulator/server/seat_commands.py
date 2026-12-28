# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""按席下行样本与特殊机制的裁判命令。"""

from .simulator_services import SimulatorServices


_SAMPLE_FIELDS = {"command", "sample", "expected_robot_id", "expected_round", "expected_generation"}


def _save_sample(data, label, generation_key, save) -> dict:
    # 只有显式 null 停发，空对象表示仍发送一条各字段均缺失的报文。
    if data.keys() != _SAMPLE_FIELDS:
        raise ValueError(f"{label}请求字段不完整或含多余字段，请核对后重试")
    generation = save(
        data["sample"],
        expected_robot_id=data["expected_robot_id"],
        expected_round=data["expected_round"],
        expected_generation=data["expected_generation"],
    )
    return {generation_key: generation}


def apply_seat_command(services: SimulatorServices, cmd, data: dict) -> dict | None:
    """成功返回应答附加字段，未知命令返回 None。过期表单由样本表在锁内拒绝。"""
    state = services.state_manager
    if cmd == "set_performance_sample":
        return _save_sample(data, "性能同步", "performanceGeneration", state.set_performance_sample)
    if cmd == "set_sentry_status_sample":
        return _save_sample(data, "哨兵姿态", "sentryStatusGeneration", state.set_sentry_status_sample)
    if cmd == "set_dart_status_sample":
        return _save_sample(data, "飞镖状态", "dartStatusGeneration", state.set_dart_status_sample)
    if cmd == "set_tech_core_motion_state_sample":
        return _save_sample(
            data, "科技核心运动状态", "techCoreMotionStateGeneration", state.set_tech_core_motion_state_sample,
        )
    if cmd == "send_sentry_ctrl_result":
        if not services.mqtt_publisher:
            raise ValueError("MQTT 未启动，未提交哨兵演示结果")
        return {"outcome": services.mqtt_publisher.submit_sentry_ctrl_result(data)}

    if cmd == "set_global_special_mechanism":
        state.set_global_special_mechanism(
            data.get("mechanism_id"), data.get("mechanism_time_sec"), data.get("expected_generation"),
        )
    elif cmd == "set_global_special_mechanism_publishing":
        state.set_global_special_mechanism_publishing(data.get("enabled"), data.get("expected_generation"))
    else:
        return None
    return {}
