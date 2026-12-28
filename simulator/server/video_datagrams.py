"""RM27 通信协议第 2 章（PDF 第 47 页）的标准图传 UDP 分片。"""

import socket
from struct import Struct


MAX_DATAGRAM_BYTES = 1400
FRAME_ID_MODULUS = 1 << 16
_MAX_SLICES = 1 << 16
_HEADER = Struct("!HHI")
SLICE_DATA_BYTES = MAX_DATAGRAM_BYTES - _HEADER.size


def send_video_frame(
    sock: socket.socket, target: tuple[str, int], frame_number: int, frame: bytes, *, fault: str = "",
) -> tuple[int, int]:
    """发送一帧，返回已发送的分片数和含头字节数。模拟器片号从 0 开始。"""
    size = len(frame)
    slice_count = (size + SLICE_DATA_BYTES - 1) // SLICE_DATA_BYTES
    if slice_count > _MAX_SLICES:
        raise ValueError("图传帧过大，分片序号超出 16 位范围")

    frame_id = frame_number % FRAME_ID_MODULUS
    order = range(slice_count)
    # 故障只影响指定的这一帧。正常路径不构造数据报副本或缓存整段视频。
    if fault == "loss":
        order = range(max(0, slice_count - 1))
    elif fault == "swap" and slice_count >= 2:
        order = (1, 0, *range(2, slice_count))
    elif fault == "repeat" and slice_count:
        order = (0, *order)

    for slice_id in order:
        offset = slice_id * SLICE_DATA_BYTES
        reported = size + 1 if fault == "conflict" and slice_id == 1 else size
        header = _HEADER.pack(frame_id, slice_id, reported)
        sock.sendto(header + frame[offset:offset + SLICE_DATA_BYTES], target)

    count = len(order)
    sent = size
    if fault == "loss":
        sent = count * SLICE_DATA_BYTES
    if fault == "repeat":
        sent += min(size, SLICE_DATA_BYTES)
    return count, sent + count * _HEADER.size
