# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""RM26 旧 UDP 样本的编解码，仅供兼容检查。RM27 主图传分片见 video_datagrams。"""

import struct
from enum import IntEnum

from . import crc


SOF = 0xA5


class CmdID(IntEnum):
    VIDEO_DATA = 0x0009
    GAME_STATUS = 0x0001
    GAME_RESULT = 0x0002
    GAME_ROBOT_HP = 0x0003
    EVENT_DATA = 0x0101
    PROJECTILE_SUPPLY = 0x0102
    REFEREE_WARNING = 0x0104
    DART_STATUS = 0x0105
    ROBOT_STATUS = 0x0201
    POWER_HEAT = 0x0202
    ROBOT_POS = 0x0203
    BUFF_STATUS = 0x0204
    AERIAL_ENERGY = 0x0205
    ROBOT_HURT = 0x0206
    SHOOT_DATA = 0x0207
    BULLET_REMAINING = 0x0208
    RFID_STATUS = 0x0209
    DART_CLIENT_CMD = 0x020A

    MAP_INTERACTION = 0x0301
    ROBOT_CONTROL = 0x0401


# 结构体格式（小端序 <）
# B、H、I、f 分别表示 uint8、uint16、uint32 和 float。
# 位域由打包逻辑手动处理，必要时简化为字节

# 帧头：SOF(1) + DataLen(2) + Seq(1) + CRC8(1) + CmdID(2)
HEADER_FMT = "<BHBBH"

# 0x0401 机器人控制：控制类型、目标编号
ROBOT_CONTROL_FMT = "<BB"

# 0x0301 地图交互：x、y、交互类型
MAP_INTERACTION_FMT = "<ffB"

# 0x0001 比赛状态（模拟器扩展）
# 依次编码比赛阶段、剩余时间、红蓝比分、局数、启停状态、时间戳和双方经济。
# 扩展字段用于在 Web 端联动“比分/经济”控制，不影响前向兼容解析。
GAME_STATUS_FMT = "<BHHHBBQII"

# 0x0002 比赛结果：winner 为 0 表示平局、1 表示红方、2 表示蓝方。
GAME_RESULT_FMT = "<B"

# 0x0201 机器人状态：编号、等级、当前/最大血量、冷却值、热量上限、功率上限和输出状态。
ROBOT_STATUS_FMT = "<BBHHHHHB"

# 0x0202 功率热量：当前功率（兼容扩展）、保留字段、缓冲能量和两种枪口热量。
POWER_HEAT_FMT = "<HHfHHH"

# 0x0203 机器人位置：x、y、朝向和目标机器人编号。
ROBOT_POS_FMT = "<fffB"

# 0x0101 场地事件：事件类型、数值和 64 字节说明。
EVENT_DATA_FMT = "<IB64s"

# 0x0104 判罚警告：等级、违规机器人编号和累计次数。
REFEREE_WARNING_FMT = "<BBB"

# 旧调试工具的八列，不等同于 RM27 MQTT 的数组顺序。
GAME_ROBOT_HP_FMT = "<HHHHHHHH"

_HEADER = struct.Struct(HEADER_FMT)
_TRAILER = struct.Struct("<H")
_HEADER_CRC_OFFSET = 4
SIMPLE_HEADER_FMT = "<HH"
SIMPLE_HEADER_SIZE = struct.calcsize(SIMPLE_HEADER_FMT)


def pack_header(data_len, seq, cmd_id) -> bytes:
    """data_len 只计数据域字节。保留旧接口，CRC8 位置为零，完整帧使用 pack_frame。"""
    return _HEADER.pack(SOF, data_len, seq, 0, cmd_id)


def pack_frame(cmd_id: int, payload: bytes, seq: int) -> bytearray:
    """完整帧使用小端字段，CRC8 只覆盖起始字节、长度和序号。"""
    packet = bytearray(pack_header(len(payload), seq, cmd_id))
    packet[_HEADER_CRC_OFFSET] = crc.get_crc8_check_sum(packet, _HEADER_CRC_OFFSET, crc.CRC8_INITIAL)
    packet.extend(payload)
    crc.append_crc16_check_sum(packet)
    return packet


def unpack_frame(packet: bytes) -> tuple[int, bytes] | None:
    """非本工具报文返回 None。校验失败抛出 ValueError，成功返回命令编号和声明长度内的数据。"""
    if len(packet) < _HEADER.size + _TRAILER.size or packet[0] != SOF:
        return None
    _, payload_bytes, _, checksum, cmd_id = _HEADER.unpack_from(packet)
    if crc.get_crc8_check_sum(packet, _HEADER_CRC_OFFSET, crc.CRC8_INITIAL) != checksum:
        raise ValueError("CRC8 Failed")

    # 旧工具允许声明数据之后有额外字节，均参与校验，但不交给命令解释。
    payload_end = _HEADER.size + payload_bytes
    tail = len(packet) - _TRAILER.size
    if payload_end > tail:
        raise ValueError("Packet too short")
    received, = _TRAILER.unpack_from(packet, tail)
    if crc.get_crc16_check_sum(packet, tail, crc.CRC16_INITIAL) != received:
        raise ValueError("CRC16 Failed")
    return cmd_id, packet[_HEADER.size:payload_end]


def pack_simple_header(cmd_id, data_len) -> bytes:
    """旧简化帧只有命令编号和数据域字节数，均为小端 uint16。"""
    return struct.pack(SIMPLE_HEADER_FMT, cmd_id, data_len)
