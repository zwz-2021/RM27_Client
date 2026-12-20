"""RM27 §2.2.28 raw status fixtures, independent of the legacy sentry command demo."""

from ..protocol.rm27_base_pb2 import SentryStatusSync


COMMANDER_IDS = (6, 106)


def checked_sentry_status_sample(sample: dict) -> dict[str, int | bool]:
    """Validate the entire replacement, preserving missing fields and unknown posture IDs."""
    if type(sample) is not dict or len(sample) > 3:
        raise ValueError("哨兵姿态样本应为至多三项的对象")
    fields = sample.copy()
    for key, value in fields.items():
        if type(key) is not str or key not in ("posture_id", "is_weakened", "is_powered"):
            raise ValueError("哨兵姿态样本含有未定义字段")
        if key == "posture_id":
            if type(value) is not int or not 0 <= value < 1 << 32:
                raise ValueError("SentryStatusSync.posture_id 应为 uint32")
        elif type(value) is not bool:
            raise ValueError(f"SentryStatusSync.{key} 应为布尔值")
    return fields


def encode_sentry_status_sample(sample: dict) -> bytes:
    return SentryStatusSync(**checked_sentry_status_sample(sample)).SerializeToString()
