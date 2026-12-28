# SPDX-License-Identifier: MIT
"""模拟服务器的发弹量账目。调用者持有当前局状态锁，所有数量均以发为单位。"""

from dataclasses import dataclass

from . import heavy_field
from .common_command import (
    CommandType, CommonCommand, EXCHANGE_STEP_17MM, REMOTE_ROUNDS_17MM, REMOTE_ROUNDS_42MM,
)
from .respawn_tool import economy_key
from .roster import team_for_robot


@dataclass(frozen=True)
class ExchangeRule:
    calibre_mm: int
    step: int
    team_cap: int


# 表 5-7、5-8。全队已兑换数只记录实际受理的金币兑换，手调、补给和发射不改变额度。
ORDINARY_RULES = {
    CommandType.EXCHANGE_17MM: ExchangeRule(17, EXCHANGE_STEP_17MM, 1000),
    CommandType.EXCHANGE_42MM: ExchangeRule(42, 1, 100),
}
REMOTE_RULES = {
    REMOTE_ROUNDS_17MM: ORDINARY_RULES[CommandType.EXCHANGE_17MM],
    REMOTE_ROUNDS_42MM: ORDINARY_RULES[CommandType.EXCHANGE_42MM],
}
REMOTE_COINS = 150
_COINS_PER_STEP = 10
_MAX_ROUNDS = (1 << 32) - 1
_MAX_TEAM_READING = (1 << 31) - 1


class AmmoLedger:
    """仅在换局或重置时清空，换席、复活和重连均保留两队各口径记录。"""

    def __init__(self):
        self.purchased: dict[tuple[str, int], int] = {}

    def remaining(self, robot_id: int, rule: ExchangeRule) -> int:
        key = (team_for_robot(robot_id), rule.calibre_mm)
        return rule.team_cap - self.purchased.get(key, 0)

    def snapshot(self, robot_id: int) -> dict[str, int]:
        return {str(rule.calibre_mm): self.remaining(robot_id, rule) for rule in ORDINARY_RULES.values()}

    def charge(self, state, robot_id: int, rule: ExchangeRule, rounds: int, coins: int) -> None:
        if rounds > self.remaining(robot_id, rule):
            raise ValueError("兑换将超过本局全队该口径上限")
        wallet = economy_key(robot_id)
        balance = state.global_logistics_status.get(wallet)
        if type(balance) is not int or balance < coins:
            raise ValueError("本方后勤余额未知或不足")
        key = (team_for_robot(robot_id), rule.calibre_mm)
        self.purchased[key] = self.purchased.get(key, 0) + rounds
        state.global_logistics_status[wallet] = balance - coins


def check_delivery(state, robot_id: int, rounds: int) -> None:
    """P-002 的己方列表是 int32，动态剩余量是 uint32，各自检查，不能互相覆盖。"""
    remaining = state.robot_dynamic_by_id[robot_id].get("remaining_ammo")
    if type(remaining) is not int or not 0 <= remaining <= _MAX_ROUNDS - rounds:
        raise ValueError("单机允许发弹量未知或到账后越界")
    index = state.robot_ids.index(robot_id)
    reading = state.global_unit_status["robot_bullets"][index]
    if type(reading) is not int or not -_MAX_TEAM_READING - 1 <= reading <= _MAX_TEAM_READING - rounds:
        raise ValueError("己方列表读数无效或到账后越界")


def deliver(state, robot_id: int, rounds: int) -> None:
    """同一把锁内已核对可表示范围。两组读数各自在原值上增加本次实际到账发数。"""
    index = state.robot_ids.index(robot_id)
    state.global_unit_status["robot_bullets"][index] += rounds
    state.robot_dynamic_by_id[robot_id]["remaining_ammo"] += rounds


def exchange_locked(state, robot_id: int, command: CommonCommand) -> None:
    """只处理已通过 P-006 步长校验的普通兑换。扣款前完成全部校验。"""
    if robot_id in state.remote_supply.ammo:
        raise ValueError("该机器人还有待到账的远程补弹")
    point = state.heavy_field_points.get(robot_id)
    if not heavy_field.exchange_available(robot_id, state.game_status, state.robot_static_status, point):
        raise ValueError("当前重装未激活可兑换的场地增益点")
    rule = ORDINARY_RULES[command.cmd_type]
    rounds = command.param
    coins = rounds // rule.step * _COINS_PER_STEP
    check_delivery(state, robot_id, rounds)
    state.ammo_ledger.charge(state, robot_id, rule, rounds, coins)
    deliver(state, robot_id, rounds)
    state.log("Referee", f"重装 {robot_id} 兑换 {rule.calibre_mm} mm 允许发弹量 {rounds} 发，支付 {coins} 金币")
