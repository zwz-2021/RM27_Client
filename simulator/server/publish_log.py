# SPDX-License-Identifier: MIT
"""只为已启用的模拟器发送日志解码，不影响实际发出的字节。"""

import json

from google.protobuf.message import Message

from ..protocol import rm27_base_pb2 as base_pb
from ..protocol import robomaster_pb2 as legacy_pb


LOG_LIMIT_CHARS = 600
HEX_LIMIT_BYTES = 32


def sample_fields(message: Message) -> dict:
    """从编码后的样本回读实际存在的字段，包含显式零值及 float32 舍入。"""
    result = {}
    for field, value in message.ListFields():
        result[field.name] = list(value) if field.is_repeated or isinstance(value, bytes) else value
    return result


def _truncate(text: str) -> str:
    if len(text) <= LOG_LIMIT_CHARS:
        return text
    return text[:LOG_LIMIT_CHARS - 3] + "..."


def _log_value(value):
    if isinstance(value, Message):
        return _message_fields(value)
    if isinstance(value, (bytes, bytearray)):
        preview = value[:HEX_LIMIT_BYTES].hex(" ")
        if len(value) > HEX_LIMIT_BYTES:
            return f"{preview}... ({len(value)} bytes)"
        return preview
    if isinstance(value, list):
        return [_log_value(item) for item in value]
    return value


def _message_fields(message: Message) -> dict:
    # 旧工具的日志包含默认值，样本类消息单独区分未提供的字段。
    result = {}
    for field in message.DESCRIPTOR.fields:
        value = getattr(message, field.name)
        result[field.name] = [_log_value(item) for item in value] if field.is_repeated else _log_value(value)
    return result


def format_payload(topic: str, payload: bytes, *, present_only: bool) -> str:
    """优先使用 RM27 描述，未知 Topic 和坏包只给出长度或解码错误。"""
    if not isinstance(payload, (bytes, bytearray)):
        return _truncate(repr(payload))

    message_type = getattr(base_pb, topic, None) or getattr(legacy_pb, topic, None)
    if message_type is None:
        return f"<{len(payload)} bytes>"

    try:
        message = message_type()
        message.ParseFromString(bytes(payload))
        fields = sample_fields(message) if present_only else _message_fields(message)
        if topic == "Event" and not message.HasField("param"):
            fields.pop("param", None)
        return _truncate(json.dumps(fields, ensure_ascii=False, separators=(",", ":")))
    except Exception as error:
        return f"<{len(payload)} bytes, decode_error={error}>"
