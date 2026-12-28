# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""一键演示的轨迹与血量曲线。所有阈值只为演示脚本服务，不用于比赛判定。"""

import math
import random
from dataclasses import dataclass

from . import simulation_frame as frame
from .roster import team_for_robot
from .simulation_events import EVENT_PROGRESS


# 动画每方四个单位，状态表索引另由编号查找，与 MQTT 的八列顺序无关。
ROBOT_IDS = (1, 3, 6, 7, 101, 103, 106, 107)
_TEAM_SIZE = len(ROBOT_IDS) // 2
_MARGIN_M = 0.5
_WAVE_PERIOD_SEC = 90.0
_LATERAL_RATE = 0.73
_RECOVERY_FRACTION = 0.05
_STILL_SPEED_MPS = 1e-6


@dataclass(frozen=True)
class PathProfile:
    phase_rad: float
    cycles: float
    x_range_m: float
    y_amplitude_m: float
    lane_m: float


def make_paths(seed: int) -> list[PathProfile]:
    """每次开场按同样的编号顺序采样，独立随机源不受其他模拟器影响。"""
    rng = random.Random(seed)
    return [
        PathProfile(
            phase_rad=rng.uniform(0.0, math.tau),
            cycles=rng.uniform(1.35, 2.2),
            x_range_m=rng.uniform(4.2, 6.4),
            y_amplitude_m=rng.uniform(0.8, 1.8),
            lane_m=2.2 + (index % _TEAM_SIZE) * 3.25,
        )
        for index in range(len(ROBOT_IDS))
    ]


def _heading_degrees(vx_mps: float, vy_mps: float) -> float:
    # P-004 正北为 +Y，顺时针转向 +X。只在显示时翻转蓝方视角。
    if abs(vx_mps) + abs(vy_mps) <= _STILL_SPEED_MPS:
        return 0.0
    yaw_deg = math.degrees(math.atan2(vx_mps, vy_mps))
    return round(yaw_deg, 2) % 360.0


def position(index: int, path: PathProfile, elapsed_sec: float) -> dict:
    """elapsed_sec 使用比赛段秒数。返回场地坐标（米）和朝向（度）。"""
    direction = 1.0 if index < _TEAM_SIZE else -1.0
    rate_rad_sec = math.tau * path.cycles / _WAVE_PERIOD_SEC
    phase_x = elapsed_sec * rate_rad_sec + path.phase_rad
    phase_y = elapsed_sec * rate_rad_sec * _LATERAL_RATE + path.phase_rad * 0.61
    distance_m = 3.8 + (index % _TEAM_SIZE) * 0.9 + path.x_range_m * (0.5 + 0.5 * math.sin(phase_x))
    x_m = distance_m if direction > 0 else frame.DEMO_LENGTH_METERS - distance_m
    y_m = path.lane_m + path.y_amplitude_m * math.sin(phase_y)

    vx_mps = direction * path.x_range_m * 0.5 * rate_rad_sec * math.cos(phase_x)
    vy_mps = path.y_amplitude_m * rate_rad_sec * _LATERAL_RATE * math.cos(phase_y)
    return {
        "x": round(max(_MARGIN_M, min(frame.DEMO_LENGTH_METERS - _MARGIN_M, x_m)), 3),
        "y": round(max(_MARGIN_M, min(frame.DEMO_WIDTH_METERS - _MARGIN_M, y_m)), 3),
        "angle": _heading_degrees(vx_mps, vy_mps),
    }


def robot_health(progress, paths, limits, operator_team) -> list[int]:
    """按各自上限缩放旧曲线。淘汰窗口与同一时间线的重装、步兵事件对齐。"""
    ramp = min(1.0, max(0.0, progress / 0.08))
    health = []
    for index, path in enumerate(paths):
        cycles = 2.0 + (index % 3) * 0.35
        wave = 0.5 + 0.5 * math.sin(math.tau * (progress * cycles) + path.phase_rad)
        damage_fraction = (250 + 20 * (index % _TEAM_SIZE)) / 600 * wave * ramp
        health.append(limits[index] - int(limits[index] * damage_fraction))

    own_blue = operator_team == "blue"
    casualties = (
        (3 if own_blue else 103, EVENT_PROGRESS["own_kill"], 0.38),
        (106 if own_blue else 6, EVENT_PROGRESS["enemy_kill"], 0.66),
    )
    for robot_id, death, recovery in casualties:
        index = ROBOT_IDS.index(robot_id)
        if death <= progress < recovery:
            health[index] = 0
        elif recovery <= progress < recovery + _RECOVERY_FRACTION:
            fraction = (5 + (progress - recovery) / _RECOVERY_FRACTION) / 6
            health[index] = max(1, int(limits[index] * fraction))
    return health


def _base_hp(progress: float, max_hp: int, *, start: float, loss_per_progress: int, max_loss_hp: int) -> int:
    """进度为整段比赛的 0～1 比例。沿用演示损失量，血量上限取本季数值。"""
    loss_hp = int(max(0.0, progress - start) * loss_per_progress)
    return max(0, max_hp - min(max_loss_hp, loss_hp))


def structure_health(progress, own, max_outpost_hp, max_base_hp) -> dict:
    """由操作视角驱动曲线，结果始终按绝对红蓝阵营返回。"""
    enemy = "red" if own == "blue" else "blue"
    outposts = dict.fromkeys(("red", "blue"), max_outpost_hp)
    status = dict.fromkeys(("red", "blue"), frame.OUTPOST_ACTIVE)
    hit = EVENT_PROGRESS["dart_hit"]
    if progress > hit:
        damage = int((progress - hit) * (max_outpost_hp / 0.28))
        outposts[enemy] = max(0, max_outpost_hp - damage)
    if progress >= 0.76:
        outposts[enemy] = 0
        status[enemy] = frame.OUTPOST_DESTROYED
    elif progress >= EVENT_PROGRESS["outpost_stopped"]:
        status[enemy] = frame.OUTPOST_STOPPED

    if progress > 0.70:
        damage = int((progress - 0.70) * max_outpost_hp * (4 / 3))
        outposts[own] = max(int(max_outpost_hp * 0.6), max_outpost_hp - damage)
    # 两条曲线从 82% 和 88% 开始。事件 11 是独立通知，不额外扣血。
    bases = {
        own: _base_hp(progress, max_base_hp, start=0.82, loss_per_progress=9000, max_loss_hp=1600),
        enemy: _base_hp(progress, max_base_hp, start=0.88, loss_per_progress=12000, max_loss_hp=2400),
    }

    return {
        "red_outpost_health": outposts["red"],
        "blue_outpost_health": outposts["blue"],
        "red_outpost_status": status["red"],
        "blue_outpost_status": status["blue"],
        "red_base_health": bases["red"],
        "blue_base_health": bases["blue"],
    }


def robot_rows(indices, positions, health, limits) -> list[dict]:
    """网页行的 index 指向完整状态表，不能使用动画列表下标代替。"""
    return [
        {
            "index": indices[index],
            "robot_id": robot_id,
            "team": team_for_robot(robot_id),
            "x": positions[index]["x"],
            "y": positions[index]["y"],
            "angle": positions[index]["angle"],
            "hp": int(health[index]),
            "max_hp": limits[index],
        }
        for index, robot_id in enumerate(ROBOT_IDS)
    ]
