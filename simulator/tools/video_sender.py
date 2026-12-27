#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""独立发送本地图传样本。包头和分片边界由 video_datagrams 统一维护。"""

from collections.abc import Iterator
from dataclasses import dataclass
from io import BufferedReader
import socket
import subprocess
import sys
import time
from pathlib import Path


SIMULATOR_ROOT = Path(__file__).resolve().parent.parent
# 直接运行脚本时也使用模拟器包内的组帧和分片实现。
if __package__ in (None, "") and str(SIMULATOR_ROOT.parent) not in sys.path:
    sys.path.insert(0, str(SIMULATOR_ROOT.parent))

from simulator.server.hevc_annexb import HevcAnnexBFrameExtractor
from simulator.server.stream_worker import stop_stream_process
from simulator.server.video_datagrams import MAX_DATAGRAM_BYTES, send_video_frame

DEFAULT_HOST = "127.0.0.1"
DEFAULT_PORT = 3334
_PIPE_BUFFER_BYTES = 1_000_000
_READ_BYTES = 64 * 1024
_REPORT_INTERVAL_FRAMES = 30
_FINISH_TIMEOUT_SEC = 2


def _encoder_command(video_path: str, loop: bool) -> list[str]:
    # 独立样本保留 30 帧关键帧间隔，网页连续推流另有编码配置。
    repeat = ["-stream_loop", "-1"] if loop else []
    return [
        "ffmpeg", "-re", *repeat,
        "-threads", "2", "-i", video_path,
        "-c:v", "libx265", "-preset", "ultrafast", "-tune", "zerolatency",
        "-x265-params", "keyint=30:min-keyint=30:scenecut=0",
        "-bsf:v", "hevc_mp4toannexb", "-an", "-flush_packets", "1", "-f", "hevc", "-",
    ]


def _encoded_frames(output: BufferedReader) -> Iterator[bytes]:
    """管道读块与帧边界无关，读到末尾才取出最后一帧。"""
    extractor = HevcAnnexBFrameExtractor()
    while chunk := output.read1(_READ_BYTES):
        yield from extractor.push(chunk)
    yield from extractor.flush()


@dataclass
class _SendStats:
    started_sec: float = 0.0
    frame_count: int = 0
    sent_bytes: int = 0

    def record(self, slices: int, datagram_bytes: int) -> None:
        self.sent_bytes += datagram_bytes
        if self.frame_count % _REPORT_INTERVAL_FRAMES == 0:
            elapsed_sec = max(time.monotonic() - self.started_sec, 0.001)
            # 沿用原工具的二进制换算与日志格式，统计包括每片的包头。
            bitrate = self.sent_bytes * 8 / elapsed_sec / (1024 * 1024)
            print(
                f"[video_sender] Frame {self.frame_count}, Bitrate: {bitrate:.2f} Mbps, Slices: {slices}"
            )
        self.frame_count += 1

    def report(self, loop: bool) -> None:
        print("\n[video_sender] 发送统计:")
        print(f"  总帧数: {self.frame_count}")
        print(f"  总字节: {self.sent_bytes / (1024 * 1024):.2f} MB")
        print(f"  循环模式: {'开启' if loop else '关闭'}")


def _send_stream(sock: socket.socket, target: tuple[str, int], command: list[str], stats: _SendStats) -> None:
    print("[video_sender] 启动 FFmpeg 转码...")
    print(f"[video_sender] 命令: {' '.join(command)}")
    process = subprocess.Popen(
        command,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        bufsize=_PIPE_BUFFER_BYTES,
        creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
    )
    try:
        stats.started_sec = time.monotonic()
        for frame in _encoded_frames(process.stdout):
            slices, sent_bytes = send_video_frame(sock, target, stats.frame_count, frame)
            stats.record(slices, sent_bytes)

        code = process.wait(timeout=_FINISH_TIMEOUT_SEC)
        if code:
            raise RuntimeError(f"FFmpeg 未能完成视频转码（退出码 {code}），请检查视频文件。")
        if not stats.frame_count:
            raise RuntimeError("FFmpeg 没有输出视频帧，请检查视频文件。")
    finally:
        stop_stream_process(process, close_output=True)


def send_video_as_hevc_udp(video_path: str, host: str, port: int, loop: bool = True) -> None:
    """同步发送至目标 IPv4 地址与端口。中断时回收套接字和编码器，转码或发送失败向调用方报错。"""
    print(f"[video_sender] 开始发送到 {host}:{port}")
    print(f"[video_sender] UDP 整包上限: {MAX_DATAGRAM_BYTES} 字节")
    print(f"[video_sender] 循环模式: {'开启' if loop else '关闭'}")

    stats = _SendStats()
    try:
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as sock:
            _send_stream(sock, (host, port), _encoder_command(video_path, loop), stats)
    except KeyboardInterrupt:
        print("\n[video_sender] 用户中断")
    finally:
        stats.report(loop)


def main() -> None:
    if len(sys.argv) < 2:
        print("用法: python3 video_sender.py <视频文件> [目标IP] [目标端口]")
        print("示例: python3 video_sender.py testdemo.mov 127.0.0.1 3334")
        sys.exit(1)

    video_file = Path(sys.argv[1]).expanduser()
    if not video_file.is_absolute():
        # 相对路径先查模拟器目录，再查内置视频目录，与启动位置无关。
        candidate = SIMULATOR_ROOT / video_file
        video_file = candidate if candidate.is_file() else SIMULATOR_ROOT / "resources/videos" / video_file
    video_path = str(video_file.resolve())
    if not video_file.is_file():
        raise SystemExit(f"视频文件不存在: {video_path}")
    host = sys.argv[2] if len(sys.argv) > 2 else DEFAULT_HOST
    port = int(sys.argv[3]) if len(sys.argv) > 3 else DEFAULT_PORT

    print("[video_sender] RoboMaster 2027 视频协议测试发送器")
    print(f"[video_sender] 视频文件: {video_path}")
    print(f"[video_sender] 目标地址: {host}:{port}")
    print()

    try:
        send_video_as_hevc_udp(video_path, host, port)
    except (OSError, RuntimeError, ValueError, subprocess.TimeoutExpired) as error:
        raise SystemExit(f"[video_sender] 图传发送失败：{error}") from None


if __name__ == "__main__":
    main()
