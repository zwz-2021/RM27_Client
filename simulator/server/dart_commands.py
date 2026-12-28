# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""网页飞镖控制。旧面板按阵营编辑，席位周期下行样本由 seat_commands 处理。"""

from .roster import legacy_panel_team
from .simulator_services import SimulatorServices


_GATE_COMMANDS = ("set_dart_gate_status", "set_ally_dart_gate_status")
_DEFAULT_TARGET = 2
_OPEN_GATE = 2


def _edit_panel(state, cmd, data) -> None:
    team = legacy_panel_team(data.get("team", "red"))
    target_id = int(data.get("target_id", _DEFAULT_TARGET))
    if cmd == "set_dart_target":
        # 只改目标时保留该阵营原有的闸门状态。
        open_state = int(state.get_dart_status(team).get("open", 0))
    else:
        open_state = int(data.get("open_state", _OPEN_GATE))
    state.set_dart_status_sync(target_id, open_state, team)
    if cmd in _GATE_COMMANDS:
        state.log("Referee", f"{team.upper()} dart gate status sync: target_id={target_id}, open={open_state}")


def apply_dart_command(services: SimulatorServices, cmd, data: dict) -> dict | None:
    """编辑只改旧面板。事件 9、10 另行触发，结果返回给提交方。"""
    if cmd == "set_dart_target" or cmd in _GATE_COMMANDS:
        _edit_panel(services.state_manager, cmd, data)
        return {}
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
