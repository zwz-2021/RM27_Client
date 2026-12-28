# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""网页视频上传、视频源选择与推流操作。编码和发包由各推流器处理。"""

import os
import shutil
from pathlib import Path

from fastapi import FastAPI, File, HTTPException, UploadFile

from .simulator_services import SimulatorServices


_SIMULATOR_ROOT = Path(__file__).resolve().parents[1]


def _save_video(directory: Path, file: UploadFile) -> Path:
    # 浏览器可能带来另一系统的路径，只取文件名，目录由推流器提供。
    filename = Path((file.filename or "").replace("\\", "/")).name
    if filename in {"", ".", ".."}:
        raise HTTPException(status_code=400, detail="Invalid video filename")
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / filename
    with target.open("wb") as output:
        shutil.copyfileobj(file.file, output)
    return target


def _display_path(target: Path) -> str:
    try:
        return os.path.relpath(target, _SIMULATOR_ROOT)
    except ValueError:
        # Windows 上视频目录和模拟器可以位于不同的卷。
        return os.path.abspath(target)


def register_video_upload(app: FastAPI, lab, sio, console) -> None:
    """注册 /upload。使用请求到达时的推流器，保留 HTTP 状态与旧网页的错误键。"""

    @app.post("/upload")
    async def upload_video(file: UploadFile = File(...)):
        try:
            directory = Path(lab.active.video_streamer.video_resource_path)
            target = _save_video(directory, file)
            # 页面用 update 整体替换状态，不能只返回视频列表。
            await sio.emit("update", console.snapshot())
            return {"info": f"文件 '{target.name}' 已保存至 '{_display_path(target)}'"}
        except HTTPException:
            raise
        except Exception as error:
            return {"error": str(error)}


def _control(streamer, action) -> None:
    if action == "start":
        if not streamer.start_streaming():
            raise ValueError("请先选择可读取的本机视频")
    elif action == "pause":
        streamer.pause()
    elif action == "resume":
        streamer.resume()
    elif action == "stop":
        streamer.stop_streaming()


def apply_video_command(services: SimulatorServices, cmd, data: dict) -> dict | None:
    streamer = services.video_streamer
    if cmd in ("set_video", "set_custom_url"):
        if streamer.is_streaming:
            raise ValueError("请先停流，再切换视频")
        value = data.get("filename" if cmd == "set_video" else "url")
        if not isinstance(value, str) or not value.strip() or not streamer.set_video_file(value.strip()):
            raise ValueError("未找到可读取的本机视频")
    elif cmd == "video_fault":
        streamer.request_fault(data.get("fault"))
    elif cmd == "video_control":
        action = data.get("action")
        if action not in ("pattern", "start", "stop", "pause", "resume"):
            raise ValueError("未知图传操作")
        if action == "pattern":
            if streamer.is_streaming:
                raise ValueError("请先停流，再启动测试图")
            streamer.start_pattern()
        else:
            _control(streamer, action)
    else:
        return None
    return {}
