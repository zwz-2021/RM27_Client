"""RM27 平铺消息的原始字段读取。在生成解析器合并同名字段前逐项检查。"""

from collections.abc import Iterator
import struct

from google.protobuf.descriptor import Descriptor, FieldDescriptor


_MAX_PAYLOAD_BYTES = 1024 * 1024
_MAX_GROUP_DEPTH = 100
_TAG_BYTES = 5
_VARINT = 0
_FIXED64 = 1
_LENGTH_DELIMITED = 2
_START_GROUP = 3
_END_GROUP = 4
_FIXED32 = 5
_FLOAT = struct.Struct("<f")
_FieldValue = int | float | memoryview


class _FieldReader:
    def __init__(self, payload: bytes, name: str) -> None:
        if not isinstance(payload, (bytes, bytearray)) or len(payload) > _MAX_PAYLOAD_BYTES:
            raise ValueError(f"{name} 负载类型或本地 1 MiB 防护上限不符")
        # 固定一份不可变快照，返回的字节视图不会随外部 bytearray 改写。
        self.data = memoryview(bytes(payload))
        self.name = name
        self.offset = 0
        self.groups: list[int] = []

    def varint(self, limit_bytes: int = 10) -> int:
        value = 0
        for shift in range(0, 7 * limit_bytes, 7):
            if self.offset == len(self.data):
                break
            byte = self.data[self.offset]
            self.offset += 1
            value |= (byte & 0x7f) << shift
            if byte < 0x80 and value < 1 << 64:
                return value
        raise ValueError(f"{self.name} 变长整数不完整或溢出")

    def read_known(self, field: FieldDescriptor, kind: int) -> _FieldValue:
        if field.type == field.TYPE_UINT32 and kind == _VARINT:
            # 先保留完整整数，调用方可在转 uint32 前指出越界的字段。
            return self.varint()
        if field.type == field.TYPE_INT32 and kind == _VARINT:
            # 负 int32 在 Protobuf 中符号扩展到 64 位。拒绝截窄后才落入范围的值。
            raw = self.varint()
            if raw < 1 << 31:
                return raw
            if raw >= (1 << 64) - (1 << 31):
                return raw - (1 << 64)
            raise ValueError(f"{self.name}.{field.name} 超出 int32")
        if field.type == field.TYPE_BOOL and kind == _VARINT:
            value = self.varint()
            if value > 1:
                raise ValueError(f"{self.name}.{field.name} 布尔值只能为 0 或 1")
            return bool(value)
        if field.type == field.TYPE_FLOAT and kind == _FIXED32:
            if len(self.data) - self.offset < _FLOAT.size:
                raise ValueError(f"{self.name}.{field.name} 单精度字段不完整")
            value = _FLOAT.unpack_from(self.data, self.offset)[0]
            self.offset += _FLOAT.size
            return value
        if field.type == field.TYPE_BYTES and kind == _LENGTH_DELIMITED:
            size_bytes = self.varint(_TAG_BYTES)
            start = self.offset
            if size_bytes > len(self.data) - start:
                raise ValueError(f"{self.name}.{field.name} 字节字段不完整")
            self.offset += size_bytes
            return self.data[start:self.offset]
        raise ValueError(f"{self.name}.{field.name} 的字段类型错误")

    def skip_unknown(self, number: int, kind: int) -> None:
        if kind == _VARINT:
            self.varint()
        elif kind == _FIXED64:
            self.offset += 8
        elif kind == _LENGTH_DELIMITED:
            size_bytes = self.varint(_TAG_BYTES)
            self.offset += size_bytes
        elif kind == _START_GROUP and len(self.groups) < _MAX_GROUP_DEPTH:
            self.groups.append(number)
        elif kind == _END_GROUP and self.groups and self.groups[-1] == number:
            self.groups.pop()
        elif kind == _FIXED32:
            self.offset += 4
        else:
            raise ValueError(f"{self.name} 字段类型或分组无效")


def known_fields(payload: bytes, descriptor: Descriptor) -> Iterator[tuple[FieldDescriptor, _FieldValue]]:
    """按线上次序返回每个已知字段。必须读完整条消息后再采纳结果，尾部损坏会抛出 ValueError。"""
    reader = _FieldReader(payload, descriptor.name)
    while reader.offset < len(reader.data):
        tag = reader.varint(_TAG_BYTES)
        number, kind = divmod(tag, 8)
        if not number or tag >= 1 << 32:
            raise ValueError(f"{descriptor.name} 字段号无效")

        # 与 C++ 一样，未知分组内的同号字段不属于外层消息。
        field = None if reader.groups else descriptor.fields_by_number.get(number)
        if field is None:
            reader.skip_unknown(number, kind)
        else:
            yield field, reader.read_known(field, kind)

    if reader.groups or reader.offset != len(reader.data):
        raise ValueError(f"{descriptor.name} 扩展字段不完整")
