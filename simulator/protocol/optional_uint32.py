"""Strict wire checks shared by flat messages made of optional uint32 fields."""

from google.protobuf.descriptor import Descriptor

from .wire_fields import known_fields


def decode_optional_uint32(payload: bytes, descriptor: Descriptor) -> dict[str, int]:
    """Return only present fields, keeping explicit zero and the last valid occurrence."""
    name = descriptor.name
    if any(f.type != f.TYPE_UINT32 or f.is_repeated or not f.has_presence for f in descriptor.fields):
        raise TypeError(f"{name} 并非全部由可选 uint32 字段组成")
    values = {}
    for item, value in known_fields(payload, descriptor):
        # Generated parsers can narrow 2**32 + 1 to 1 before the application sees it.
        if not isinstance(value, int) or value >= 1 << 32:
            raise ValueError(f"{name}.{item.name} 应为 uint32")
        values[item.name] = value
    return values
