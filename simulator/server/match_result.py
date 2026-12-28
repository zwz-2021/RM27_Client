# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""模拟器的结算比较。只读传入的局内快照，计分和通知由状态管理器负责。"""


from .roster import team_for_robot


# §2.2.3 胜者 0 是平局，只有非结算阶段才在线上使用占位值 255。
SETTLEMENT_STAGE = 5
PENDING = 255
BASE_DESTROYED = 1
CONTROL_POINTS = 2
ATTACK_DAMAGE = 3
REMAINING_HP = 4
TIED = 5
MANUAL = 7
REASONS = {
    BASE_DESTROYED: "基地被摧毁",
    CONTROL_POINTS: "控制度",
    ATTACK_DAMAGE: "全队总攻击伤害",
    REMAINING_HP: "全队机器人总剩余血量",
    TIED: "平局",
    6: "异常终止",
    MANUAL: "主裁判手动判定胜负",
}

DRAW = 0
RED = 1
BLUE = 2
SCORE_FIELDS = {RED: "red_score", BLUE: "blue_score"}


def _winner(red, blue) -> int:
    if red == blue:
        return DRAW
    return RED if red > blue else BLUE


def from_readings(units: dict, robot_ids) -> tuple[int | None, int | None]:
    """按 RM27 §5.8 返回胜者及结束原因。双方基地同时归零没有先后证据时等待裁判。"""
    red = units["red_base_health"]
    blue = units["blue_base_health"]
    if red == blue == 0:
        return None, None
    if min(red, blue) == 0:
        return _winner(red, blue), BASE_DESTROYED

    # 到时仍存活的基地不按剩余血量比较，依次比较累计控制度和伤害。
    for field, reason in (("total_CP", CONTROL_POINTS), ("total_damage", ATTACK_DAMAGE)):
        winner = _winner(units[f"{field}_red"], units[f"{field}_blue"])
        if winner != DRAW:
            return winner, reason

    # 只按模拟器本局名单汇总。正式客户端接受裁判结果，不自行合成胜者。
    remaining = {"red": 0, "blue": 0}
    for robot_id, hp in zip(robot_ids, units["robot_health"], strict=True):
        remaining[team_for_robot(robot_id)] += hp
    winner = _winner(remaining["red"], remaining["blue"])
    return winner, TIED if winner == DRAW else REMAINING_HP
