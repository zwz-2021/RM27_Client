# SPDX-License-Identifier: MIT
"""模拟场地给出的重装位置条件。控制台独有，不往正式协议添加字段。"""

from .tech_core_motion_state_sample import HEAVY_IDS


# 规则 §5.6.4.2、3、6、7、8。前哨站选项包含对完全控制的确认。
SUPPLY = "supply"
AMMO_POINTS = frozenset(("base", "high_ground", "controlled_outpost", SUPPLY))
FIELD_POINTS = AMMO_POINTS | {"none", "assembly"}


def set_point(state, *, robot_id, generation, point) -> None:
    """按当前席位和表单版本设置已确认的场地条件，过期或未知选项拒绝整次提交。"""
    if type(robot_id) is not int or robot_id not in HEAVY_IDS:
        raise ValueError("请选择红 1 或蓝 101 重装席")
    if not isinstance(point, str) or point not in FIELD_POINTS:
        raise ValueError("请选择已定义的重装场地条件")
    with state.lock:
        if (robot_id != state.current_robot_id or type(generation) is not int
                or generation != state.life_form_generation):
            raise ValueError("局次、机器人或存活状态已变化，请重新选择")
        state.heavy_field_points[robot_id] = point
        state.log("Referee", f"重装 {robot_id} 场地增益点已设置为 {point}")


def exchange_available(robot_id: int, game: dict, robot: dict, point: str | None) -> bool:
    """比赛期间本席已确认的可兑换场地条件。手填 Buff 样本不改变判定。"""
    return (
        robot_id in HEAVY_IDS and robot.get("robot_id") == robot_id
        and game.get("current_stage") == 4 and game.get("current_round", 0) > 0
        and robot.get("connection_state") == 1 and robot.get("field_state") == 0
        and robot.get("alive_state") == 1 and point in AMMO_POINTS
    )
