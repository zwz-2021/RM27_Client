"""仅接受全由可选 uint32 构成的消息，避免混入布尔、字节或重复字段。"""

from google.protobuf.descriptor import Descriptor

from .optional_scalars import decode_optional_scalars


def decode_optional_uint32(payload: bytes, descriptor: Descriptor) -> dict[str, int]:
    """只返回报文中出现的字段，保留显式零。"""
    name = descriptor.name
    if any(f.type != f.TYPE_UINT32 or f.is_repeated or not f.has_presence for f in descriptor.fields):
        raise TypeError(f"{name} 并非全部由可选 uint32 字段组成")
    return decode_optional_scalars(payload, descriptor)
