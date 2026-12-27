"""按通信 §2.2.25 和 P-006 读取通用命令。这里只核对线上参数，不判断资格或扣费。"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from enum import IntEnum

from ..protocol import rm27_base_pb2 as pb
from ..protocol.optional_uint32 import decode_optional_uint32


class CommandType(IntEnum):
    EXCHANGE_17MM = 1
    EXCHANGE_42MM = 2
    CONFIRM_RESPAWN = 3
    IMMEDIATE_RESPAWN = 4
    REMOTE_AMMO = 5
    REMOTE_HEAL = 6


RESPAWN_COMMANDS = (CommandType.CONFIRM_RESPAWN, CommandType.IMMEDIATE_RESPAWN)
EXCHANGE_STEP_17MM = 10
REMOTE_ROUNDS_17MM = 100
REMOTE_ROUNDS_42MM = 10
_MISSING = object()
_UINT32_MAX = (1 << 32) - 1


@dataclass(frozen=True)
class CommonCommand:
    """保留报文数值。param 为发数、整数百分比或复活零值，param_present 记录字段是否出现。"""

    cmd_type: int
    param: int
    param_present: bool


def _check_parameter(command: CommandType, param: int) -> None:
    if command == CommandType.EXCHANGE_17MM:
        if param == 0 or param % EXCHANGE_STEP_17MM:
            raise ValueError(f"17mm 普通兑换发数必须为正的 {EXCHANGE_STEP_17MM} 倍数")
    elif command == CommandType.EXCHANGE_42MM:
        if param == 0:
            raise ValueError("42mm 普通兑换发数必须大于 0")
    elif command in RESPAWN_COMMANDS:
        if param != 0:
            raise ValueError("P-006 指定的复活参数为 0，不按机器人 ID 或索引推算")
    elif command == CommandType.REMOTE_AMMO:
        if param not in (REMOTE_ROUNDS_17MM, REMOTE_ROUNDS_42MM):
            raise ValueError(
                f"已迁移的远程补弹参数为 17mm 的 {REMOTE_ROUNDS_17MM} 发或 42mm 的 {REMOTE_ROUNDS_42MM} 发"
            )
    elif command == CommandType.REMOTE_HEAL and not 1 <= param <= 100:
        raise ValueError("远程回血参数必须为 1..100 的整数百分比")


def validate_common_command(cmd_type: object, param: object = _MISSING) -> CommonCommand:
    """校验原始整数。缺项或越界抛出 ValueError，不把布尔值、字符串和小数强转为整数。"""
    if type(cmd_type) is not int or not CommandType.EXCHANGE_17MM <= cmd_type <= CommandType.REMOTE_HEAL:
        raise ValueError("CommonCommand cmd_type 必须为 1..6 的整数")
    command = CommandType(cmd_type)
    present = param is not _MISSING
    # RM26 的复活调用传零，普通 proto3 标量在线上省略。其余请求不补默认值。
    if not present:
        if command not in RESPAWN_COMMANDS:
            raise ValueError("该 CommonCommand 缺少 param")
        param = 0
    if type(param) is not int or not 0 <= param <= _UINT32_MAX:
        raise ValueError("CommonCommand param 必须为 uint32 整数")
    _check_parameter(command, param)
    return CommonCommand(cmd_type, param, present)


def parse_common_command_data(data: object) -> CommonCommand:
    """控制台与 MQTT 读取相同参数，显式空值仍交给整数检查。"""
    if not isinstance(data, Mapping):
        raise ValueError("CommonCommand 必须为包含 cmd_type/param 的对象")
    return validate_common_command(data.get("cmd_type"), data.get("param", _MISSING))


def decode_common_command(payload: bytes) -> CommonCommand:
    """同步读取 MQTT 字节。逐项校验 uint32，格式或参数错误抛出 ValueError。"""
    fields = decode_optional_uint32(payload, pb.CommonCommand.DESCRIPTOR)
    if "cmd_type" not in fields:
        raise ValueError("CommonCommand 缺少 cmd_type")
    return parse_common_command_data(fields)
