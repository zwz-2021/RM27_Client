"""RM27 §2.2.2 CustomControl wire codec. The controller's bytes are opaque."""

from ..protocol.rm27_base_pb2 import CustomControl
from ..protocol.wire_fields import known_fields


MAX_DATA_BYTES = 60


def _check_size(size: int) -> None:
    if size > MAX_DATA_BYTES:
        raise ValueError(f"CustomControl.data 不得超过 {MAX_DATA_BYTES} 字节")


def encode_custom_control(data: bytes | None) -> bytes:
    message = CustomControl()
    if data is not None:
        if not isinstance(data, (bytes, bytearray)):
            raise ValueError("CustomControl.data 必须是字节数据")
        _check_size(len(data))
        message.data = bytes(data)
    return message.SerializeToString()


def decode_custom_control(payload: bytes) -> bytes | None:
    """Preserve absent and explicit empty. Validate even occurrences replaced by a later one."""
    data = None
    for field, value in known_fields(payload, CustomControl.DESCRIPTOR):
        if field.name != "data" or not isinstance(value, memoryview):
            raise ValueError("CustomControl.data 应为字节字段")
        _check_size(len(value))
        data = value
    return None if data is None else bytes(data)
