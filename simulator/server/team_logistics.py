# SPDX-License-Identifier: MIT
"""模拟服务器按当前机器人的阵营结算后勤。所有状态访问由调用者持锁。"""

from .roster import team_for_robot


def economy_key(robot_id: int) -> str:
    if type(robot_id) is not int or robot_id < 1:
        raise ValueError("缺少有效机器人编号")
    return f"{team_for_robot(robot_id)}_economy"


def pay_locked(state, robot_id: int, coins: int) -> None:
    """扣本方剩余金币。消耗不改变累计获得数。"""
    key = economy_key(robot_id)
    balance = state.global_logistics_status.get(key)
    if type(coins) is not int or coins < 0:
        raise ValueError("本次金币费用无效")
    if type(balance) is not int or balance < coins:
        raise ValueError("本方后勤余额未知或不足")
    state.global_logistics_status[key] = balance - coins


def base_weight(state, robot_id: int) -> tuple[int, int]:
    """规则表 5-19，返回后勤系数的整数分子、分母，结算到最后一步才取整。"""
    maximum = state.BASE_HP_MAX
    health = state.global_unit_status.get(f"{team_for_robot(robot_id)}_base_health")
    if type(health) is not int or not 0 <= health <= maximum:
        raise ValueError("缺少有效的己方基地血量")
    return maximum + health, 2 * maximum
