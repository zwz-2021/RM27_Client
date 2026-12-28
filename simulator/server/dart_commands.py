# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""飞镖事件 9、10，闸门和目标状态统一通过席位样本处理。"""

from .simulator_services import SimulatorServices


def apply_dart_command(services: SimulatorServices, cmd, data: dict) -> dict | None:
    if cmd not in ("trigger_dart_hit", "trigger_dart_gate_opened"):
        return None
    publisher = services.mqtt_publisher
    if publisher is None:
        raise ValueError("MQTT 未启动，无法发送事件")
    context = {
        "expected_round": data.get("expected_round"),
        "expected_robot_id": data.get("expected_robot_id"),
        "expected_generation": data.get("expected_generation"),
    }
    if cmd == "trigger_dart_hit":
        if "param" in data:
            raise ValueError("请分别提交命中方和命中目标")
        if "opened_at_seconds" in data:
            opened = data["opened_at_seconds"]
            if type(opened) is not int:
                raise ValueError("关联开闸时刻应为比赛已过秒数")
            context["opened_at_seconds"] = opened
        outcome = publisher.notify_dart_hit(data.get("team"), data.get("target_id"), **context)
    else:
        if data.get("param", "") != "":
            raise ValueError("飞镖闸门开启事件无参数")
        outcome = publisher.notify_dart_gate_opened(data.get("team"), **context)
    return {"outcome": outcome}
