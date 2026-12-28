# SPDX-License-Identifier: MIT
# 按 RM26 的模拟复活工具整理。Copyright (c) 2025 Fudan University EGA Team.
"""模拟器复活结算。显示和扣款共用当前机器人所属一方的后勤余额。"""

from __future__ import annotations

import time

from .heavy_field import SUPPLY
from .roster import team_for_robot
from .rune_opportunities import BATTLE_DURATION_SECONDS
from .team_logistics import base_weight, economy_key, pay_locked
from .tech_core_motion_state_sample import HEAVY_IDS


_CONSOLE_RESPAWN_EVENT = 201
_INITIAL_PROGRESS = 10
_SECONDS_PER_PROGRESS = 10
_EXTRA_PROGRESS = 20
_BASE_ACCELERATION_HEALTH = 4000
_ACCELERATED_PROGRESS = 4
_HEAVY_LEVELS = (1, 5, 7, 10)
_COINS_PER_MINUTE = 80
_COINS_PER_LEVEL = 20
_SECONDS_PER_MINUTE = 60


def demo_progress(remaining_seconds: int, paid_count: int) -> int:
    """规则 §5.3.2 的基础值。用整数四舍五入，避免偶数舍入。"""
    elapsed_seconds = BATTLE_DURATION_SECONDS - remaining_seconds
    rounded = (elapsed_seconds + _SECONDS_PER_PROGRESS // 2) // _SECONDS_PER_PROGRESS
    return max(1, _INITIAL_PROGRESS + rounded + _EXTRA_PROGRESS * paid_count)


def heavy_progress(state, robot_id: int, remaining_seconds: int, paid_count: int) -> int:
    """表 5-19 的 x 为基础读条。战亡时按本方基地折算总量，之后只更新速度。"""
    if not 0 <= remaining_seconds <= BATTLE_DURATION_SECONDS:
        raise ValueError("比赛剩余时间无效，无法计算重装复活进度")
    base = demo_progress(remaining_seconds, paid_count)
    weight, scale = base_weight(state, robot_id)
    # 总量用 x / λ，增长速度另见 §5.3.2。模拟器按读条规则将点数四舍五入。
    return (base * scale + weight // 2) // weight


def _current_price(remaining_seconds: int, level: int) -> int | None:
    """表 5-7 按当前已过分钟向上取整，异常的演示倒计时或等级不能用于报价。"""
    if not 0 <= remaining_seconds <= BATTLE_DURATION_SECONDS or level not in _HEAVY_LEVELS:
        return None
    elapsed_seconds = BATTLE_DURATION_SECONDS - remaining_seconds
    minutes = (elapsed_seconds + _SECONDS_PER_MINUTE - 1) // _SECONDS_PER_MINUTE
    return minutes * _COINS_PER_MINUTE + level * _COINS_PER_LEVEL


def refresh_locked(state, robot_id: int) -> None:
    """只更新自动读条，表单整组保存后由手填样本接管。"""
    info = state.respawn_info[robot_id]
    index = state.robot_ids.index(robot_id)
    price = _current_price(
        state.game_status["stage_countdown_sec"], state.global_unit_status["robot_level"][index]
    )
    free = info["current_progress"] >= info["total_progress"]
    paid = not free and price is not None and state.can_pay_for_respawn(robot_id, price)
    info.update(can_free=free, can_pay=paid, gold_cost=price)
    report = {
        "is_pending_respawn": True,
        "total_respawn_progress": info["total_progress"],
        "current_respawn_progress": info["current_progress"],
        "can_free_respawn": free,
        "can_pay_for_respawn": paid,
    }
    if price is not None:
        report["gold_cost_for_respawn"] = price
    state.robot_respawn_statuses[robot_id] = report


def mark_heavy_dead_locked(state, robot_id: int, index: int) -> None:
    """按真实编号更新战亡读数。缺少缓冲能量上限时保留未知。"""
    static = state.robot_static_by_id[robot_id]
    dynamic = state.robot_dynamic_by_id[robot_id]
    static["alive_state"] = 2
    state.dead_fixture_robots.add(robot_id)
    if robot_id == state.current_robot_id:
        state.life_form_generation += 1
    state.global_unit_status["robot_heat"][index] = 0.0
    dynamic.update(current_health=0, current_heat=0.0)
    if "max_buffer_energy" in static:
        dynamic["current_buffer_energy"] = static["max_buffer_energy"]
    else:
        dynamic.pop("current_buffer_energy", None)
    state.robot_respawn_statuses.pop(robot_id, None)


def begin_progress_locked(state, robot_id: int) -> None:
    """只对已算出总量的重装开始计时。"""
    # 从本次战亡而非全局计时线程的上个整秒开始算。
    state.respawn_ticks[robot_id] = time.monotonic()
    refresh_locked(state, robot_id)


def progress_per_second(state, robot_id: int) -> int:
    """§5.3.2 两种加速条件不叠加。补给区由模拟场地明确提供，不从坐标猜测。"""
    base_health = state.global_unit_status[f"{team_for_robot(robot_id)}_base_health"]
    if base_health < _BASE_ACCELERATION_HEALTH or state.heavy_field_points.get(robot_id) == SUPPLY:
        return _ACCELERATED_PROGRESS
    return 1


def progress_event(robot_id: int, index, *, pending: bool, immediate=False) -> dict:
    event = {
        "id": _CONSOLE_RESPAWN_EVENT,
        "robot_id": robot_id,
        "robot_index": index,
        "is_pending": pending,
        "type": "robot_respawn_status",
    }
    if immediate:
        event["immediate"] = True
    return event


def _price(report: dict, immediate: bool) -> int:
    """与客户端统一按 §2.2.9 的当前实收状态判读，不按等级或本机时钟代填报价。"""
    if report.get("is_pending_respawn") is not True:
        raise ValueError("当前未处于待复活状态")
    total = report.get("total_respawn_progress")
    progress = report.get("current_respawn_progress")
    if type(total) is not int or total <= 0 or type(progress) is not int or progress < 0:
        raise ValueError("当前复活读条不完整")
    if not immediate:
        if progress < total or report.get("can_free_respawn") is not True:
            raise ValueError("免费复活尚未读满或未获许可")
        return 0
    if progress >= total or report.get("can_pay_for_respawn") is not True:
        raise ValueError("立即复活时段已结束或未获许可")
    cost = report.get("gold_cost_for_respawn")
    if type(cost) is not int or cost < 0:
        raise ValueError("未提供有效的立即复活费用")
    return cost


def respawn_locked(state, robot_id: int, *, immediate: bool) -> None:
    """持状态锁调用。所有条件核实后一次性更新静态、动态、全局、后勤与读条。"""
    if robot_id not in HEAVY_IDS or state.robot_static_status.get("alive_state") != 2:
        raise ValueError("当前重装席未战亡")
    if not state.robot_respawn_publishing:
        raise ValueError("当前已停发复活同步")
    if robot_id in state.respawn_ticks:
        # 正处于分钟边界时，先重新核对价格，避免按未下发给操作手的新价格扣费。
        previous = state.robot_respawn_statuses.get(robot_id)
        refresh_locked(state, robot_id)
        if immediate and previous != state.robot_respawn_statuses[robot_id]:
            raise ValueError("立即复活条件已变化，请等待同步后重新确认")
    report = state.robot_respawn_statuses.get(robot_id, {})
    price = _price(report, immediate)
    limit = state.robot_static_status.get("max_health")
    if type(limit) is not int or not 0 < limit <= state.LEGACY_MAX_HP:
        raise ValueError("当前血量上限缺失或超出模拟器血量表范围")

    index = state.robot_ids.index(robot_id)
    info = state.respawn_info[robot_id]
    units = state.global_unit_status
    total = report["total_respawn_progress"]
    # 规则 §5.3.2，免费按上限 10% 四舍五入，立即复活为满血，不变更等级和经验。
    health = limit if immediate else (limit + 5) // 10
    if immediate:
        pay_locked(state, robot_id, price)
        info["immediate_exchange_count"] += 1
        info["last_immediate_ts"] = time.time()
    units["robot_health"][index] = health
    units["robot_heat"][index] = 0.0
    state.robot_dynamic_status.update(current_health=health, current_heat=0.0)
    state.robot_static_status["alive_state"] = 1
    state._reset_life_fixtures_locked(robot_id)
    state.robot_respawn_statuses[robot_id] = {"is_pending_respawn": False}
    info.update(
        is_dead=False, is_pending=False, notified_complete=False,
        current_progress=total, total_progress=total, can_free=False, can_pay=False,
    )
    state.event_queue.append(progress_event(robot_id, index, pending=False, immediate=immediate))
    state.log("Referee", f"机器人 {robot_id} 复活，血量 {health}，支付 {price} 金币")
