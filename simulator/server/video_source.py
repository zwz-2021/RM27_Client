# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""两路模拟推流器共用本地媒体搜索规则，各自保留当前文件和日志回调。"""

import json
import os
from pathlib import Path


_DEFAULT_DIRECTORY = "resources/videos"
_VIDEO_SUFFIXES = (".mp4", ".avi", ".mov", ".mkv", ".hevc", ".h265")


class VideoSource:
    """在控制台线程选源。文件名供下一次启动使用，不在此处替换运行中的转码进程。"""

    def __init__(self, name: str, video_dir=None, log_callback=None, *, report_directory=False):
        self._source_name = name
        self.log_callback = log_callback
        self.script_dir = Path(__file__).resolve().parent
        self.project_root = self.script_dir.parent
        self.config_path = self.script_dir / "config.json"
        self.video_dir = self._resolve_path(video_dir or _DEFAULT_DIRECTORY)
        self.video_resource_path = self._resolve_path(_DEFAULT_DIRECTORY)
        self.current_video = ""
        self._load_config(report_directory)

    def _log(self, message: str) -> None:
        print(f"[{self._source_name}] {message}")
        if self.log_callback:
            self.log_callback(self._source_name, message, "video")

    def _load_config(self, report_directory: bool) -> None:
        try:
            if not self.config_path.exists():
                return
            config = json.loads(self.config_path.read_text(encoding="utf-8"))
            if "video_resource_path" in config:
                self.video_resource_path = self._resolve_path(config["video_resource_path"])
                if report_directory:
                    print(f"[{self._source_name}] 已加载视频资源路径: {self.video_resource_path}")
        except (OSError, TypeError, ValueError, RuntimeError) as error:
            print(f"[{self._source_name}] 加载配置文件失败: {error}")

    def _resolve_path(self, input_path, base_dir=None) -> str:
        if not input_path:
            return ""
        path = Path(str(input_path)).expanduser()
        if path.is_absolute():
            return str(path)
        for directory in (base_dir, self.project_root, self.script_dir):
            if directory and (Path(directory) / path).exists():
                return str((Path(directory) / path).resolve())
        # 上传目录可以尚未创建，相对路径始终以模拟器目录为基准。
        return str((self.project_root / path).resolve())

    def set_video_file(self, filename) -> bool:
        """按资源目录、模拟器根目录、脚本目录及备用目录查找。找不到时保留之前的选择。"""
        name = (filename or "").strip()
        for directory in (self.video_resource_path, self.video_dir):
            path = self._resolve_path(name, directory)
            if os.path.exists(path):
                self.current_video = path
                self._log(f"视频源已设置: {path}")
                return True
        self._log(f"未找到视频文件: {filename}")
        return False

    def get_available_videos(self) -> list[str]:
        """每次重扫以反映网页上传。列表按文件名去重，实际路径在选择时解析。"""
        directories = {self._resolve_path(_DEFAULT_DIRECTORY), self.video_dir, self.video_resource_path}
        names = set()
        for directory in directories:
            if directory and os.path.isdir(directory):
                names.update(name for name in os.listdir(directory) if name.endswith(_VIDEO_SUFFIXES))
        return list(names)
