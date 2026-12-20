"""Strict wire checks shared by flat messages made of optional uint32 fields."""

from google.protobuf.descriptor import Descriptor


def decode_optional_uint32(payload: bytes, descriptor: Descriptor) -> dict[str, int]:
    """Return only present fields, keeping explicit zero and the last valid occurrence."""
    name = descriptor.name
    if any(f.type != f.TYPE_UINT32 or f.is_repeated or not f.has_presence for f in descriptor.fields):
        raise TypeError(f"{name} 并非全部由可选 uint32 字段组成")
    if not isinstance(payload, (bytes, bytearray)) or len(payload) > 1024 * 1024:
        raise ValueError(f"{name} 负载类型或本地 1 MiB 防护上限不符")
    payload = bytes(payload)
    # A generated uint32 parser can narrow 2**32 + 1 to 1, ignore wrong wire
    # types, or let a later valid value overwrite a malformed occurrence. Read
    # every occurrence without relying on a backend's unknown-field parser.
    values = {}
    offset = 0
    groups = []

    def varint(limit: int = 10) -> int:
        nonlocal offset
        value = 0
        for shift in range(0, 7 * limit, 7):
            if offset == len(payload):
                break
            byte = payload[offset]
            offset += 1
            value |= (byte & 127) << shift
            if byte < 128 and value < 1 << 64:
                return value
        raise ValueError(f"{name} 变长整数不完整或溢出")

    while offset < len(payload):
        tag = varint(5)
        field, kind = divmod(tag, 8)
        if not field or tag >= 1 << 32:
            raise ValueError(f"{name} 字段号无效")
        item = None if groups else descriptor.fields_by_number.get(field)
        if item is not None:
            if kind != 0:
                raise ValueError(f"{name}.{item.name} 的字段类型错误")
            value = varint()
            if value >= 1 << 32:
                raise ValueError(f"{name}.{item.name} 应为 uint32")
            values[item.name] = value
        elif kind == 0:
            varint()
        elif kind == 1:
            offset += 8
        elif kind == 2:
            size = varint(5)
            offset += size
        elif kind == 3 and len(groups) < 100:  # Match the C++ protobuf nesting guard.
            groups.append(field)
        elif kind == 4 and groups and groups[-1] == field:
            groups.pop()
        elif kind == 5:
            offset += 4
        else:
            raise ValueError(f"{name} 字段类型或分组无效")
    if groups or offset != len(payload):
        raise ValueError(f"{name} 扩展字段不完整")
    return values
