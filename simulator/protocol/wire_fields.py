"""Read each occurrence of known uint32, bool, float and bytes fields in a flat RM27 message."""

from collections.abc import Iterator
import struct

from google.protobuf.descriptor import Descriptor, FieldDescriptor


def known_fields(payload: bytes, descriptor: Descriptor) -> Iterator[tuple[FieldDescriptor, int | float | memoryview]]:
    """Validate the framing as we go. Callers must exhaust the stream before using the result."""
    name = descriptor.name
    if not isinstance(payload, (bytes, bytearray)) or len(payload) > 1024 * 1024:
        raise ValueError(f"{name} 负载类型或本地 1 MiB 防护上限不符")
    payload = memoryview(bytes(payload))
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
            if item.type == item.TYPE_UINT32 and kind == 0:
                yield item, varint()
            elif item.type == item.TYPE_BOOL and kind == 0:
                value = varint()
                if value > 1:
                    raise ValueError(f"{name}.{item.name} 布尔值只能为 0 或 1")
                yield item, bool(value)
            elif item.type == item.TYPE_FLOAT and kind == 5:
                if len(payload) - offset < 4:
                    raise ValueError(f"{name}.{item.name} 单精度字段不完整")
                yield item, struct.unpack_from("<f", payload, offset)[0]
                offset += 4
            elif item.type == item.TYPE_BYTES and kind == 2:
                size = varint(5)
                if size > len(payload) - offset:
                    raise ValueError(f"{name}.{item.name} 字节字段不完整")
                yield item, payload[offset:offset + size]
                offset += size
            else:
                raise ValueError(f"{name}.{item.name} 的字段类型错误")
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
