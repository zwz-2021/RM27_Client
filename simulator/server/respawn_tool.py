# SPDX-License-Identifier: MIT
# 按 RM26 的模拟复活工具整理。Copyright (c) 2025 Fudan University EGA Team.
"""旧控制台的复活演示。只操作模拟器首个对象，不能作为正式席位授权或业务结果。"""

from __future__ import annotations

import time

from .common_command import CommandType, CommonCommand, RESPAWN_COMMANDS


_FIRST_ROBOT_INDEX = 0
_CONSOLE_RESPAWN_EVENT = 201
_DEMO_BATTLE_SECONDS = 420
_DEMO_INITIAL_PROGRESS = 10
_DEMO_SECONDS_PER_PROGRESS = 10
_DEMO_EXTRA_PROGRESS = 20
_DEMO_PROTECTION_SECONDS = 3.0


def economy_key(robot_id) -> str:
    """旧工具按机器人编号选择阵营。编号无效时沿用旧工具的红方回退。"""
    try:
        return "blue_economy" if int(robot_id) >= 100 else "red_economy"
    except (TypeError, ValueError, OverflowError):
        return "red_economy"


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


def exchange_locked(state, index: int) -> bool:
    """持锁执行旧工具的立即复活，index 是工具数组下标，不能当成线上机器人编号。"""
    if not 0 <= index < len(state.robot_ids):
        return False
    robot_id = state.robot_ids[index]
    info = state.respawn_info.get(robot_id)
    if not info or not (info.get("is_pending") or info.get("is_dead")):
        return False

    # 保留旧工具从比赛表扣款的兼容行为。正式业务必须依据当前席位的后勤反馈。
    cost = int(info.get("gold_cost", state._default_respawn_gold_cost))
    key = economy_key(robot_id)
    balance = int(state.game_status.get(key, 0))
    if balance < cost:
        state.log("Referee", f"Robot {robot_id} coin respawn FAILED: need {cost} gold, have {balance}")
        return False
    state.game_status[key] = balance - cost
    state.log("Referee", f"Robot {robot_id} coin respawn: deducted {cost} gold, remaining {balance - cost}")

    info["immediate_exchange_count"] = int(info.get("immediate_exchange_count", 0)) + 1
    info["last_immediate_ts"] = time.time()
    units = state.global_unit_status
    units["robot_health"][index] = units["robot_max_hp"][index]
    info.update(
        is_dead=False,
        is_pending=False,
        current_progress=info.get("total_progress", 0),
        notified_complete=False,
        can_free=False,
        can_pay=False,
    )
    info.setdefault("invulnerable_until", time.time() + _DEMO_PROTECTION_SECONDS)
    state.event_queue.append(progress_event(robot_id, index, pending=False, immediate=True))
    return True


def _confirm_locked(state, *, console: bool) -> bool:
    """持有状态锁后一次提交血量、读条及事件。保留两种旧工具的通知字段。"""
    index = _FIRST_ROBOT_INDEX
    if not state.robot_ids:
        return False
    robot_id = state.robot_ids[index]
    info = state.respawn_info.get(robot_id)
    if not info or not info.get("is_pending"):
        return False
    current = int(info.get("current_progress", 0))
    total = int(info.get("total_progress", 0))
    # 旧网页按完成度比较，MQTT 工具还要求正的读条总量。均不用于客户端资格判断。
    if current < total or (not console and total <= 0):
        return False

    units = state.global_unit_status
    limits = units.get("robot_max_hp", [])
    maximum = limits[index] if limits else state._default_robot_max_hp
    # 原工具按血量上限的 10% 四舍五入。
    units["robot_health"][index] = (maximum + 5) // 10
    info.update(is_dead=False, is_pending=False, current_progress=total)
    event = {
        "type": "robot_respawn_status",
        "robot_id": robot_id,
        "robot_index": index,
        "is_pending": False,
    }
    if console:
        event["id"] = _CONSOLE_RESPAWN_EVENT
    else:
        info.update(can_free=False, notified_complete=False)
        event.update(
            is_dead=False,
            current_progress=total,
            total_progress=total,
            timestamp=int(time.time() * 1000),
        )
    state.event_queue.append(event)
    return True


def apply_respawn_tool(state, command: CommonCommand, *, console: bool) -> bool | None:
    """输入为校验后的请求。非复活指令返回 None，复活请求返回模拟状态是否已更新。"""
    if command.cmd_type not in RESPAWN_COMMANDS:
        return None
    # P-006 的零值不含机器人编号。旧工具固定选择首项，不按发数、百分比或当前席位索引。
    if command.cmd_type == CommandType.IMMEDIATE_RESPAWN:
        # 付费方法内部加锁，不能重复持有同一把锁。
        return bool(state.robot_ids and state.exchange_immediate_respawn(_FIRST_ROBOT_INDEX))
    with state.lock:
        return _confirm_locked(state, console=console)
