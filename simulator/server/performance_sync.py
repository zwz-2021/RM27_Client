"""RM27 §2.2.24 raw performance report, independent of the selection command and static status."""

from ..protocol.optional_uint32 import decode_optional_uint32
from ..protocol.rm27_base_pb2 import RobotPerformanceSelectionSync


INFANTRY_IDS = (3, 4, 5, 103, 104, 105)


def checked_performance_sample(sample: dict) -> dict[str, int]:
    """A console sample contains only present fields. An empty object sends an empty packet."""
    if type(sample) is not dict or len(sample) > 3:
        raise ValueError("性能同步样本应为至多三项的对象")
    fields = sample.copy()
    for key, value in fields.items():
        if type(key) is not str or key not in ("shooter", "chassis", "sentry_control"):
            raise ValueError("性能同步样本含有未定义字段")
        if type(value) is not int or not 0 <= value < 1 << 32:
            raise ValueError(f"RobotPerformanceSelectionSync.{key} 应为 uint32")
    return fields


def encode_performance_sample(sample: dict) -> bytes:
    return RobotPerformanceSelectionSync(**checked_performance_sample(sample)).SerializeToString()


def encode_performance_sync(*, shooter=None, chassis=None, sentry_control=None) -> bytes:
    """Omit missing inputs. Never pick defaults or map unknown codes to a known setting."""
    values = {"shooter": shooter, "chassis": chassis, "sentry_control": sentry_control}
    return encode_performance_sample({key: value for key, value in values.items() if value is not None})


def decode_performance_sync(payload: bytes) -> dict[str, int]:
    return decode_optional_uint32(payload, RobotPerformanceSelectionSync.DESCRIPTOR)
