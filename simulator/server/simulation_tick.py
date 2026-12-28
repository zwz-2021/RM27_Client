# SPDX-License-Identifier: MIT
"""模拟器每秒维护的演示数值，不用于判定 RM27 正式设备状态。"""


PERIOD_SECONDS = 1
JOIN_TIMEOUT_SECONDS = 2
DEMO_COOLING_PER_SECOND = 30
DEMO_HEAT_LIMIT = 240
DEMO_POWER_LIMIT_WATTS = 120.0
DEMO_SPEED_LIMIT_MPS = {1: 12.0, 2: 30.0}
DEMO_DEFAULT_SPEED_MPS = 25.0


def first_over_limit(values, flags, index: int, limit: float):
    """射速或功率仅在越过上限时通知。返回本次超限读数，未触发返回 None。"""
    value = float(values[index]) if index < len(values) else 0.0
    previous = bool(flags[index]) if index < len(flags) else False
    exceeded = value > limit
    if index < len(flags):
        flags[index] = exceeded
    return value if exceeded and not previous else None


def finish_respawn_bar(info: dict, elapsed_seconds: int, per_second: int = 1) -> bool:
    """按经过的整秒推进。首次完成返回 True，实际复活仍等待确认指令。"""
    if not info.get("is_pending"):
        return False
    info["current_progress"] += elapsed_seconds * per_second
    if info["current_progress"] < info.get("total_progress", 0):
        return False
    info["current_progress"] = info.get("total_progress", info["current_progress"])
    info["can_free"] = True
    return not info.get("notified_complete", False)
