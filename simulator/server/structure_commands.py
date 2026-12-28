# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""基地和前哨站的控制台输入。状态层判断阵营、冷却和状态变化，MQTT 层负责通知。"""

from .simulation_frame import OUTPOST_STOPPED


def _publisher(services, action):
    if services.mqtt_publisher is None:
        raise ValueError(f"MQTT 未启动，无法{action}")
    return services.mqtt_publisher


def _without_param(data, event):
    # 事件 11～13 没有参数，不能把网页编辑值附到事件后面。
    if data.get("param", "") != "":
        raise ValueError(f"{event}无参数")


def _structure_context(data):
    return {
        "team": data.get("team"),
        "expected_round": data.get("expected_round"),
        "expected_robot_id": data.get("expected_robot_id"),
        "expected_generation": data.get("expected_generation"),
    }


def _edit_base(services, cmd, data):
    _without_param(data, "基地遭到攻击事件")
    context = _structure_context(data)
    if cmd == "trigger_base_under_attack":
        publisher = _publisher(services, "发送事件")
        return publisher.notify_base_attacked(**context)
    relative = cmd == "adjust_base_hp"
    editor = services.mqtt_publisher or services.state_manager
    return editor.update_base_health(**context, value=data.get("delta" if relative else "hp"), relative=relative)


def _edit_armor(services, data):
    publisher = _publisher(services, "提交基地护甲状态修改")
    _without_param(data, "基地护甲展开事件")
    return publisher.update_base_protocol_state(
        data.get("team"), data.get("status"), data.get("shield"),
        expected_round=data.get("expected_round"),
        expected_robot_id=data.get("expected_robot_id"),
        expected_generation=data.get("expected_generation"),
    )


def _edit_outpost(services, cmd, data):
    publisher = _publisher(services, "提交前哨站血量修改")
    relative = cmd == "adjust_outpost_hp"
    return publisher.update_outpost_health(
        data.get("team"), data.get("delta" if relative else "hp"),
        relative=relative,
        expected_round=data.get("expected_round"),
        expected_generation=data.get("expected_generation"),
    )


def _edit_outpost_status(services, cmd, data):
    publisher = _publisher(services, "提交前哨站状态修改")
    _without_param(data, "前哨站停转事件")
    status = OUTPOST_STOPPED if cmd == "trigger_outpost_stopped" else data.get("status")
    return publisher.update_outpost_status(
        data.get("team"), status,
        expected_round=data.get("expected_round"),
        expected_robot_id=data.get("expected_robot_id"),
    )


def apply_structure_command(services, cmd, data) -> dict | None:
    """返回网页应答内容。None 表示命令不属于本组。"""
    match cmd:
        case "set_base_hp" | "adjust_base_hp" | "trigger_base_under_attack":
            return {"outcome": _edit_base(services, cmd, data)}
        case "set_base_protocol_state":
            return {"outcome": _edit_armor(services, data)}
        case "set_base_control" | "clear_base_control":
            context = _structure_context(data)
            if cmd == "clear_base_control":
                services.state_manager.clear_base_control(**context)
            else:
                services.state_manager.set_base_control(**context, control=data.get("control"))
            return {}
        case "set_outpost_hp" | "adjust_outpost_hp":
            return {"destroyed": _edit_outpost(services, cmd, data)}
        case "set_outpost_status" | "trigger_outpost_stopped":
            return {"outcome": _edit_outpost_status(services, cmd, data)}
        case "set_outpost_control" | "clear_outpost_control":
            context = _structure_context(data)
            if cmd == "clear_outpost_control":
                services.state_manager.clear_outpost_control(**context)
            else:
                services.state_manager.set_outpost_control(**context, control=data.get("control"))
            return {}
    return None
