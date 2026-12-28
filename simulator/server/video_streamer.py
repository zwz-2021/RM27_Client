# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""主图传开发源。FFmpeg 输出 HEVC，按官方 8 字节分片头发送到客户端。"""

import os
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor, wait

from .hevc_annexb import HevcAnnexBFrameExtractor
from .stream_worker import StreamWorker
from .video_datagrams import FRAME_ID_MODULUS, SLICE_DATA_BYTES, send_video_frame
from .video_queue import VideoQueue


_SOCKET_BUFFER_BYTES = 1024 * 1024
_PIPE_BUFFER_BYTES = 1_000_000
_READ_BYTES = 64 * 1024
_ENCODER_WAIT_SEC = 2
_IDLE_WAIT_SEC = 0.1
_PAUSE_WAIT_SEC = 0.05
_LOG_INTERVAL_FRAMES = 60


FAULT_LABELS = {"loss": "缺片", "swap": "乱序", "repeat": "重复片", "conflict": "总长冲突"}
TEST_PATTERN = "RM27 · 1080p 动态测试图"


def hevc_stream_command(filename) -> list[str]:
    """循环读取本地录像，输出带参数集的无音频 HEVC Annex B 码流。"""
    # 禁用前瞻和 B 帧，保留两帧并行。多核机器为客户端解码和状态下发留出余量。
    processors = getattr(os, "process_cpu_count", os.cpu_count)()
    options = "keyint=15:min-keyint=15:scenecut=0:rc-lookahead=0:bframes=0:cutree=0:frame-threads=2"
    if processors and processors > 8:
        options += ":pools=8"
    source = (
        ["-f", "lavfi", "-i", "testsrc2=size=1920x1080:rate=60"]
        if filename == TEST_PATTERN else ["-stream_loop", "-1", "-threads", "2", "-i", filename]
    )
    return [
        "ffmpeg", "-re", *source,
        "-c:v", "libx265", "-preset", "ultrafast", "-x265-params", options,
        "-bsf:v", "hevc_mp4toannexb", "-an", "-flush_packets", "1", "-f", "hevc", "-",
    ]


class VideoStreamer(StreamWorker):
    """向目标 IPv4 地址和 UDP 端口发送主图传，创建后等待网页显式开始。"""

    def __init__(self, target_ip="127.0.0.1", port=3334, video_dir=None):
        super().__init__("VideoStreamer", video_dir, report_directory=True)
        self.target_ip = target_ip
        self.port = port
        self.error = ""
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, _SOCKET_BUFFER_BYTES)

        self.frame_id = 0
        self.packet_fault = ""
        self.last_fault = ""
        self.frame_extractor = HevcAnnexBFrameExtractor()

    def _close_output(self) -> None:
        if self.sock:
            self.sock.close()

    def start_pattern(self):
        self.current_video = TEST_PATTERN
        return self.start_streaming()

    def start_streaming(self) -> bool:
        """仅请求后台转码。文件不可读时返回 False，实际转码失败另见 get_status 的 error。"""
        with self._process_lock:
            if self.is_streaming:
                return True
            if self.current_video != TEST_PATTERN and (not self.current_video or not os.path.isfile(self.current_video)):
                self.error = "请先选择可读取的视频文件。"
                return False
            self.error = ""
            self.last_fault = ""
            self.is_streaming = True
            self.paused = False
        self._log(f"开始推流: {self.current_video}")
        return True

    def stop_streaming(self):
        """停止推流"""
        with self._process_lock:
            self.is_streaming = False
            self.packet_fault = ""
            self.paused = False
        self._stop_ffmpeg()
        self._log("推流已停止")

    def _set_paused(self, paused: bool) -> None:
        with self._process_lock:
            if not self.is_streaming:
                return
            self.paused = paused
        self._log("推流已暂停" if paused else "推流已恢复")

    def pause(self) -> None:
        self._set_paused(True)

    def resume(self) -> None:
        self._set_paused(False)

    def request_fault(self, fault):
        """仅对下一帧多片视频生效，等待期间不叠加第二个故障。"""
        if fault not in FAULT_LABELS:
            raise ValueError("请选择缺片、乱序、重复片或总长冲突")
        with self._process_lock:
            if not self.is_streaming or self.paused:
                raise ValueError("请先开始图传")
            if self.packet_fault:
                raise ValueError("请等待上一帧发出")
            self.packet_fault = fault

    def get_status(self) -> dict:
        """网页读数。frame_id 为下一帧的 16 位编号，停止播放时保留错误说明。"""
        with self._process_lock:
            return {
                "is_streaming": self.is_streaming,
                "paused": self.paused,
                "current_video": os.path.basename(self.current_video) if self.current_video else "",
                "frame_id": self.frame_id,
                "fault": self.packet_fault,
                "lastFault": "正在等待多片帧" if self.packet_fault else self.last_fault,
                "destination": f"{self.target_ip}:{self.port}",
                "error": self.error,
            }

    def _start_ffmpeg(self) -> bool:
        """启动 FFmpeg 进程进行 HEVC 转码"""
        if self.ffmpeg_process:
            self._stop_ffmpeg()

        cmd = hevc_stream_command(self.current_video)

        try:
            with self._process_lock:
                if not self.running or not self.is_streaming:
                    return False
                self.ffmpeg_process = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    bufsize=_PIPE_BUFFER_BYTES,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            self.frame_extractor.reset()
            self._log("FFmpeg HEVC 编码器已启动")
            return True
        except OSError as error:
            self._fail_stream(None, f"无法启动 FFmpeg，请检查安装和 PATH。{error}")
            return False

    def _fail_stream(self, process, detail: str) -> None:
        # 停止后重启时，旧进程的 EOF/异常不能覆盖新一轮状态。
        with self._process_lock:
            if not self.is_streaming or self.ffmpeg_process is not process:
                return
            self.is_streaming = False
            self.packet_fault = ""
            self.paused = False
            self.error = detail
        self._log(detail)
        self._stop_ffmpeg()

    # 旧采样工具也会按秒覆写此间隔。启动时 50 ms 放行，连续满队列按 82、164 ms 放行。
    _PENDING_LIMIT = 2
    _SEND_INTERVAL_LIMIT = 0.050
    _FULL_QUEUE_INTERVAL = 0.082

    def _ready(self, process):
        while self.running and self.is_streaming and self.ffmpeg_process is process:
            if not self.paused:
                return True
            self._stop_event.wait(_PAUSE_WAIT_SEC)
        return False

    def _wait_for_read(self, reading, timeout):
        # Windows 上一次等满可能晚醒一个调度周期。正常读取仍靠完成通知，
        # 留出末尾 25 ms，用短睡眠复查同一次读取，不自旋、不延长截止时间。
        deadline_sec = time.monotonic() + timeout
        coarse_sec = timeout - 0.025
        if coarse_sec > 0 and wait([reading], timeout=coarse_sec).done:
            return True
        while not reading.done():
            remaining_sec = deadline_sec - time.monotonic()
            if remaining_sec <= 0:
                return False
            time.sleep(min(remaining_sec, 0.002))
        return True

    def _read_with_reserve(self, output, reader, queue: VideoQueue):
        # 最多一次在读。操作超时先放行已齐的帧，仍须取回原读取，不能跳过部分 NAL。
        reading = reader.submit(output.read1, _READ_BYTES)
        while queue.frames:
            remaining_sec = queue.deadline_sec - time.monotonic()
            if remaining_sec > 0 and self._wait_for_read(reading, remaining_sec):
                break
            yield queue.frames.popleft()
            queue.after_timeout_send(time.monotonic())
        return reading.result()

    def _frames(self, process, reader):
        queue = VideoQueue(self._SEND_INTERVAL_LIMIT, self._FULL_QUEUE_INTERVAL)
        while self._ready(process):
            if queue.frames:
                data = yield from self._read_with_reserve(process.stdout, reader, queue)
            else:
                data = process.stdout.read1(_READ_BYTES)
            if not self._ready(process):
                return
            frames = self.frame_extractor.push(data) if data else self.frame_extractor.flush()
            for frame in frames:
                if len(queue.frames) == self._PENDING_LIMIT:
                    yield queue.frames.popleft()
                    queue.after_full_queue_send(time.monotonic())
                elif queue.deadline_sec is None:
                    queue.begin_wait(time.monotonic())
                queue.frames.append(frame)
            if not data:
                yield from queue.frames
                return

    def _stream_loop(self):
        """只有原发送线程拆帧、分片和计数。读线程随推流器关闭。"""
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="hevc-read") as reader:
            self._run(reader)

    def _run(self, reader) -> None:
        while self.running:
            if not self.is_streaming or self.paused:
                self._stop_event.wait(_IDLE_WAIT_SEC)
                continue
            if not self.ffmpeg_process and not self._start_ffmpeg():
                continue
            process = self.ffmpeg_process
            if process is not None:
                try:
                    self._send_stream(process, reader)
                except Exception as error:
                    self._fail_stream(process, f"图传发送失败：{error}")

    def _send_stream(self, process, reader) -> None:
        sent_frame = False
        for frame in self._frames(process, reader):
            if not self._ready(process):
                return
            self._send_frame(frame)
            sent_frame = True

        if not self._ready(process):
            return
        code = process.wait(timeout=_ENCODER_WAIT_SEC)
        if code:
            self._fail_stream(process, f"FFmpeg 未能完成视频转码（退出码 {code}），请检查视频文件。")
        elif not sent_frame:
            self._fail_stream(process, "FFmpeg 没有输出视频帧，请检查视频文件。")
        else:
            self._stop_ffmpeg()

    def _send_frame(self, data: bytes) -> None:
        # 一个访问单元共用一个帧号，分片序号由协议发送器逐帧从 0 编起。
        with self._process_lock:
            frame_id = self.frame_id
            self.frame_id = (frame_id + 1) % FRAME_ID_MODULUS
            fault = self.packet_fault if len(data) > SLICE_DATA_BYTES else ""
            if fault:
                self.packet_fault = ""
        count, _ = send_video_frame(self.sock, (self.target_ip, self.port), frame_id, data, fault=fault)
        if fault:
            with self._process_lock:
                self.last_fault = f"已在第 {frame_id} 帧注入{FAULT_LABELS[fault]}，后续帧恢复正常。"
        if frame_id % _LOG_INTERVAL_FRAMES == 0:
            self._log(f"已发送帧 {frame_id}, 大小 {len(data)}B, 分片 {count}")
