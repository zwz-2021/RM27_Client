# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""从模拟器 FFmpeg 的 HEVC Annex B 输出提取访问单元，供 UDP 按帧分片。"""


_SHORT_PREFIX = b"\x00\x00\x01"
_LONG_PREFIX = b"\x00\x00\x00\x01"
_OVERLAP_BYTES = len(_LONG_PREFIX) - 1
_NAL_HEADER_BYTES = 2
# 图像之后出现参数集、访问单元分隔符或前缀 SEI 时，与下一张图像一起发送。
_LEADING_TYPES = {32, 33, 34, 35, 39}


def _find_prefix(data: bytearray, offset: int) -> int:
    index = data.find(_SHORT_PREFIX, offset)
    if index > offset and data[index - 1] == 0:
        return index - 1
    return index


class HevcAnnexBFrameExtractor:
    """单个读取线程独占实例。输出为独立的 bytes，保留每个 NAL 原有的三或四字节前缀。"""

    def __init__(self) -> None:
        self._buffer = bytearray()
        self._access_unit = bytearray()
        self._search_from = 0
        self._has_slice = False

    def reset(self) -> None:
        """切换转码进程时丢弃尚未交付的访问单元，避免新旧码流拼接。"""
        self._buffer.clear()
        self._access_unit.clear()
        self._search_from = 0
        self._has_slice = False

    def push(self, data: bytes) -> list[bytes]:
        """接收任意长度的一段输出。只交付已经能确定边界的访问单元。"""
        if not data:
            return []
        self._buffer.extend(data)
        return self._drain(final=False)

    def flush(self) -> list[bytes]:
        """正常读到文件尾时处理最后一个 NAL，交付剩余字节并清空状态。"""
        frames = self._drain(final=True)
        if self._access_unit:
            frames.append(bytes(self._access_unit))
        self.reset()
        return frames

    def _drain(self, *, final: bool) -> list[bytes]:
        frames = []
        while self._buffer:
            start = _find_prefix(self._buffer, 0)
            if start < 0:
                del self._buffer[:-_OVERLAP_BYTES]
                break
            if start:
                del self._buffer[:start]
            prefix_bytes = len(_LONG_PREFIX) if self._buffer.startswith(_LONG_PREFIX) else len(_SHORT_PREFIX)
            end = _find_prefix(self._buffer, max(prefix_bytes, self._search_from))
            if end < 0:
                if not final:
                    # 起始码可能横跨两次读取。已搜过的长 NAL 只需回看末尾三字节。
                    self._search_from = max(0, len(self._buffer) - _OVERLAP_BYTES)
                    break
                end = len(self._buffer)

            self._append_nal(self._buffer[:end], prefix_bytes, frames)
            del self._buffer[:end]
            self._search_from = 0
        return frames

    def _append_nal(self, nal: bytearray, prefix_bytes: int, frames: list[bytes]) -> None:
        payload = prefix_bytes + _NAL_HEADER_BYTES
        if len(nal) < payload:
            return
        nal_type = (nal[prefix_bytes] >> 1) & 0x3F
        is_slice = nal_type <= 31
        # 同一图像可以有多个切片。只有首切片标志置位才划分新图像。
        first_slice = is_slice and len(nal) > payload and bool(nal[payload] & 0x80)
        if self._has_slice and (first_slice or nal_type in _LEADING_TYPES):
            frames.append(bytes(self._access_unit))
            self._access_unit.clear()
            self._has_slice = False
        self._access_unit.extend(nal)
        self._has_slice |= is_slice
