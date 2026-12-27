# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""工业相机演示用的 FFmpeg 参数与 H.264 Annex B 探测。"""

# GOP 为 15 帧，旧工具按 30 帧/秒回放。候选顺序保留旧调试环境的兼容性。
ENCODER_CANDIDATES = [
    ("libx264", [
        "-preset", "ultrafast", "-tune", "zerolatency", "-g", "15",
        "-x264-params", "keyint=15:min-keyint=15:scenecut=0:open-gop=0:bframes=0",
    ]),
    ("h264_videotoolbox", [
        "-g", "15", "-b:v", "500k", "-bsf:v", "h264_mp4toannexb",
    ]),
]
_PREFIX = b"\x00\x00\x01"
_IDR_TYPE = 5


def has_idr(data: bytes) -> bool:
    """检查切片类型。三、四字节起始码均以 00 00 01 结尾，后接 H.264 NAL 头。"""
    offset = 0
    while (start := data.find(_PREFIX, offset)) >= 0:
        offset = start + len(_PREFIX)
        if offset < len(data) and (data[offset] & 0x1F) == _IDR_TYPE:
            return True
    return False


def command(filename: str, encoder: str, options: list[str], *, probe: bool) -> list[str]:
    """用所选文件的首秒探测。实际播放时才循环读入、缩放并限制码率。"""
    if probe:
        source = ["-i", filename, "-t", "1"]
    else:
        source = [
            "-re", "-stream_loop", "-1", "-i", filename,
            "-vf", "scale=480:-2", "-r", "30", "-b:v", "500k",
        ]
    return ["ffmpeg", *source, "-c:v", encoder, *options, "-an", "-f", "h264", "-"]
