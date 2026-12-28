# SPDX-License-Identifier: MIT
"""模拟服务器的六秒远程补给。只在状态锁内使用，按原编号结算，换局销毁。"""

import time
from dataclasses import dataclass

from . import ammo_exchange
from .rune_opportunities import BATTLE_DURATION_SECONDS
from .team_logistics import base_weight, pay_locked


_DELAY_SECONDS = 6
_NOMINAL_PERCENT = 60
_FIXED_COINS = 50
_COINS_PER_MINUTE = 20
_SECONDS_PER_MINUTE = 60


@dataclass
class AmmoDelivery:
    rounds: int
    due_seconds: float


def check_remote_locked(state, robot_id: int) -> dict:
    """调用方已核实席位、局次与在场状态。脱战必须明确，倒计时不代替标志。"""
    if state.robot_static_by_id[robot_id].get("alive_state") != 1:
        raise ValueError("远程兑换要求当前机器人存活")
    readings = state.robot_dynamic_by_id[robot_id]
    if readings.get("is_out_of_combat") is not True:
        raise ValueError("未确认当前机器人脱战")
    return readings


def heal_price(remaining_seconds: int) -> int:
    """表 5-7 对时间费用向上取整，与立即复活按整分钟报价不同。"""
    if type(remaining_seconds) is not int or not 0 <= remaining_seconds <= BATTLE_DURATION_SECONDS:
        raise ValueError("比赛剩余时间无效，不能核价")
    elapsed_seconds = BATTLE_DURATION_SECONDS - remaining_seconds
    return _FIXED_COINS + (elapsed_seconds * _COINS_PER_MINUTE + _SECONDS_PER_MINUTE - 1) // _SECONDS_PER_MINUTE


def health_after_heal(state, robot_id: int) -> int:
    """§5.3.1，按生效时上限和基地血量取整到点，再按上限封顶。"""
    static = state.robot_static_by_id[robot_id]
    maximum = static.get("max_health")
    if static.get("alive_state") != 1 or type(maximum) is not int or not 0 < maximum <= state.LEGACY_MAX_HP:
        raise ValueError("本机未存活或血量上限无效")
    index = state.robot_ids.index(robot_id)
    health = state.global_unit_status["robot_health"][index]
    if type(health) is not int or not 0 < health <= maximum:
        raise ValueError("当前血量无效，无法结算远程回血")
    weight, scale = base_weight(state, robot_id)
    divisor = 100 * scale
    gain = (maximum * _NOMINAL_PERCENT * weight + divisor // 2) // divisor
    return min(maximum, health + gain)


class RemoteSupply:
    def __init__(self):
        self.ammo: dict[int, AmmoDelivery] = {}
        self.heal_due_seconds: dict[int, float] = {}
        self._last_tick_seconds = time.monotonic()

    def order_ammo(self, state, robot_id: int, rounds: int) -> None:
        """表 5-7、5-9。按 P-006 的实际发数确定口径，受理时扣款和占用该队额度。"""
        readings = check_remote_locked(state, robot_id)
        if readings.get("can_remote_ammo") is not True:
            raise ValueError("当前机器人未获远程补弹许可")
        if robot_id in self.ammo:
            raise ValueError("当前机器人已有远程补弹待到账")
        rule = ammo_exchange.REMOTE_RULES.get(rounds)
        if rule is None:
            raise ValueError("远程补弹发数不符合约定")
        ammo_exchange.check_delivery(state, robot_id, rounds)
        state.ammo_ledger.charge(state, robot_id, rule, rounds, ammo_exchange.REMOTE_COINS)
        self.ammo[robot_id] = AmmoDelivery(rounds, time.monotonic() + _DELAY_SECONDS)
        state.log("Referee", f"重装 {robot_id} 远程兑换 {rule.calibre_mm} mm，{rounds} 发等待到账")

    def order_heal(self, state, robot_id: int, percent: int) -> None:
        readings = check_remote_locked(state, robot_id)
        if readings.get("can_remote_heal") is not True:
            raise ValueError("当前机器人未获远程回血许可")
        if percent != _NOMINAL_PERCENT:
            raise ValueError("模拟结算仅支持规则 §5.3.1 的 60% 基准")
        if robot_id in self.heal_due_seconds:
            raise ValueError("当前机器人已有远程回血待生效")
        coins = heal_price(state.game_status.get("stage_countdown_sec"))
        health_after_heal(state, robot_id)  # 扣费前先排除无效模拟读数，不锁定预计血量。
        pay_locked(state, robot_id, coins)
        self.heal_due_seconds[robot_id] = time.monotonic() + _DELAY_SECONDS
        state.log("Referee", f"重装 {robot_id} 远程回血已扣 {coins} 金币，等待生效")

    def cancel_heal_on_death(self, state, robot_id: int) -> None:
        if self.heal_due_seconds.pop(robot_id, None) is not None:
            state.log("Referee", f"重装 {robot_id} 等待期战亡，远程回血失效，不退金币")

    def _apply_heals(self, state, now_seconds: float) -> None:
        for robot_id, due_seconds in list(self.heal_due_seconds.items()):
            if now_seconds < due_seconds:
                continue
            del self.heal_due_seconds[robot_id]
            try:
                after = health_after_heal(state, robot_id)
            except ValueError as error:
                state.log("Referee", f"重装 {robot_id} 回血未写入。{error}", "error")
                continue
            state.global_unit_status["robot_health"][state.robot_ids.index(robot_id)] = after
            state.robot_dynamic_by_id[robot_id]["current_health"] = after
            state.log("Referee", f"重装 {robot_id} 远程回血生效，当前 {after} 点")

    def advance(self, state, now_seconds: float) -> None:
        """维护线程及取样前共用。按单调时钟计算，快照次数不影响到账时间。"""
        interval = max(0.0, now_seconds - self._last_tick_seconds)
        self._last_tick_seconds = now_seconds
        if state.game_status["current_stage"] != state.BATTLE_STAGE:
            self.ammo.clear()
            self.heal_due_seconds.clear()
            return
        if state.game_status["is_paused"]:
            # 模拟器暂停时冻结本地倒计时。正式客户端完全按实收更新。
            for robot_id in self.heal_due_seconds:
                self.heal_due_seconds[robot_id] += interval
            for pending in self.ammo.values():
                pending.due_seconds += interval
            return

        self._apply_heals(state, now_seconds)
        self._apply_ammo(state, now_seconds)

    def _apply_ammo(self, state, now_seconds: float) -> None:
        for robot_id, pending in list(self.ammo.items()):
            if now_seconds < pending.due_seconds:
                continue
            del self.ammo[robot_id]
            # §5.4.2 没有回血的战亡失效条款。仅核对到账前手动改过的数值是否仍可表示。
            try:
                ammo_exchange.check_delivery(state, robot_id, pending.rounds)
            except ValueError as error:
                state.log("Referee", f"重装 {robot_id} 补弹未写入，请核对模拟读数及账目。{error}", "error")
                continue
            ammo_exchange.deliver(state, robot_id, pending.rounds)
            state.log("Referee", f"重装 {robot_id} 远程补弹到账 {pending.rounds} 发")
