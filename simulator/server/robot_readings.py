# SPDX-License-Identifier: MIT
"""机器人读数的表单边界。缺键保留原值，显式 null 清除可选项，0 是有效值。"""

import math
import re
import struct


UINT32_MAX = (1 << 32) - 1
DYNAMIC_COLUMNS = {
    "current_health": "robot_health",
    "current_heat": "robot_heat",
    "last_projectile_fire_rate": "robot_fire_rate",
}
DYNAMIC_INTEGERS = {
    "current_health": "当前血量",
    "current_buffer_energy": "当前缓冲能量（J）",
    "current_experience": "当前经验值",
    "experience_for_upgrade": "距下级仍需经验",
    "total_projectiles_fired": "累计已发弹量",
    "remaining_ammo": "剩余允许发弹量",
    "out_of_combat_countdown": "脱战倒计时（秒）",
}
DYNAMIC_FLAGS = {
    "is_out_of_combat": "脱战状态",
    "can_remote_heal": "远程回血许可",
    "can_remote_ammo": "远程补弹许可",
}
STATIC_DEFAULTS = {
    "connection_state": 1,
    "field_state": 0,
    "alive_state": 1,
    "performance_system_shooter": 1,
    "performance_system_chassis": 1,
    "level": 1,
}
STATIC_LIMITS = {
    "max_health": "血量上限",
    "max_heat": "热量上限",
    "max_power": "最大功率（W）",
    "max_buffer_energy": "最大缓冲能量（J）",
    "max_chassis_energy": "最大底盘能量",
}


def checked_uint(value, name, maximum=UINT32_MAX) -> int:
    try:
        integer = int(value)
    except (TypeError, ValueError, OverflowError) as error:
        raise ValueError(f"{name} 必须是协议范围内的整数") from error
    if isinstance(value, str):
        valid = value.isascii() and value.isdecimal()
    else:
        valid = not isinstance(value, bool) and integer == value
    if not valid or not 0 <= integer <= maximum:
        raise ValueError(f"{name} 必须是 0～{maximum} 的整数")
    return integer


def checked_float32(value, label) -> float:
    """按线上精度保存。非零输入舍入到零时拒绝，避免把下溢当作显式零。"""
    error = f"{label}必须是可用 float32 表示的有限非负数"
    if isinstance(value, str):
        match = re.fullmatch(r"([0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", value)
        if not match:
            raise ValueError(error)
        nonzero = any(digit in "123456789" for digit in match[1])
    elif type(value) in (int, float):
        nonzero = value != 0
    else:
        raise ValueError(error)
    try:
        sample, = struct.unpack("<f", struct.pack("<f", float(value)))
    except (ValueError, OverflowError, struct.error) as exc:
        raise ValueError(error) from exc
    if not math.isfinite(sample) or sample < 0 or (nonzero and sample == 0):
        raise ValueError(error)
    return sample


def optional_integers(source: dict, fields: dict) -> dict:
    updates = {}
    for key, label in fields.items():
        if key in source:
            value = source[key]
            updates[key] = None if value is None else checked_uint(value, label)
    return updates


def apply_updates(readings: dict, updates: dict) -> None:
    """原地写入已经过校验的改动，保留未编辑字段。"""
    for key, value in updates.items():
        if value is None:
            readings.pop(key, None)
        else:
            readings[key] = value


def _legacy_heat(value) -> float:
    # 现有演示热量在写入报文时才舍入，保留此处的数值边界。
    error = "current_heat 必须是有限的非负 float32 数值"
    try:
        number = float(value)
    except (TypeError, ValueError, OverflowError) as exc:
        raise ValueError(error) from exc
    if isinstance(value, bool) or not 0 <= number <= 3.4028234663852886e38:
        raise ValueError(error)
    return number


def dynamic_updates(source: dict) -> dict:
    updates = optional_integers(source, DYNAMIC_INTEGERS)
    if "last_projectile_fire_rate" in source:
        speed = source["last_projectile_fire_rate"]
        updates["last_projectile_fire_rate"] = None if speed is None else checked_float32(speed, "上一次弹丸射速")
    if "reserved" in source:
        checked_uint(source["reserved"], "reserved")
    if "current_heat" in source:
        updates["current_heat"] = _legacy_heat(source["current_heat"])
    for key, label in DYNAMIC_FLAGS.items():
        if key not in source:
            continue
        value = source[key]
        if value is not None and not isinstance(value, bool):
            raise ValueError(f"{label}必须是布尔值，或用 null 表示未填")
        updates[key] = value
    return updates
