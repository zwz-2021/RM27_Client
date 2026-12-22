"""RM27 §2.2.22. Sparse reports for the local heavy robot, independent of the legacy demo."""

from ..protocol.rm27_base_pb2 import TechCoreMotionStateSync
from ..protocol.tech_core_motion_state import encode_tech_core_motion_state


HEAVY_IDS = (1, 101)
# Compare complete Python strings, including embedded NULs, on every protobuf backend.
_FIELDS = frozenset(TechCoreMotionStateSync.DESCRIPTOR.fields_by_name)


def checked_tech_core_motion_state_sample(sample: dict) -> dict[str, int]:
    """A missing key is absent. Explicit null, legacy aliases and non-uint32 values are invalid."""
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
