"""RM27 §2.2.30 飞镖读数样本，独立于请求和旧面板演示。"""

from ..protocol.dart import encode_dart_status


def checked_dart_status_sample(sample: dict) -> dict[str, int]:
    """按原值保存两项 uint32，显式零与缺失可辨。"""
    if type(sample) is not dict or len(sample) > 2:
        raise ValueError("飞镖状态样本应为至多两项的对象")
    fields = sample.copy()
    for key, value in fields.items():
        if type(key) is not str or key not in ("target_id", "open"):
            raise ValueError("飞镖状态样本含有未定义字段")
        if type(value) is not int or not 0 <= value < 1 << 32:
            raise ValueError(f"DartSelectTargetStatusSync.{key} 应为 uint32")
    return fields


def encode_dart_status_sample(sample: dict) -> bytes:
    return encode_dart_status(**checked_dart_status_sample(sample))
