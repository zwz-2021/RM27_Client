"""RM27 §2.2.31–32. Wire values only, independent of seat policy and the legacy demo."""

from .optional_uint32 import decode_optional_uint32
from .rm27_base_pb2 import SentryCtrlCommand, SentryCtrlResult


def checked_sentry_ctrl_command_id(command_id: int | None) -> int:
    """Check the operation before constructing a request or applying a decoded one."""
    if command_id is None:
        raise ValueError("SentryCtrlCommand 未提供指令编号")
    if type(command_id) is not int or not (command_id == 1 or 3 <= command_id <= 12):
        raise ValueError("SentryCtrlCommand 指令编号应为 1 或 3 到 12")
    return command_id


def encode_sentry_ctrl_command(command_id: int) -> bytes:
    """Only defined operations can be requested. No implied permission to send."""
    command_id = checked_sentry_ctrl_command_id(command_id)
    return SentryCtrlCommand(command_id=command_id).SerializeToString()


def decode_sentry_ctrl_command(payload: bytes) -> int | None:
    """Preserve absent, invalid and unknown command IDs for the caller."""
    return decode_optional_uint32(payload, SentryCtrlCommand.DESCRIPTOR).get("command_id")


def encode_sentry_ctrl_result(command_id: int | None, result_code: int | None) -> bytes:
    """Encode a raw result sample. Only an explicit result_code of zero denotes success."""
    result = SentryCtrlResult()
    for name, value in (("command_id", command_id), ("result_code", result_code)):
        if value is not None:
            if type(value) is not int or not 0 <= value < 1 << 32:
                raise ValueError(f"SentryCtrlResult.{name} 应为 uint32")
            setattr(result, name, value)
    return result.SerializeToString()


def decode_sentry_ctrl_result(payload: bytes) -> SentryCtrlResult:
    """Check each occurrence before retaining the last value of each field."""
    return SentryCtrlResult(**decode_optional_uint32(payload, SentryCtrlResult.DESCRIPTOR))
