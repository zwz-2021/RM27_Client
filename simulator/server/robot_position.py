# SPDX-License-Identifier: MIT
"""§2.2.13 坐标按米，朝向按度。只做字段和精度校验，不旋转地图。"""

import math
import struct


def check_position_value(value, name):
    """只检查 float32 有限范围，地图编辑保留原值，序列化时才舍入。"""
    error = f"位置的 {name} 必须是可用 float32 表示的有限数值"
    if type(value) not in (int, float):
        raise ValueError(error)
    try:
        sample, = struct.unpack("<f", struct.pack("<f", float(value)))
    except (OverflowError, struct.error) as exc:
        raise ValueError(error) from exc
    if not math.isfinite(sample) or (value != 0 and sample == 0):
        raise ValueError(error)
    return value


def position_fields(pose: dict) -> dict:
    """保留零值并省略缺项，控制台 angle 对应协议 yaw。"""
    fields = {}
    for source, target in (("x", "x"), ("y", "y"), ("z", "z"), ("angle", "yaw")):
        value = pose.get(source)
        if value is not None:
            fields[target] = check_position_value(value, source)
    return fields
