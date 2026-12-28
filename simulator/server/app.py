#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""RM27 客户端联测服务的 HTTP 与 Socket.IO 入口。"""

import asyncio
from contextlib import asynccontextmanager
from pathlib import Path

import socketio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .console_status import ConsoleStatus
from .referee_commands import register_console_commands
from .simulation_control import SimulationControl
from .simulator_services import ClientLab
from .video_commands import register_video_upload


def create_app(args):
    """装配一个独立应用。导入模块和创建应用时均不启动网络收发。"""
    lab = ClientLab(args)

    @asynccontextmanager
    async def lifespan(application):
        tasks = []
        try:
            await lab.start()
            tasks.append(asyncio.create_task(console.broadcast()))
            tasks.append(asyncio.create_task(simulation.broadcast()))
            yield
        finally:
            await lab.stop(sio, tasks)

    sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")
    app = FastAPI(title="RM27 客户端测试台", lifespan=lifespan)
    app.state.simulator = lab.active
    app.state.lab = lab
    console = ConsoleStatus(lab, sio)
    console.register(app, args)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_video_upload(app, lab, sio, console)
    simulation = SimulationControl(lab, sio, console)
    sio.on("simulation_control", handler=simulation.handle)
    register_console_commands(sio, lab, console, simulation)

    # 根路径最后挂载，避免遮住上传和健康检查接口。
    static_dir = Path(__file__).with_name("static")
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
    socket_app = socketio.ASGIApp(sio, app)
    socket_app.fastapi_app = app
    return socket_app
