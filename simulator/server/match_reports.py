# SPDX-License-Identifier: MIT
"""比赛快照转 RM27 全局报文。网络提交与回执由 MQTTPublisher 负责。"""

from ..protocol import rm27_base_pb2 as pb
from .match_result import PENDING as UNSETTLED, SETTLEMENT_STAGE


UNIT_ROSTER = (1, 3, 4, 7)
BLUE_ID_OFFSET = 100


def game_status(status: dict) -> pb.GameStatus:
    """§2.2.3 倒计时和已过时间均为秒。比分不用于推算胜负。"""
    report = pb.GameStatus()
    report.current_round = status.get("current_round", 1)
    report.total_rounds = status.get("total_rounds", 2)
    report.red_score = status.get("red_score", 0)
    report.blue_score = status.get("blue_score", 0)
    report.current_stage = status.get("current_stage", 0)
    report.stage_countdown_sec = status.get("stage_countdown_sec", 0)
    report.stage_elapsed_sec = status.get("stage_elapsed_sec", 0)
    report.is_paused = bool(status.get("is_paused", False))

    if report.current_stage != SETTLEMENT_STAGE:
        report.game_result = UNSETTLED
        report.end_reason = UNSETTLED
        return report

    # 结算时未提供和显式平局不同，两项结果独立保留。
    winner = int(status.get("game_result", UNSETTLED))
    if winner in (0, 1, 2):
        report.game_result = winner
    reason = int(status.get("end_reason", UNSETTLED))
    if reason != UNSETTLED:
        report.end_reason = reason
    return report


def unit_robot_ids(team: str) -> list[int]:
    """§2.2.4 和 P-002 规定单方四个位置的顺序。"""
    offset = BLUE_ID_OFFSET if str(team).strip().lower() == "blue" else 0
    return [role + offset for role in UNIT_ROSTER]


def robot_values(status: dict, robot_ids, default_hp: int) -> tuple[dict, dict]:
    """按快照的实际名单索引，不能把数组下标当作机器人编号。"""
    health = list(status.get("robot_health", []))
    bullets = list(status.get("robot_bullets", []))
    health_by_id = {}
    bullets_by_id = {}
    for index, raw_id in enumerate(robot_ids):
        try:
            robot_id = int(raw_id)
        except (TypeError, ValueError, OverflowError):
            continue
        health_by_id[robot_id] = int(health[index]) if index < len(health) else default_hp
        if index < len(bullets) and bullets[index] is not None:
            bullets_by_id[robot_id] = int(bullets[index])
    return health_by_id, bullets_by_id


def _base_fields(report, status, ally, enemy):
    for team, prefix in ((ally, ""), (enemy, "enemy_")):
        base_status = status.get(f"{team}_base_status")
        if base_status is not None:
            setattr(report, prefix + "base_status", base_status)
        # §2.2.4 的 shield 字段表示基地阵地控制，不取旧版护盾值。
        control = status.get(f"{team}_base_control")
        if control is not None:
            setattr(report, prefix + "base_shield", control)


def _outpost_fields(report, status, ally, enemy):
    # 前哨站按红蓝固定，控制状态以当前席位为准，不能套用事件 5 和 6 的参数。
    codes = {
        f"{ally}_full": 1,
        f"{ally}_temporary": 2,
        f"{enemy}_temporary": 3,
        f"{enemy}_full": 4,
    }
    for team, prefix in (("red", "outpost_R_"), ("blue", "outpost_B_")):
        health = status.get(f"{team}_outpost_health")
        if health is not None:
            setattr(report, prefix + "health", health)
        control = status.get(f"{team}_outpost_control")
        if isinstance(control, str) and control in codes:
            setattr(report, prefix + "status", codes[control])


def _team_totals(report, status, logistics, ally, enemy):
    # 面板填写的累计总伤害独立于超时判定用的攻击统计。
    for side, team in (("ally", ally), ("enemy", enemy)):
        damage = logistics.get(f"{team}_total_damage")
        if damage is not None:
            setattr(report, f"total_damage_{side}", damage)
        control = status.get(f"total_CP_{team}")
        if control is not None:
            setattr(report, f"total_CP_{side}", control)


def global_units(state: dict, ally: str, health: dict, bullets: dict) -> pb.GlobalUnitStatus:
    """基地按己敌，前哨按红蓝。血量先己后敌，累计发弹量只列己方。"""
    status = state.get("globalUnitStatus", {})
    enemy = "red" if ally == "blue" else "blue"
    report = pb.GlobalUnitStatus()
    report.base_health = int(status[f"{ally}_base_health"])
    report.enemy_base_health = int(status[f"{enemy}_base_health"])
    _base_fields(report, status, ally, enemy)
    _outpost_fields(report, status, ally, enemy)
    _team_totals(report, status, state.get("globalLogisticsStatus", {}), ally, enemy)
    allies = unit_robot_ids(ally)
    report.robot_health.extend(health[robot_id] for robot_id in allies + unit_robot_ids(enemy))
    # P-002 用四项位置表达己方名单。缺项时整列留空，不能错位或把缺失补成零。
    if all(robot_id in bullets for robot_id in allies):
        report.robot_bullets.extend(bullets[robot_id] for robot_id in allies)
    return report


def global_logistics(status: dict, team: str) -> pb.GlobalLogisticsStatus:
    """仅发送当前席位所属一方的经济与科技数据。"""
    report = pb.GlobalLogisticsStatus()
    # §2.2.5 四项均可独立省略。显式零要保留，当前余额不能代替累计金币。
    for field in ("remaining_economy", "total_economy_obtained", "tech_level", "encryption_level"):
        key = "economy" if field == "remaining_economy" else field
        value = status.get(f"{team}_{key}")
        if value is not None:
            setattr(report, field, int(value))
    return report
