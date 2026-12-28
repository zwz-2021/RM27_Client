#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""RM27 开发模拟器的 FastAPI 与 Socket.IO 入口，保留旧版工具兼容。"""

import asyncio
import os
from contextlib import asynccontextmanager
from pathlib import Path

import socketio
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .console_status import ConsoleStatus
from .industrial_camera_streamer import IndustrialCameraStreamer
from .match_simulation_engine import MatchSimulationEngine
from .mqtt_publisher import MQTTPublisher
from .referee_commands import register_console_commands
from .simulation_control import SimulationControl
from .simulator_services import SimulatorServices
from .state_manager import StateManager
from .udp_receiver import UDPReceiver
from .udp_sender import UDPSender
from .video_commands import register_video_upload
from .video_streamer import VideoStreamer


def _prepare_services(resources: SimulatorServices, args) -> None:
    """逐项登记已创建的组件，后续初始化失败时也能逐项回收。"""
    state = resources.state_manager
    resources.mqtt_publisher = MQTTPublisher(
        state,
        broker_host=args.mqtt_host,
        broker_port=args.mqtt_port,
        current_robot_id=args.current_robot_id,
        client_id=f"rm27_simulator_{os.getpid()}",
    )
    resources.video_streamer = VideoStreamer(target_ip=args.target_ip)
    resources.industrial_camera_streamer = IndustrialCameraStreamer(mqtt_publisher=resources.mqtt_publisher)
    if args.enable_udp_sender:
        resources.udp_sender = UDPSender(state, host=args.target_ip, current_robot_id=args.current_robot_id)
    if args.enable_receiver:
        resources.udp_receiver = UDPReceiver(state, host=args.web_host)


def create_app(args):
    """装配一个独立应用。导入模块和创建应用时均不启动网络收发。"""
    state_manager = StateManager(enable_udp_warnings=args.enable_udp_sender)
    state_manager.select_robot(args.current_robot_id)
    match_simulation_engine = MatchSimulationEngine(state_manager)
    resources = SimulatorServices(state_manager, match_simulation_engine)

    @asynccontextmanager
    async def lifespan(application):
        tasks = []
        try:
            _prepare_services(resources, args)
            await resources.start()
            tasks.append(asyncio.create_task(console.broadcast()))
            tasks.append(asyncio.create_task(simulation.broadcast()))
            yield
        finally:
            try:
                if resources.mqtt_publisher:
                    resources.mqtt_publisher.close_buff_stream()
                    resources.mqtt_publisher.close_custom_byte_stream()
            finally:
                await resources.stop(sio, tasks)

    sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")
    app = FastAPI(title="RM27 basic data simulator (legacy tools retained)", lifespan=lifespan)
    app.state.simulator = resources
    console = ConsoleStatus(resources, sio)
    console.register(app, args)
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    register_video_upload(app, resources, sio, console)
    simulation = SimulationControl(resources, sio, console)
    sio.on("simulation_control", handler=simulation.handle)
    register_console_commands(sio, resources, console, simulation, args)

    # 根路径最后挂载，避免遮住上传和健康检查接口。
    static_dir = Path(__file__).with_name("static")
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
    socket_app = socketio.ASGIApp(sio, app)
    socket_app.fastapi_app = app
    return socket_app
