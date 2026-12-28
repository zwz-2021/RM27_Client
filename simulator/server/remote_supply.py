# SPDX-License-Identifier: MIT
"""模拟服务器的六秒远程补给。只在状态锁内使用，按原编号结算，换局销毁。"""

import time
from dataclasses import dataclass

from . import ammo_exchange


_DELAY_SECONDS = 6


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


class RemoteSupply:
    def __init__(self):
        self.ammo: dict[int, AmmoDelivery] = {}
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

    def advance(self, state, now_seconds: float) -> None:
        """维护线程及取样前共用。按单调时钟计算，快照次数不影响到账时间。"""
        interval = max(0.0, now_seconds - self._last_tick_seconds)
        self._last_tick_seconds = now_seconds
        if state.game_status["current_stage"] != state.BATTLE_STAGE:
            self.ammo.clear()
            return
        if state.game_status["is_paused"]:
            # 模拟器暂停时冻结本地倒计时。正式客户端完全按实收更新。
            for pending in self.ammo.values():
                pending.due_seconds += interval
            return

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
