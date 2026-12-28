# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""一键演示的固定事件脚本。归属以开场操作方为准，正式客户端不使用此脚本。"""

from typing import NamedTuple


class DemoRobots(NamedTuple):
    heavy: int
    infantry: int
    aerial: int


_ROBOTS = {
    "red": DemoRobots(1, 3, 6),
    "blue": DemoRobots(101, 103, 106),
}

# 键、比赛段相对进度、协议事件编号、原始参数、说明。None 只供面板显示。
EVENT_TIMELINE = (
    ("rune_activated", 0.12, 4, "1", "己方激活小能量机关"),
    ("air_support", 0.22, None, "", "对方空中支援入场"),
    ("own_kill", 0.34, 1, "", "己方重装淘汰对方步兵"),
    ("dart_hit", 0.48, 9, 1, "己方飞镖命中对方前哨站"),
    ("enemy_kill", 0.62, 1, "", "己方空中机器人阵亡"),
    ("outpost_stopped", 0.68, 12, "", "对方前哨站停转"),
    ("base_under_attack", 0.84, 11, "", "己方基地遭到攻击"),
    ("armor_deployed", 0.92, 13, "", "对方基地护甲展开"),
)
EVENT_PROGRESS = {key: threshold for key, threshold, *_ in EVENT_TIMELINE}


def team_label(team: str) -> str:
    return "蓝方" if team == "blue" else "红方"


def resolve_event(own_team, *, key, event_id, param, label) -> dict:
    """把相对阵营换成网页字段和事件参数。淘汰事件先填被淘汰编号，再填淘汰方。"""
    enemy_team = "red" if own_team == "blue" else "blue"
    own = _ROBOTS[own_team]
    enemy = _ROBOTS[enemy_team]
    team = ""
    target_team = ""
    target_id = None
    if key in ("rune_activated", "base_under_attack"):
        team = own_team
    elif key in ("air_support", "outpost_stopped", "armor_deployed"):
        team = enemy_team
    elif key == "own_kill":
        team, target_team = own_team, enemy_team
        param = f"{enemy.infantry},{own.heavy}"
    elif key == "enemy_kill":
        team, target_team = enemy_team, own_team
        param = f"{own.aerial},{enemy.infantry}"
        label = "己方空中系统被对方步兵淘汰"
    elif key == "dart_hit":
        team, target_team = own_team, enemy_team
        # 事件 9 使用命中方和目标类型，不使用机器人编号。
        hit_side = 2 if own_team == "blue" else 1
        target_id = param
        param = f"{hit_side},{target_id}"

    event = {
        "event_id": event_id,
        "param": str(param),
        "label": str(label).replace("己方", team_label(own_team)).replace("对方", team_label(enemy_team)),
        "team": team,
        "target_team": target_team or team,
    }
    if target_id is not None:
        event["target_id"] = target_id
    return event
