# SPDX-License-Identifier: MIT
"""RM27 联测资源。每个接入编号只创建一套服务，网页只控制当前选中的一套。"""

from __future__ import annotations

import asyncio
import logging
import os
from dataclasses import dataclass
from uuid import uuid4

from .match_simulation_engine import MatchSimulationEngine
from .mqtt_publisher import MQTTPublisher
from .roster import CLIENT_IDS
from .seat_broker import ClientListener, SeatBroker
from .state_manager import StateManager
from .video_streamer import VideoStreamer


LOGGER = logging.getLogger(__name__)


@dataclass
class SimulatorServices:
    state_manager: StateManager
    match_simulation_engine: MatchSimulationEngine
    mqtt_publisher: MQTTPublisher | None = None
    video_streamer: VideoStreamer | None = None
    broker: SeatBroker | None = None

    async def start(self, args, managed):
        host, port = args.mqtt_host, args.mqtt_port
        robot_id = self.state_manager.current_robot_id
        if managed:
            self.broker = SeatBroker(robot_id)
            await self.broker.start()
            host, port = "127.0.0.1", self.broker.port
        self.mqtt_publisher = MQTTPublisher(
            self.state_manager, broker_host=host, broker_port=port, current_robot_id=robot_id,
            client_id=f"rm27_simulator_{os.getpid()}_{robot_id}",
        )
        self.video_streamer = VideoStreamer(target_ip=args.target_ip)
        if not await asyncio.to_thread(self.mqtt_publisher.start):
            if managed:
                raise RuntimeError(f"无法连接 ID {robot_id} 的本机 MQTT 服务")
            LOGGER.warning("外部 MQTT 未连接，可编辑本地样本。请启动 Broker 后重启模拟器。")
        self.match_simulation_engine.set_mqtt_publisher(self.mqtt_publisher)
        self.state_manager.start()
        self.video_streamer.start()

    def stop_samples(self):
        if self.mqtt_publisher:
            self.mqtt_publisher.close_buff_stream()
            self.mqtt_publisher.close_custom_byte_stream()

    async def stop(self):
        self.stop_samples()
        for component in (self.video_streamer, self.mqtt_publisher, self.state_manager):
            if component is not None:
                try:
                    await asyncio.to_thread(component.stop)
                except Exception:
                    LOGGER.exception("停止 %s 失败", type(component).__name__)
        if self.broker:
            await self.broker.shutdown()


def _create(robot_id):
    state = StateManager(enable_udp_warnings=False)
    state.select_robot(robot_id)
    return SimulatorServices(state, MatchSimulationEngine(state))


class ClientLab:
    """内置服务按实际 CONNECT 分开。外部 Broker 无发布者身份，沿用显式选席。"""

    def __init__(self, args):
        self.args = args
        self.listener = ClientListener(self) if getattr(args, "local_broker", False) else None
        self.active = _create(args.current_robot_id)
        self.sessions = {}
        self.selection = uuid4().hex
        self._starting = asyncio.Lock()
        self._selecting = asyncio.Lock()

    async def start(self):
        await self.active.start(self.args, bool(self.listener))
        self.sessions[self.args.current_robot_id] = self.active
        if self.listener:
            await self.listener.start(self.args.mqtt_host, self.args.mqtt_port)

    async def get(self, robot_id):
        if type(robot_id) is not int or robot_id not in CLIENT_IDS:
            raise ValueError("请选择红蓝双方的重装、步兵 1、步兵 2 或指挥手")
        async with self._starting:
            if robot_id not in self.sessions:
                services = _create(robot_id)
                try:
                    await services.start(self.args, True)
                except BaseException:
                    await services.stop()
                    raise
                self.sessions[robot_id] = services
            return self.sessions[robot_id]

    def online(self):
        return [number for number, service in self.sessions.items() if service.broker and service.broker.writer]

    async def focus(self, robot_id):
        async with self._selecting:
            if robot_id == self.active.state_manager.current_robot_id:
                return
            target = await self.get(robot_id) if self.listener else self.active
            current = self.active
            current.stop_samples()
            if current.match_simulation_engine.get_status()["status"] == "running":
                current.match_simulation_engine.pause(reason="user")
            # 同机共用一个 UDP 目的端口，换席不得把前一个视频留给后一个对象。
            if current.video_streamer.is_streaming:
                await asyncio.to_thread(current.video_streamer.stop_streaming)
            if not self.listener:
                current.mqtt_publisher.select_robot(robot_id)
            self.selection = uuid4().hex
            self.active = target

    async def stop(self, sio, tasks):
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        try:
            await sio.shutdown()
        except Exception:
            LOGGER.exception("Socket.IO shutdown failed")
        if self.listener:
            await self.listener.stop()
        sessions = list(self.sessions.values()) or [self.active]
        results = await asyncio.gather(*(service.stop() for service in sessions), return_exceptions=True)
        for result in results:
            if isinstance(result, BaseException):
                LOGGER.error("回收模拟服务失败：%s", result)
