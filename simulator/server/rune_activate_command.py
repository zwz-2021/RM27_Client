"""Offline RM27 §2.2.26 codec. No MQTT, seat selection or state changes."""

from ..protocol.rm27_base_pb2 import RuneActivateCommand


def encode_rune_activate_command() -> bytes:
    """The only defined request is to start activation."""
    return RuneActivateCommand(activate=1).SerializeToString()


def decode_rune_activate_command(payload: bytes) -> int | None:
    """Return the raw optional field. A value of 1 grants no permission to act."""
    if not isinstance(payload, (bytes, bytearray)) or len(payload) > 1024 * 1024:
        raise ValueError("RuneActivateCommand 负载类型或本地 1 MiB 防护上限不符")
    payload = bytes(payload)
    # A generated uint32 parser can narrow 2**32 + 1 to 1, ignore wrong wire
    # types, or let a later valid value overwrite a malformed occurrence. Read
    # the one scalar once, without depending on a backend's unknown-field parser.
    activate = None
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
        raise ValueError("RuneActivateCommand 变长整数不完整或溢出")

    while offset < len(payload):
        tag = varint(5)
        field, kind = divmod(tag, 8)
        if not field or tag >= 1 << 32:
            raise ValueError("RuneActivateCommand 字段号无效")
        if field == RuneActivateCommand.ACTIVATE_FIELD_NUMBER and not groups:
            if kind != 0:
                raise ValueError("RuneActivateCommand.activate 的字段类型错误")
            activate = varint()
            if activate >= 1 << 32:
                raise ValueError("RuneActivateCommand.activate 应为 uint32")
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
            raise ValueError("RuneActivateCommand 字段类型或分组无效")
    if groups or offset != len(payload):
        raise ValueError("RuneActivateCommand 扩展字段不完整")
    return activate
