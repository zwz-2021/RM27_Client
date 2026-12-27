# SPDX-License-Identifier: MIT
# 按 RM26 的模拟复活工具整理。Copyright (c) 2025 Fudan University EGA Team.
"""旧控制台的复活演示。只操作模拟器首个对象，不能作为正式席位授权或业务结果。"""

from __future__ import annotations

import time

from .common_command import CommandType, CommonCommand, RESPAWN_COMMANDS


_FIRST_ROBOT_INDEX = 0
_CONSOLE_RESPAWN_EVENT = 201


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
