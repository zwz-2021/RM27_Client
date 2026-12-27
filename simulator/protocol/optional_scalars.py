"""平铺消息的可选 int32、uint32 和 bool。业务层再判断编号、时机与权限。"""

from google.protobuf.descriptor import Descriptor, FieldDescriptor
from google.protobuf.message import Message

from .wire_fields import known_fields


def _checked_value(field: FieldDescriptor, value: object) -> int | bool:
    name = f"{field.containing_type.name}.{field.name}"
    if field.is_repeated or not field.has_presence:
        raise TypeError(f"{name} 应为可选字段")
    if field.type == field.TYPE_BOOL:
        if type(value) is not bool:
            raise ValueError(f"{name} 应为 bool")
        return value
    if field.type == field.TYPE_INT32:
        if type(value) is not int or not -(1 << 31) <= value < 1 << 31:
            raise ValueError(f"{name} 应为 int32")
        return value
    if field.type != field.TYPE_UINT32:
        raise TypeError(f"{name} 仅支持 int32、uint32 或 bool")
    # Python 的 bool 是 int 的子类，不能将开关误作编号。
    if type(value) is not int or not 0 <= value < 1 << 32:
        raise ValueError(f"{name} 应为 uint32")
    return value


def encode_optional_scalars(message_type: type[Message], **fields: int | bool | None) -> bytes:
    """从空消息编码。只有 None 表示省略，0 和 False 均保留。"""
    message = message_type()
    for name, value in fields.items():
        field = message.DESCRIPTOR.fields_by_name[name]
        if value is not None:
            setattr(message, name, _checked_value(field, value))
    return message.SerializeToString()


def decode_optional_scalars(payload: bytes, descriptor: Descriptor) -> dict[str, int | bool]:
    """每次出现都要通过检查，保留最后一个值。整条消息成功后才交给调用方。"""
    fields = {}
    for field, value in known_fields(payload, descriptor):
        fields[field.name] = _checked_value(field, value)
    return fields
