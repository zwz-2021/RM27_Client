# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""席位下行样本、特殊机制及旧版展示面板的裁判命令。"""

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


def _update_legacy_panel(state, cmd, data) -> dict | None:
    """旧面板只改展示状态，不据此生成席位样本或判断命令成败。"""
    if cmd == "set_tech_core_motion_state":
        # RM27 事件 14 是重装战亡后临时激活，不能从敌方核心状态推断。
        state.set_tech_core_motion_state(
            maximum_difficulty_level=data.get("maximum_difficulty_level"),
            basic_state=data.get("basic_state"),
            status=data.get("status"),
            putin_state=data.get("putin_state"),
            move_state=data.get("move_state"),
            rotate_state=data.get("rotate_state"),
            enemy_core_status=data.get("enemy_core_status"),
            remain_time_all=data.get("remain_time_all"),
            remain_time_step=data.get("remain_time_step"),
        )
    elif cmd == "set_robot_performance_selection_sync":
        state.set_robot_performance_selection_sync(
            shooter=data.get("shooter", 1),
            chassis=data.get("chassis", 1),
            sentry_control=data.get("sentry_control", 0),
        )
    elif cmd == "set_sentry_status_sync":
        state.set_sentry_status_sync(
            posture_id=data.get("posture_id", 0),
            is_weakened=data.get("is_weakened", False),
            is_powered=data.get("is_powered", False),
        )
    else:
        return None
    return {}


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
        return _update_legacy_panel(state, cmd, data)
    return {}
