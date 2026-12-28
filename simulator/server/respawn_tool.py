# SPDX-License-Identifier: MIT
# 按 RM26 的模拟复活工具整理。Copyright (c) 2025 Fudan University EGA Team.
"""模拟器复活结算。显示和扣款共用当前机器人所属一方的后勤余额。"""

from __future__ import annotations

import time

from .tech_core_motion_state_sample import HEAVY_IDS


_CONSOLE_RESPAWN_EVENT = 201
_DEMO_BATTLE_SECONDS = 420
_DEMO_INITIAL_PROGRESS = 10
_DEMO_SECONDS_PER_PROGRESS = 10
_DEMO_EXTRA_PROGRESS = 20


def economy_key(robot_id) -> str:
    """输入为已核对的机器人编号，避免错误编号回退到红方扣款。"""
    if type(robot_id) is not int or robot_id < 1:
        raise ValueError("缺少有效机器人编号")
    return "blue_economy" if robot_id >= 100 else "red_economy"


def demo_progress(remaining_seconds: int, paid_count: int) -> int:
    """仅供演示计时，正式客户端使用 RobotRespawnStatus 下发的总进度。"""
    elapsed_seconds = _DEMO_BATTLE_SECONDS - remaining_seconds
    try:
        base = _DEMO_INITIAL_PROGRESS + elapsed_seconds / _DEMO_SECONDS_PER_PROGRESS
        return max(1, round(base + _DEMO_EXTRA_PROGRESS * paid_count))
    except (ValueError, OverflowError):
        return _DEMO_INITIAL_PROGRESS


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
    report = state.robot_respawn_statuses.get(robot_id, {})
    price = _price(report, immediate)
    key = economy_key(robot_id)
    balance = state.global_logistics_status.get(key)
    if immediate and (type(balance) is not int or balance < price):
        raise ValueError("当前后勤余额不足或未知")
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
        state.global_logistics_status[key] = balance - price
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
