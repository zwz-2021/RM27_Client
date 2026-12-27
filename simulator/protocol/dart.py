"""通信 §2.2.29–30。请求中的闸门开关与下行的闸门状态码使用不同类型。"""

from .optional_scalars import decode_optional_scalars, encode_optional_scalars
from .optional_uint32 import decode_optional_uint32
from .rm27_base_pb2 import DartCommand, DartSelectTargetStatusSync


def encode_dart_command(
    *, target_id: int | None = None, open: bool | None = None, launch_confirm: bool | None = None,
) -> bytes:
    """显式关闭开关与省略该字段分别编码。"""
    return encode_optional_scalars(DartCommand, target_id=target_id, open=open, launch_confirm=launch_confirm)


def decode_dart_command(payload: bytes) -> dict[str, int | bool]:
    return decode_optional_scalars(payload, DartCommand.DESCRIPTOR)


def encode_dart_status(*, target_id: int | None = None, open: int | None = None) -> bytes:
    """保留闸门的零值与未知状态码。"""
    return encode_optional_scalars(DartSelectTargetStatusSync, target_id=target_id, open=open)


def decode_dart_status(payload: bytes) -> dict[str, int]:
    return decode_optional_uint32(payload, DartSelectTargetStatusSync.DESCRIPTOR)
