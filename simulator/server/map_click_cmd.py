"""RM27 §2.2.18 MapClickCmd wire format. No seat, timing or send policy here."""

from collections.abc import Mapping
import math
import struct

from google.protobuf.descriptor import FieldDescriptor

from ..protocol.rm27_base_pb2 import MapClickCmd
from ..protocol.wire_fields import known_fields


RECIPIENT_BYTES = 7
# Validate external keys with Python's exact string comparison before passing
# field names to a backend that may treat embedded NULs as terminators.
_FIELDS = {field.name: field for field in MapClickCmd.DESCRIPTOR.fields}
Value = int | bytes | float


def _checked(field: FieldDescriptor, value: object) -> Value:
    """Check one occurrence, including values a later field would replace."""
    name = f"MapClickCmd.{field.name}"
    if field.type == field.TYPE_UINT32:
        if type(value) is not int or not 0 <= value < 1 << 32:
            raise ValueError(f"{name} 应为 uint32")
    elif field.type == field.TYPE_BYTES:
        if not isinstance(value, bytes) or len(value) != RECIPIENT_BYTES:
            raise ValueError(f"{name} 必须为 {RECIPIENT_BYTES} 字节")
    elif field.type == field.TYPE_FLOAT:
        if type(value) not in (float, int):
            raise ValueError(f"{name} 应为单精度数值")
        try:
            # Both protobuf backends must see the same finite binary32 value.
            sample, = struct.unpack("<f", struct.pack("<f", value))
        except (OverflowError, struct.error) as exc:
            raise ValueError(f"{name} 超出单精度范围") from exc
        if not math.isfinite(sample) or (value != 0 and sample == 0):
            raise ValueError(f"{name} 需要可用单精度表示的有限数值")
        return sample
    else:
        raise ValueError(f"{name} 的字段类型不受支持")
    return value


def encode_map_click_cmd(fields: Mapping[str, Value]) -> bytes:
    """Encode only supplied fields, without filling in any omitted IDs or coordinates."""
    if not isinstance(fields, Mapping):
        raise ValueError("MapClickCmd 需要字段映射")
    request = MapClickCmd()
    for key, value in fields.items():
        field = _FIELDS.get(key) if type(key) is str else None
        if field is None:
            raise ValueError("MapClickCmd 含未知字段")
        setattr(request, key, _checked(field, value))
    return request.SerializeToString()


def decode_map_click_cmd(payload: bytes) -> dict[str, Value]:
    """Preserve raw marker codes and list order. Omitted fields stay absent."""
    fields = {}
    for field, value in known_fields(payload, MapClickCmd.DESCRIPTOR):
        if isinstance(value, memoryview):
            value = bytes(value)
        fields[field.name] = _checked(field, value)
    return fields
