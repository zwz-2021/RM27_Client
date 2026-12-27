# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""能量机关网页表单。场景由模拟时钟驱动，手动读数和提交成绩单独处理。"""

from .rune_opportunities import LARGE_RUNE, SMALL_RUNE
from .simulator_services import SimulatorServices


_MANUAL_COMMANDS = ("activate_rune", "reset_activate_rune", "set_rune_metrics", "finish_activate_rune")


def _apply_scenario(state, data) -> None:
    action = data.get("action")
    if action not in ("begin", "start", "end"):
        raise ValueError("请指定开启场景、开始激活或退出场景")
    fields = {"command", "action", "expected_round", "expected_generation"}
    if action == "start":
        fields.update(("team", "rune_type"))
    if data.keys() != fields:
        raise ValueError("机关场景请求字段不完整或含多余字段，请刷新后重试")

    context = {"expected_round": data["expected_round"], "expected_generation": data["expected_generation"]}
    if action == "begin":
        state.begin_rune_scenario(**context)
    elif action == "start":
        state.start_scenario_rune(data["rune_type"], data["team"], **context)
    else:
        state.end_rune_scenario(**context)


def _manual_context(data) -> tuple[str, int | None, str | None]:
    team = data.get("team")
    if team not in ("red", "blue"):
        raise ValueError("请明确选择红方或蓝方能量机关")
    # 旧手动表单可以省略局次和版本，显式空值不能绕过校验。
    expected_round = data.get("expected_round")
    if "expected_round" in data and type(expected_round) is not int:
        raise ValueError("请核对当前局次后重新操作能量机关")
    generation = data.get("expected_generation")
    if "expected_generation" in data and (not isinstance(generation, str) or not generation):
        raise ValueError("请核对当前机关场景后重新操作")
    return team, expected_round, generation


def apply_rune_command(services: SimulatorServices, cmd, data: dict) -> dict | None:
    """完成时只回传实际提交的事件编号。其他成功操作返回空字典，未识别命令返回 None。"""
    state = services.state_manager
    if cmd == "rune_scenario":
        _apply_scenario(state, data)
        return {}
    if cmd not in _MANUAL_COMMANDS:
        return None

    team, expected_round, generation = _manual_context(data)
    rune_type = data.get("rune_type")
    arms = data.get("activated_arms")
    rings = data.get("average_rings")
    if cmd == "finish_activate_rune":
        if services.mqtt_publisher is None:
            raise ValueError("MQTT 未启动，无法发送事件")
        # 大机关成绩与激活分别提交。补发时由发布器和状态表判断缺少哪一条。
        submitted = services.mqtt_publisher.finish_rune_activation(
            rune_type, team, expected_round, arms, rings, expected_generation=generation,
        )
        return {"submitted_events": submitted}

    if cmd == "set_rune_metrics":
        state.set_rune_metrics(arms, rings, team, expected_round=expected_round, expected_generation=generation)
        return {}
    if type(rune_type) is not int or rune_type not in (SMALL_RUNE, LARGE_RUNE):
        raise ValueError("请指定小能量机关或大能量机关")
    operation = state.activate_rune if cmd == "activate_rune" else state.reset_activate_rune
    operation(rune_type, team, expected_round=expected_round, expected_generation=generation)
    return {}
