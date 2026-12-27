# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""网页飞镖控制。旧面板按阵营编辑，席位周期下行样本由 seat_commands 处理。"""

from .roster import legacy_panel_team, team_for_robot
from .simulator_services import SimulatorServices


_GATE_COMMANDS = ("set_dart_gate_status", "set_ally_dart_gate_status")
_DEFAULT_TARGET = 2
_OPEN_GATE = 2


def _edit_panel(state, cmd, data) -> tuple[str, int, int]:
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
    return team, target_id, open_state


def apply_dart_command(services: SimulatorServices, cmd, data: dict) -> dict | None:
    """处理旧网页演示。其联动事件不能作为真实设备的命中或开闸判据。"""
    if cmd != "set_dart_target" and cmd not in _GATE_COMMANDS:
        return None
    state = services.state_manager
    team, target_id, open_state = _edit_panel(state, cmd, data)
    publisher = services.mqtt_publisher
    if not publisher:
        return {}
    if cmd == "set_dart_target":
        hit_team = 1 if team == "red" else 2
        publisher.publish_event(9, f"{hit_team},{target_id}")
    elif open_state == _OPEN_GATE and team != team_for_robot(int(state.current_robot_id or 1)):
        publisher.publish_event(10, "")
    return {}
