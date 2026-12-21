"""§2.2.23 offline uplink samples. No selection policy, transmission or confirmation."""

from .optional_uint32 import decode_optional_uint32
from .rm27_base_pb2 import RobotPerformanceSelectionCommand


def encode_performance_command(
    *, shooter: int | None = None, chassis: int | None = None, sentry_control: int | None = None,
) -> bytes:
    """Keep raw uint32 values, including zero and unknown codes. Omit only None."""
    request = RobotPerformanceSelectionCommand()
    for field, value in (("shooter", shooter), ("chassis", chassis), ("sentry_control", sentry_control)):
        if value is None:
            continue
        if type(value) is not int or not 0 <= value < 1 << 32:
            raise ValueError(f"RobotPerformanceSelectionCommand.{field} 应为 uint32")
        setattr(request, field, value)
    return request.SerializeToString()


def decode_performance_command(payload: bytes) -> dict[str, int]:
    """Return only present fields, without inferring seat or effective settings."""
    return decode_optional_uint32(payload, RobotPerformanceSelectionCommand.DESCRIPTOR)
