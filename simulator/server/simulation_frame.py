# SPDX-License-Identifier: MIT
"""演示帧转换，只处理模拟器数据，不改变正式客户端的坐标或生命读数。"""


DEMO_LENGTH_METERS = 28.0
DEMO_WIDTH_METERS = 15.0
DEMO_SUPPORT_SECONDS = 30
OUTPOST_ACTIVE = 1
OUTPOST_STOPPED = 2
OUTPOST_DESTROYED = 3


def copy_status(source: dict) -> dict:
    """保留引擎扩展字段，复制可能被后续帧改写的容器。"""
    status = dict(source)
    status["features"] = dict(status.get("features", {}))
    status["recent_events"] = [dict(event) for event in status.get("recent_events", [])]
    return status


def position(pose: dict) -> dict:
    """演示范围以米计，朝向以度计。仅限制引擎驱动的机器人。"""
    return {
        "x": max(0.0, min(DEMO_LENGTH_METERS, float(pose.get("x", 0.0)))),
        "y": max(0.0, min(DEMO_WIDTH_METERS, float(pose.get("y", 0.0)))),
        "angle": float(pose.get("angle", 0.0)) % 360.0,
    }


def structures(frame: dict, team: str, stopped: bool, max_outpost_hp: int, max_base_hp: int) -> dict:
    """同一帧摧毁优先于停转。停转后恢复血量也不自动旋转。"""
    outpost_hp = max(0, int(frame.get(f"{team}_outpost_health", max_outpost_hp)))
    base_hp = max(0, min(max_base_hp, int(frame.get(f"{team}_base_health", max_base_hp))))
    status = max(0, int(frame.get(f"{team}_outpost_status", OUTPOST_ACTIVE)))
    if outpost_hp == 0:
        status = OUTPOST_DESTROYED
    elif stopped or status == OUTPOST_STOPPED:
        status = OUTPOST_STOPPED
    return {
        f"{team}_outpost_health": outpost_hp,
        f"{team}_outpost_destroyed": outpost_hp == 0,
        f"{team}_outpost_status": status,
        f"{team}_base_health": base_hp,
    }


def outpost_event(event_id: int, param: str, key: str, team: str) -> dict:
    return {
        "id": event_id,
        "param": param,
        "type": "match_simulation",
        "key": key,
        "team": team,
        "target_team": team,
    }
