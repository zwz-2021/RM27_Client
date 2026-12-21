"""RM27 §§2.2.29–30. Raw dart request and status samples with independent field presence."""

from .optional_uint32 import decode_optional_uint32
from .rm27_base_pb2 import DartCommand, DartSelectTargetStatusSync
from .wire_fields import known_fields


def _encode(message: DartCommand | DartSelectTargetStatusSync, **fields) -> bytes:
    descriptor = message.DESCRIPTOR
    for field in descriptor.fields:
        value = fields[field.name]
        if value is None:
            continue
        if field.type == field.TYPE_BOOL:
            if type(value) is not bool:
                raise ValueError(f"{descriptor.name}.{field.name} 应为 bool")
        elif type(value) is not int or not 0 <= value < 1 << 32:
            raise ValueError(f"{descriptor.name}.{field.name} 应为 uint32")
        setattr(message, field.name, value)
    return message.SerializeToString()


def encode_dart_command(
    *, target_id: int | None = None, open: bool | None = None, launch_confirm: bool | None = None,
) -> bytes:
    """Build an offline sample. Omission differs from an explicit false switch."""
    return _encode(DartCommand(), target_id=target_id, open=open, launch_confirm=launch_confirm)


def decode_dart_command(payload: bytes) -> dict[str, int | bool]:
    """Check every occurrence, including any replaced by a later value."""
    fields = {}
    for field, value in known_fields(payload, DartCommand.DESCRIPTOR):
        # known_fields checks the two bools before converting them to Python bool.
        if field.type == field.TYPE_UINT32 and (type(value) is not int or value >= 1 << 32):
            raise ValueError(f"DartCommand.{field.name} 应为 uint32")
        fields[field.name] = value
    return fields


def encode_dart_status(*, target_id: int | None = None, open: int | None = None) -> bytes:
    """Keep raw gate states, including explicit zero and unknown codes."""
    return _encode(DartSelectTargetStatusSync(), target_id=target_id, open=open)


def decode_dart_status(payload: bytes) -> dict[str, int]:
    return decode_optional_uint32(payload, DartSelectTargetStatusSync.DESCRIPTOR)
