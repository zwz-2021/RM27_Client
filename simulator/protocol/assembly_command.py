"""通信 §2.2.21。装配请求保留原始数值，席位和操作条件由业务层核对。"""

from .optional_scalars import encode_optional_scalars
from .optional_uint32 import decode_optional_uint32
from .rm27_base_pb2 import AssemblyCommand


def encode_assembly_command(*, operation: int | None = None, difficulty: int | None = None) -> bytes:
    return encode_optional_scalars(AssemblyCommand, operation=operation, difficulty=difficulty)


def decode_assembly_command(topic: str, payload: bytes) -> dict[str, int]:
    """其他主题也会使用相同字段号，先核对装配请求主题。"""
    if not isinstance(topic, str) or topic != AssemblyCommand.DESCRIPTOR.name:
        raise ValueError("装配请求主题应为 AssemblyCommand")
    return decode_optional_uint32(payload, AssemblyCommand.DESCRIPTOR)
