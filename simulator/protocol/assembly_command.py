"""RM27 §2.2.21. Raw offline assembly requests, independent of game state."""

from .optional_uint32 import decode_optional_uint32
from .rm27_base_pb2 import AssemblyCommand


def encode_assembly_command(*, operation: int | None = None, difficulty: int | None = None) -> bytes:
    """Keep explicit zero and all uint32 codes. Only None omits a field."""
    request = AssemblyCommand()
    for name, value in (("operation", operation), ("difficulty", difficulty)):
        if value is None:
            continue
        if type(value) is not int or not 0 <= value < 1 << 32:
            raise ValueError(f"AssemblyCommand.{name} 应为 uint32")
        setattr(request, name, value)
    return request.SerializeToString()


def decode_assembly_command(topic: str, payload: bytes) -> dict[str, int]:
    """Check the topic first. The same field numbers are valid on other topics."""
    if not isinstance(topic, str) or topic != AssemblyCommand.DESCRIPTOR.name:
        raise ValueError("装配请求主题应为 AssemblyCommand")
    return decode_optional_uint32(payload, AssemblyCommand.DESCRIPTOR)
