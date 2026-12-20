"""RM27 §2.2.24 raw performance report, independent of the selection command and static status."""

from ..protocol.optional_uint32 import decode_optional_uint32
from ..protocol.rm27_base_pb2 import RobotPerformanceSelectionSync


def encode_performance_sync(*, shooter=None, chassis=None, sentry_control=None) -> bytes:
    """Omit missing inputs. Never pick defaults or map unknown codes to a known setting."""
    fields = {}
    for key, value in (("shooter", shooter), ("chassis", chassis), ("sentry_control", sentry_control)):
        if value is None:
            continue
        if type(value) is not int or not 0 <= value < 1 << 32:
            raise ValueError(f"RobotPerformanceSelectionSync.{key} 应为 uint32")
        fields[key] = value
    return RobotPerformanceSelectionSync(**fields).SerializeToString()


def decode_performance_sync(payload: bytes) -> dict[str, int]:
    return decode_optional_uint32(payload, RobotPerformanceSelectionSync.DESCRIPTOR)
