"""通信 §2.2.22。科技核心的整体和步骤剩余时间分别以秒计。"""

from .optional_scalars import encode_optional_scalars
from .optional_uint32 import decode_optional_uint32
from .rm27_base_pb2 import TechCoreMotionStateSync


def encode_tech_core_motion_state(
    *,
    maximum_difficulty_level: int | None = None,
    basic_state: int | None = None,
    putin_state: int | None = None,
    move_state: int | None = None,
    rotate_state: int | None = None,
    enemy_core_status: int | None = None,
    remain_time_all: int | None = None,
    remain_time_step: int | None = None,
) -> bytes:
    return encode_optional_scalars(
        TechCoreMotionStateSync,
        maximum_difficulty_level=maximum_difficulty_level,
        basic_state=basic_state,
        putin_state=putin_state,
        move_state=move_state,
        rotate_state=rotate_state,
        enemy_core_status=enemy_core_status,
        remain_time_all=remain_time_all,
        remain_time_step=remain_time_step,
    )


def decode_tech_core_motion_state(payload: bytes) -> dict[str, int]:
    """保留未知状态码，缺失的时长不补零。"""
    return decode_optional_uint32(payload, TechCoreMotionStateSync.DESCRIPTOR)
