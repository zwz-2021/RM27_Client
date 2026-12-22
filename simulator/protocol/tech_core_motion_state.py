"""RM27 §2.2.22. Raw technology core reports, before checking assembly conditions."""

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
    """Preserve explicit zeroes, unknown codes and independent durations in seconds."""
    report = TechCoreMotionStateSync()
    for name, value in (
        ("maximum_difficulty_level", maximum_difficulty_level),
        ("basic_state", basic_state),
        ("putin_state", putin_state),
        ("move_state", move_state),
        ("rotate_state", rotate_state),
        ("enemy_core_status", enemy_core_status),
        ("remain_time_all", remain_time_all),
        ("remain_time_step", remain_time_step),
    ):
        if value is None:
            continue
        if type(value) is not int or not 0 <= value < 1 << 32:
            raise ValueError(f"TechCoreMotionStateSync.{name} 应为 uint32")
        setattr(report, name, value)
    return report.SerializeToString()


def decode_tech_core_motion_state(payload: bytes) -> dict[str, int]:
    """Check every occurrence and return only the supplied fields."""
    return decode_optional_uint32(payload, TechCoreMotionStateSync.DESCRIPTOR)
