# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""模拟器的结算比较。只读传入的局内快照，计分和通知由状态管理器负责。"""


DRAW = 0
RED = 1
BLUE = 2
SCORE_FIELDS = {RED: "red_score", BLUE: "blue_score"}


def _winner(red, blue) -> int:
    if red == blue:
        return DRAW
    return RED if red > blue else BLUE


def _outpost(units: dict, team: str):
    hp = int(units.get(f"{team}_outpost_health", units.get("outpost_health", 0)))
    destroyed = bool(units.get(f"{team}_outpost_destroyed", hp <= 0))
    return not destroyed, 0 if destroyed else hp


def console_winner(units: dict) -> int:
    """保留 RM26 工具的基地、前哨、伤害、六个血量槽比较顺序。仅供旧结算队列。"""
    base = units.get("base_health", 0)
    result = _winner(int(units.get("red_base_health", base)), int(units.get("blue_base_health", base)))
    if result != DRAW:
        return result
    result = _winner(_outpost(units, "red"), _outpost(units, "blue"))
    if result != DRAW:
        return result
    result = _winner(int(units.get("total_damage_red", 0)), int(units.get("total_damage_blue", 0)))
    if result != DRAW:
        return result
    health = list(units.get("robot_health", []))
    split = 3 if len(health) >= 6 else len(health) // 2
    return _winner(sum(health[:split]), sum(health[split:6]))
