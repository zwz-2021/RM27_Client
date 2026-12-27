"""通信 §2.2.31–32。上行指令限制编号，结果样本保留原值。"""

from .optional_scalars import encode_optional_scalars
from .optional_uint32 import decode_optional_uint32
from .rm27_base_pb2 import SentryCtrlCommand, SentryCtrlResult


def checked_sentry_ctrl_command_id(command_id: int | None) -> int:
    """构造请求和执行已解码指令前都要检查编号。"""
    if command_id is None:
        raise ValueError("SentryCtrlCommand 未提供指令编号")
    if type(command_id) is not int or not (command_id == 1 or 3 <= command_id <= 12):
        raise ValueError("SentryCtrlCommand 指令编号应为 1 或 3 到 12")
    return command_id


def encode_sentry_ctrl_command(command_id: int) -> bytes:
    """校验编号不代表已取得发送权限。"""
    command_id = checked_sentry_ctrl_command_id(command_id)
    return SentryCtrlCommand(command_id=command_id).SerializeToString()


def decode_sentry_ctrl_command(payload: bytes) -> int | None:
    """保留缺失和未知指令编号，交给调用方判断。"""
    return decode_optional_uint32(payload, SentryCtrlCommand.DESCRIPTOR).get("command_id")


def encode_sentry_ctrl_result(command_id: int | None, result_code: int | None) -> bytes:
    """仅当结果码明确为 0 时才能按成功解读。"""
    return encode_optional_scalars(SentryCtrlResult, command_id=command_id, result_code=result_code)


def decode_sentry_ctrl_result(payload: bytes) -> SentryCtrlResult:
    """逐次校验同名字段后构造结果。"""
    return SentryCtrlResult(**decode_optional_uint32(payload, SentryCtrlResult.DESCRIPTOR))
