# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""工业相机调试工具。旧 H.264 分片样例不定义 RM27 的队内载荷。"""

import os
import subprocess
import time

from . import camera_encoder
from .stream_worker import StreamWorker


_PROBE_TIMEOUT_SEC = 8
_PROBE_EXIT_TIMEOUT_SEC = 2
_PIPE_BUFFER_BYTES = 1_000_000


class IndustrialCameraStreamer(StreamWorker):
    """旧面板用 MQTT 传送独立视频样例，不占主图传 UDP 端口。"""

    # 分片大小不含末尾的 1 字节序号。
    FRAGMENT_SIZE = 300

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
        except (TypeError, ValueError):
            value = cls.FRAGMENT_SIZE
        return max(1, value)

    def start_streaming(self):
        """开始推流 (由 Web 界面手动触发)"""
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

    def stop_streaming(self):
        """停止推流"""
        self.is_streaming = False
        self._stop_ffmpeg()
        self._log("推流已停止")

    def pause(self):
        """暂停推流"""
        self.paused = True
        self._log("推流已暂停")

    def resume(self):
        """恢复推流"""
        self.paused = False
        self._log("推流已恢复")

    def get_status(self):
        """获取当前状态。frame_id 用 packet_id (0..255) 供 UI 显示递增计数。"""
        return {
            "is_streaming": self.is_streaming,
            "paused": self.paused,
            "current_video": os.path.basename(self.current_video) if self.current_video else "",
            "frame_id": self.packet_id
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

    def _stream_loop(self):
        """推流主循环：读 ffmpeg stdout，切成协议分片，追加 packetId 发 MQTT"""
        buffer = bytearray()
        fragments_sent = 0  # 本次推流已发分片数 (用于周期日志)

        while self.running:
            # 等待开始推流
            if not self.is_streaming:
                self._stop_event.wait(0.1)
                buffer.clear()
                fragments_sent = 0
                continue

            # 暂停状态 (不停 ffmpeg，与 VideoStreamer 行为一致)
            if self.paused:
                self._stop_event.wait(0.1)
                continue

            # 启动 FFmpeg (如果尚未启动)
            if not self.ffmpeg_process:
                if not self._start_ffmpeg():
                    self.is_streaming = False
                    continue
                buffer.clear()
                fragments_sent = 0

            try:
                process = self.ffmpeg_process
                if process is None:
                    continue
                data = process.stdout.read(4096)
                if not self.running or not self.is_streaming:
                    continue

                if not data:
                    self._log("FFmpeg 输出结束，重启...")
                    # 发送缓存中的剩余数据
                    if buffer:
                        self._send_fragment(bytes(buffer))
                        fragments_sent += 1
                        buffer.clear()
                    self._stop_ffmpeg()
                    continue

                buffer.extend(data)
                fragments_sent += self._drain_ready_fragments(buffer)
                if fragments_sent > 0 and fragments_sent % 200 == 0:
                    self._log(
                        f"已发送分片 {fragments_sent}, packetId={self.packet_id}, "
                        f"fragment_size={self.fragment_size}"
                    )

            except Exception as e:
                if self.running and self.is_streaming:
                    self._log(f"推流错误: {e}")
                self._stop_ffmpeg()
                self._stop_event.wait(1)

    def _drain_ready_fragments(self, buffer: bytearray) -> int:
        """
        按当前 fragment_size 从缓存中切出可发送分片。

        返回值为本轮实际发送的分片数，便于状态统计与单元测试。
        """
        sent = 0
        while len(buffer) >= self.fragment_size:
            chunk = bytes(buffer[:self.fragment_size])
            del buffer[:self.fragment_size]
            self._send_fragment(chunk)
            sent += 1
        return sent

    def _build_custom_byte_payload(self, h264_chunk: bytes) -> bytes:
        """
        将 H.264 裸片段反向封装成客户端解码链期望的 CustomByteBlock.data。

        格式:
            [H.264 Annex-B 分片字节] + [1 字节 packetId]
        """
        return h264_chunk + bytes([self.packet_id])

    def _send_fragment(self, h264_chunk: bytes):
        """
        发送一个分片: [h264_chunk] + [packetId 字节]

        客户端 feedH264Frame 取 data.back() 当 packetId，data.left(size-1) 交 H264Decoder。
        """
        data = self._build_custom_byte_payload(h264_chunk)
        if self.mqtt_publisher:
            self.mqtt_publisher.publish_custom_byte_block(data)
        self.packet_id = (self.packet_id + 1) % 256
