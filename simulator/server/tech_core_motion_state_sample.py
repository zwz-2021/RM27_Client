"""RM27 §2.2.22 重装科技核心状态。两项剩余时间按秒保留，不补缺少的字段。"""

from ..protocol.rm27_base_pb2 import TechCoreMotionStateSync
from ..protocol.tech_core_motion_state import encode_tech_core_motion_state
from .roster import HEAVY_IDS
# 按完整字符串匹配字段名，避免内嵌空字符导致前缀误判。
_FIELDS = frozenset(TechCoreMotionStateSync.DESCRIPTOR.fields_by_name)


def checked_tech_core_motion_state_sample(sample: dict) -> dict[str, int]:
    """返回独立副本，拒绝显式 null、旧状态别名和非 uint32 字段。"""
    if type(sample) is not dict or len(sample) > len(_FIELDS):
        raise ValueError("科技核心运动状态样本应为至多八项的对象")
    fields = sample.copy()
    for key, value in fields.items():
        if type(key) is not str or key not in _FIELDS:
            raise ValueError("科技核心运动状态样本含有未定义字段")
        if type(value) is not int or not 0 <= value < 1 << 32:
            raise ValueError(f"TechCoreMotionStateSync.{key} 应为 uint32")
    return fields


def encode_tech_core_motion_state_sample(sample: dict) -> bytes:
    return encode_tech_core_motion_state(**checked_tech_core_motion_state_sample(sample))
