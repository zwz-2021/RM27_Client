"""通信 §2.2.23。性能选择请求，收到请求不代表选择已经生效。"""

from .optional_scalars import encode_optional_scalars
from .optional_uint32 import decode_optional_uint32
from .rm27_base_pb2 import RobotPerformanceSelectionCommand


def encode_performance_command(
    *, shooter: int | None = None, chassis: int | None = None, sentry_control: int | None = None,
) -> bytes:
    return encode_optional_scalars(
        RobotPerformanceSelectionCommand,
        shooter=shooter,
        chassis=chassis,
        sentry_control=sentry_control,
    )


def decode_performance_command(payload: bytes) -> dict[str, int]:
    """只读取上报的字段，不推断席位或生效状态。"""
    return decode_optional_uint32(payload, RobotPerformanceSelectionCommand.DESCRIPTOR)
