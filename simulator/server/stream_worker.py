# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""模拟推流的线程与子进程归属。编码器参数和发包由各路推流器处理。"""

import subprocess
import threading
from abc import ABC, abstractmethod

from .video_source import VideoSource


_PROCESS_WAIT_SEC = 2
_THREAD_JOIN_SEC = 2


def stop_stream_process(process: subprocess.Popen, *, close_output: bool) -> None:
    """停止已启动的编码器或探测进程。只有管道的拥有方负责关闭输出。"""
    try:
        if process.poll() is None:
            process.terminate()
        try:
            process.wait(timeout=_PROCESS_WAIT_SEC)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait(timeout=_PROCESS_WAIT_SEC)
    finally:
        if close_output and process.stdout:
            process.stdout.close()


class StreamWorker(VideoSource, ABC):
    """每路视频独占一个后台线程。停止播放可再次选源，停止服务才回收线程和输出资源。"""

    def __init__(self, name, video_dir, log_callback=None, *, report_directory=False):
        super().__init__(name, video_dir, log_callback, report_directory=report_directory)
        self.running = False
        self.is_streaming = False
        self.paused = False
        self._worker = None
        self._stop_event = threading.Event()
        self._process_lock = threading.Lock()
        self.ffmpeg_process = None
        self._probe_process = None

    def start(self) -> None:
        """启动等待线程，收到网页的开始命令后才转码。"""
        if self.running:
            return
        self._stop_event.clear()
        self.running = True
        self._worker = threading.Thread(target=self._stream_loop, daemon=True)
        self._worker.start()
        self._log("后台线程已启动 (等待开始推流指令)")

    def stop(self) -> None:
        """由服务关闭路径调用。先唤醒等待并结束转码，再等线程退出，避免等待被管道阻塞。"""
        self.running = False
        self._stop_event.set()
        self.stop_streaming()
        if self._worker is not None and self._worker is not threading.current_thread():
            self._worker.join(timeout=_THREAD_JOIN_SEC)
        self._close_output()
        self._log("推流器已完全停止")

    def _stop_ffmpeg(self) -> None:
        # 锁内只交接进程归属。锁外等待，避免和读线程的清理互相阻塞。
        with self._process_lock:
            encoder, probe = self.ffmpeg_process, self._probe_process
            self.ffmpeg_process = None
            self._probe_process = None
        for process in (encoder, probe):
            if process is not None:
                # 探测线程的 communicate 仍持有输出管道，由它在退出时关闭。
                stop_stream_process(process, close_output=process is not probe)
                self._log("FFmpeg 进程已停止")

    def _close_output(self) -> None:
        """只回收推流器独占的输出资源，借用的 MQTT 发布器随服务统一关闭。"""

    @abstractmethod
    def _stream_loop(self) -> None:
        """后台线程入口。"""

    @abstractmethod
    def stop_streaming(self) -> None:
        """停止当前播放，保留后台线程。"""
