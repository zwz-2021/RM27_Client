# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""工业相机调试工具。旧 H.264 分片样例不定义 RM27 的队内载荷。"""

import os
import subprocess

from . import camera_encoder
from .custom_byte_block import MAX_DATA_BYTES, validate_data
from .stream_worker import StreamWorker


_PROBE_TIMEOUT_SEC = 8
_PROBE_EXIT_TIMEOUT_SEC = 2
_PIPE_BUFFER_BYTES = 1_000_000
_READ_BYTES = 4096
_IDLE_WAIT_SEC = 0.1
_ERROR_WAIT_SEC = 1
_PACKET_ID_MODULUS = 1 << 8
_LOG_INTERVAL_FRAGMENTS = 200


class IndustrialCameraStreamer(StreamWorker):
    """旧面板用 MQTT 传送独立视频样例，不占主图传 UDP 端口。"""

    # 分片大小不含末尾的 1 字节序号。
    FRAGMENT_SIZE = MAX_DATA_BYTES - 1

    ENCODER_CANDIDATES = camera_encoder.ENCODER_CANDIDATES
    _has_idr = staticmethod(camera_encoder.has_idr)

    def __init__(self, mqtt_publisher, video_dir=None, fragment_size=None, log_callback=None):
        """fragment_size 以字节计。日志回调接收来源、内容和类别。"""
        super().__init__("IndustrialCameraStreamer", video_dir, log_callback)
        self.mqtt_publisher = mqtt_publisher
        self.fragment_size = self._normalize_fragment_size(fragment_size)

        # 旧样例以 1 字节序号区分分片。
        self.packet_id = 0

        # 选定的编码器 (首次推流时探测确定)
        self._chosen_encoder = None  # (encoder_name, extra_args)

    @classmethod
    def _normalize_fragment_size(cls, fragment_size):
        """规范化分片大小，避免非法值破坏 CustomByteBlock 分片。"""
        try:
            value = int(fragment_size) if fragment_size is not None else cls.FRAGMENT_SIZE
        except (TypeError, ValueError, OverflowError):
            value = cls.FRAGMENT_SIZE
        # 只限制切片步长，不截断已经拼好的载荷。
        return min(cls.FRAGMENT_SIZE, max(1, value))

    def start_streaming(self) -> bool:
        """文件和发布器就绪时请求后台推流，失败返回 False 并记录原因。"""
        if not self.current_video:
            self._log("错误: 未设置视频源")
            return False

        if not os.path.exists(self.current_video):
            self._log(f"错误: 视频文件不存在: {self.current_video}")
            return False

        if not self.mqtt_publisher:
            self._log("错误: MQTT publisher 不可用，无法推流")
            return False

        self.is_streaming = True
        self.paused = False
        self._log(f"开始推流: {self.current_video}")
        return True

    def stop_streaming(self) -> None:
        """停止推流"""
        self.is_streaming = False
        self._stop_ffmpeg()
        self._log("推流已停止")

    def pause(self) -> None:
        """暂停推流"""
        self.paused = True
        self._log("推流已暂停")

    def resume(self) -> None:
        """恢复推流"""
        self.paused = False
        self._log("推流已恢复")

    def get_status(self) -> dict:
        """获取当前状态。frame_id 用 packet_id (0..255) 供 UI 显示递增计数。"""
        return {
            "is_streaming": self.is_streaming,
            "paused": self.paused,
            "current_video": os.path.basename(self.current_video) if self.current_video else "",
            "frame_id": self.packet_id,
        }

    def _probe_encoder(self, encoder, options) -> bool | None:
        """返回是否实际产生 IDR。取消、缺少 FFmpeg 或超时返回 None。"""
        args = camera_encoder.command(self.current_video, encoder, options, probe=True)
        process = None
        try:
            with self._process_lock:
                if not self.running or not self.is_streaming:
                    return None
                process = subprocess.Popen(
                    args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
                self._probe_process = process
            data, _ = process.communicate(timeout=_PROBE_TIMEOUT_SEC)
            return process.returncode == 0 and self._has_idr(data)
        except FileNotFoundError:
            return None
        except subprocess.TimeoutExpired:
            process.kill()
            process.communicate(timeout=_PROBE_EXIT_TIMEOUT_SEC)
            return None
        except (OSError, ValueError):
            if not self.running or not self.is_streaming:
                return None
            raise
        finally:
            # 停止命令可以终止此进程，但读管道由当前探测线程关闭。
            with self._process_lock:
                if self._probe_process is process:
                    self._probe_process = None
            if process is not None and process.stdout:
                process.stdout.close()

    def _choose_encoder(self) -> None:
        """按候选顺序选择首个能输出 IDR 的编码器，保留旧工具的首项回退。"""
        for encoder, options in self.ENCODER_CANDIDATES:
            if not self.running or not self.is_streaming:
                return
            supported = self._probe_encoder(encoder, options)
            if not self.running or not self.is_streaming:
                return
            if supported:
                self._chosen_encoder = (encoder, options)
                self._log(f"选定编码器: {encoder} (探测到 IDR)")
                return
            if supported is False:
                self._log(f"编码器 {encoder} 不可用或未产出 IDR，跳过")
        self._chosen_encoder = self.ENCODER_CANDIDATES[0]
        self._log(f"警告: 未找到能产 IDR 的编码器，兜底用 {self._chosen_encoder[0]}")

    def _start_ffmpeg(self) -> bool:
        if self.ffmpeg_process:
            self._stop_ffmpeg()
        if self._chosen_encoder is None:
            self._choose_encoder()
        if self._chosen_encoder is None or not self.running or not self.is_streaming:
            return False

        encoder, options = self._chosen_encoder
        args = camera_encoder.command(self.current_video, encoder, options, probe=False)
        try:
            with self._process_lock:
                if not self.running or not self.is_streaming:
                    return False
                self.ffmpeg_process = subprocess.Popen(
                    args, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                    bufsize=_PIPE_BUFFER_BYTES, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
                )
            self._log(f"FFmpeg H.264 编码器已启动 ({encoder})")
            return True
        except FileNotFoundError:
            self._log("错误: FFmpeg 未安装或不在 PATH 中")
        except Exception as error:
            self._log(f"启动 FFmpeg 失败: {error}")
        return False

    def _stream_loop(self) -> None:
        """暂停保留不满一片的尾部，重新启动编码器时丢弃上一个进程的尾部。"""
        buffer = bytearray()
        fragments = 0
        while self.running:
            if not self.is_streaming:
                self._stop_event.wait(_IDLE_WAIT_SEC)
                buffer.clear()
                fragments = 0
                continue
            if self.paused:
                self._stop_event.wait(_IDLE_WAIT_SEC)
                continue
            if not self.ffmpeg_process:
                if not self._start_ffmpeg():
                    self.is_streaming = False
                    continue
                buffer.clear()
                fragments = 0

            try:
                process = self.ffmpeg_process
                if process is None:
                    continue
                data = process.stdout.read(_READ_BYTES)
                if not self.running or not self.is_streaming:
                    continue
                if not data:
                    self._finish_input(buffer)
                    continue

                buffer.extend(data)
                submitted = self._drain_ready_fragments(buffer)
                fragments += submitted
                if submitted and fragments % _LOG_INTERVAL_FRAGMENTS == 0:
                    self._log(
                        f"已提交分片 {fragments}, packetId={self.packet_id}, fragment_size={self.fragment_size}"
                    )
            except Exception as error:
                if self.running and self.is_streaming:
                    self._log(f"推流错误: {error}")
                self._stop_ffmpeg()
                self._stop_event.wait(_ERROR_WAIT_SEC)

    def _finish_input(self, buffer: bytearray) -> None:
        self._log("FFmpeg 输出结束，重启...")
        if buffer:
            self._send_fragment(bytes(buffer))
            buffer.clear()
        self._stop_ffmpeg()

    def _drain_ready_fragments(self, buffer: bytearray) -> int:
        """就地消费完整分片，仅保留不足一片的尾部，返回提交成功的片数。"""
        count = 0
        while len(buffer) >= self.fragment_size:
            chunk = bytes(buffer[:self.fragment_size])
            del buffer[:self.fragment_size]
            if self._send_fragment(chunk):
                count += 1
        return count

    def _build_custom_byte_payload(self, h264_chunk: bytes) -> bytes:
        """片尾一个字节为旧相机演示序号，不属于 RM27 通用消息头。"""
        data = h264_chunk + bytes([self.packet_id])
        validate_data(data)
        return data

    def _send_fragment(self, h264_chunk: bytes) -> bool:
        """返回发布器的提交结果。即使未入队，下一片也使用新序号，不能伪装连续。"""
        data = self._build_custom_byte_payload(h264_chunk)
        submitted = self.mqtt_publisher is not None and self.mqtt_publisher.publish_custom_byte_block(data)
        self.packet_id = (self.packet_id + 1) % _PACKET_ID_MODULUS
        return submitted
