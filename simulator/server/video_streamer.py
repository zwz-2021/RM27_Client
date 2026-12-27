# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""主图传开发源。FFmpeg 输出 HEVC，按官方 8 字节分片头发送到客户端。"""

import os
import socket
import subprocess
import threading
import time
from collections import deque
from concurrent.futures import ThreadPoolExecutor, wait

from .hevc_annexb import HevcAnnexBFrameExtractor
from .video_datagrams import send_video_frame
from .video_source import VideoSource


def hevc_stream_command(filename):
    """网页模拟器播放本地录像时实际启动的转码命令。"""
    # 在多核机器上限制编码线程池，给解码、状态下发和界面刷新留出余量。
    # 可用逻辑处理器数较少或未知时继续由编码器自动选择。
    processors = getattr(os, "process_cpu_count", os.cpu_count)()
    pool = ":pools=8" if processors and processors > 8 else ""
    # FFmpeg 命令: 读取视频 -> HEVC 编码 -> 输出原始 HEVC 流到 stdout
    # 增加 Annex B 格式支持 (bsf hevc_mp4toannexb) 确保码流包含必要头信息
    return [
        "ffmpeg",
        "-re",                       # 按原始帧率读取
        "-stream_loop", "-1",        # 循环播放
        # Limit frames held by the input decoder when the recording loops.
        "-threads", "2",
        "-i", filename,
        "-c:v", "libx265",           # HEVC 编码
        "-preset", "ultrafast",      # 最快编码速度
        # 本机 x265 的 zerolatency 会强制单帧编码。保留无前瞻、无 B 帧，
        # 仅让两帧并行，避免一圈回放中转码跟不上 1080p60 输入。
        "-x265-params", "keyint=15:min-keyint=15:scenecut=0:rc-lookahead=0:bframes=0:cutree=0:frame-threads=2" + pool,
        "-bsf:v", "hevc_mp4toannexb", # 强制转换为 Annex B 格式 (包含 VPS/SPS/PPS)
        "-an",                       # 禁用音频
        "-flush_packets", "1",
        "-f", "hevc",                # 输出格式为原始 HEVC
        "-"                          # 输出到 stdout
    ]


class VideoStreamer(VideoSource):
    """向目标 IPv4 地址和 UDP 端口发送主图传，创建后等待网页显式开始。"""

    def __init__(self, target_ip="127.0.0.1", port=3334, video_dir=None):
        super().__init__("VideoStreamer", video_dir, report_directory=True)
        self.target_ip = target_ip
        self.port = port
        self.is_streaming = False  # 是否正在推流
        self.running = False  # 后台线程运行标志
        self._worker = None
        self._stop_event = threading.Event()
        self.paused = False  # 暂停状态
        self.error = ""

        # FFmpeg 进程
        self.ffmpeg_process = None
        self._process_lock = threading.Lock()

        # UDP 套接字
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, 1024 * 1024)

        # 帧计数器
        self.frame_id = 0
        self.frame_extractor = HevcAnnexBFrameExtractor()

    def start(self):
        """
        启动后台线程 (但不开始推流)
        推流需要调用 start_streaming()
        """
        if self.running:
            return
        self._stop_event.clear()
        self.running = True
        self._worker = threading.Thread(target=self._stream_loop, daemon=True)
        self._worker.start()
        self._log("后台线程已启动 (等待开始推流指令)")

    def stop(self):
        """停止推流并关闭资源"""
        self.running = False
        self._stop_event.set()
        self.stop_streaming()
        if self._worker is not None and self._worker is not threading.current_thread():
            self._worker.join(timeout=2)
        if self.sock:
            self.sock.close()
        self._log("推流器已完全停止")

    def start_streaming(self):
        """开始推流 (由 Web 界面手动触发)"""
        with self._process_lock:
            if self.is_streaming:
                return True
            if not self.current_video or not os.path.isfile(self.current_video):
                self.error = "请先选择可读取的视频文件。"
                return False
            self.error = ""
            self.is_streaming = True
            self.paused = False
        self._log(f"开始推流: {self.current_video}")
        return True

    def stop_streaming(self):
        """停止推流"""
        with self._process_lock:
            self.is_streaming = False
            self.paused = False
        self._stop_ffmpeg()
        self._log("推流已停止")

    def pause(self):
        """暂停推流"""
        with self._process_lock:
            if not self.is_streaming:
                return
            self.paused = True
        self._log("推流已暂停")

    def resume(self):
        """恢复推流"""
        with self._process_lock:
            if not self.is_streaming:
                return
            self.paused = False
        self._log("推流已恢复")

    def get_status(self):
        """获取当前状态"""
        with self._process_lock:
            return {
                "is_streaming": self.is_streaming,
                "paused": self.paused,
                "current_video": os.path.basename(self.current_video) if self.current_video else "",
                "frame_id": self.frame_id,
                "error": self.error,
            }

    def _start_ffmpeg(self):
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
                    bufsize=10**6,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            self.frame_extractor.reset()
            self._log("FFmpeg HEVC 编码器已启动")
            return True
        except OSError as error:
            self._fail_stream(None, f"无法启动 FFmpeg，请检查安装和 PATH。{error}")
            return False

    def _fail_stream(self, process, detail):
        # 停止后重启时，旧进程的 EOF/异常不能覆盖新一轮状态。
        with self._process_lock:
            if not self.is_streaming or self.ffmpeg_process is not process:
                return
            self.is_streaming = False
            self.paused = False
            self.error = detail
        self._log(detail)
        self._stop_ffmpeg()

    def _stop_ffmpeg(self):
        """停止 FFmpeg 进程并回收 stdout。"""
        with self._process_lock:
            process = self.ffmpeg_process
            self.ffmpeg_process = None
        if process is not None:
            try:
                if process.poll() is None:
                    process.terminate()
                try:
                    process.wait(timeout=2)
                except subprocess.TimeoutExpired:
                    process.kill()
                    process.wait(timeout=2)
            finally:
                if process.stdout:
                    process.stdout.close()
            self._log("FFmpeg 进程已停止")

    # 第三份就绪立即发最早一份。启动时每 50 ms 兜底放行一份。
    # 进入连续发送后若已留足两份，按第 82、164 ms 放行。
    # 以同一起点计时，第一份唤醒稍晚不会再把第二份顺延。
    _PENDING_LIMIT = 2
    _SEND_INTERVAL_LIMIT = 0.050
    _FULL_QUEUE_INTERVAL = 0.082

    def _ready(self, process):
        while self.running and self.is_streaming and self.ffmpeg_process is process:
            if not self.paused:
                return True
            self._stop_event.wait(0.05)
        return False

    def _wait_for_read(self, reading, timeout):
        # Windows 上一次等满可能晚醒一个调度周期。正常读取仍靠完成通知，
        # 留出末尾 25 ms，用短睡眠复查同一次读取，不自旋、不延长截止时间。
        deadline = time.monotonic() + timeout
        coarse = timeout - 0.025
        if coarse > 0 and wait([reading], timeout=coarse).done:
            return True
        while not reading.done():
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                return False
            time.sleep(min(remaining, 0.002))
        return True

    def _frames(self, process, reader):
        pending = deque()
        deadline = second_deadline = None
        sent = False
        while self._ready(process):
            if not pending:
                data = process.stdout.read1(64 * 1024)
            else:
                # 最多一次在读。超时仍取回同一次读取，不能跳过部分 NAL。
                reading = reader.submit(process.stdout.read1, 64 * 1024)
                while pending:
                    remaining = deadline - time.monotonic()
                    if remaining > 0 and self._wait_for_read(reading, remaining):
                        break
                    yield pending.popleft()
                    sent = True
                    deadline = (second_deadline if second_deadline is not None and pending
                                else time.monotonic() + self._SEND_INTERVAL_LIMIT)
                    second_deadline = None
                data = reading.result()
            if not self._ready(process):
                return
            frames = self.frame_extractor.push(data) if data else self.frame_extractor.flush()
            for frame in frames:
                if len(pending) == self._PENDING_LIMIT:
                    yield pending.popleft()
                    now = time.monotonic()
                    if sent:
                        deadline = now + self._FULL_QUEUE_INTERVAL
                        second_deadline = now + 2 * self._FULL_QUEUE_INTERVAL
                    else:
                        deadline = now + self._SEND_INTERVAL_LIMIT
                    sent = True
                elif deadline is None:
                    deadline = time.monotonic() + self._SEND_INTERVAL_LIMIT
                pending.append(frame)
            if not data:
                yield from pending
                return

    def _stream_loop(self):
        """只有原发送线程拆帧、分片和计数。读线程随推流器关闭。"""
        with ThreadPoolExecutor(max_workers=1, thread_name_prefix="hevc-read") as reader:
            self._run(reader)

    def _run(self, reader):
        while self.running:
            # 等待开始推流
            if not self.is_streaming:
                self._stop_event.wait(0.1)
                continue

            # 暂停状态
            if self.paused:
                self._stop_event.wait(0.1)
                continue

            if not self.ffmpeg_process and not self._start_ffmpeg():
                continue
            process = self.ffmpeg_process
            if process is None:
                continue
            try:
                sent_frame = False
                for frame in self._frames(process, reader):
                    if not self._ready(process):
                        break
                    self._send_frame(frame)
                    sent_frame = True

                if not self._ready(process):
                    continue
                code = process.wait(timeout=2)
                if code:
                    self._fail_stream(process, f"FFmpeg 未能完成视频转码（退出码 {code}），请检查视频文件。")
                elif not sent_frame:
                    self._fail_stream(process, "FFmpeg 没有输出视频帧，请检查视频文件。")
                else:
                    self._stop_ffmpeg()
            except Exception as e:
                self._fail_stream(process, f"图传发送失败：{e}")

    def _send_frame(self, data):
        frame_id = self.frame_id
        self.frame_id = (self.frame_id + 1) % 65536
        count, _ = send_video_frame(self.sock, (self.target_ip, self.port), frame_id, data)

        if frame_id % 60 == 0:
            self._log(f"已发送帧 {frame_id}, 大小 {len(data)}B, 分片 {count}")
