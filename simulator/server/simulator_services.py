# SPDX-License-Identifier: MIT
"""单个模拟器服务实例的资源。只停止本实例创建的任务和组件。"""

from __future__ import annotations

import asyncio
import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from .industrial_camera_streamer import IndustrialCameraStreamer
    from .match_simulation_engine import MatchSimulationEngine
    from .mqtt_publisher import MQTTPublisher
    from .state_manager import StateManager
    from .udp_receiver import UDPReceiver
    from .udp_sender import UDPSender
    from .video_streamer import VideoStreamer


LOGGER = logging.getLogger(__name__)


@dataclass
class SimulatorServices:
    """状态和赛事引擎在创建网页应用时就绪，通信和视频组件只在服务生命周期内启动。"""

    state_manager: StateManager
    match_simulation_engine: MatchSimulationEngine
    mqtt_publisher: MQTTPublisher | None = None
    udp_sender: UDPSender | None = None
    udp_receiver: UDPReceiver | None = None
    video_streamer: VideoStreamer | None = None
    industrial_camera_streamer: IndustrialCameraStreamer | None = None

    async def start(self) -> None:
        """连接代理不阻塞网页事件循环。代理不可用时仍保留本机控制台。"""
        if not await asyncio.to_thread(self.mqtt_publisher.start):
            print("MQTT unavailable; console is running. Start the Broker and restart the simulator.")
        self.match_simulation_engine.mqtt_publisher = self.mqtt_publisher
        self.state_manager.start()
        for component in (self.udp_sender, self.udp_receiver, self.video_streamer, self.industrial_camera_streamer):
            if component is not None:
                component.start()

    async def stop(self, sio, tasks) -> None:
        """先停广播和演示，再关闭网页连接和数据源。单项清理失败不应跳过其余资源。"""
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        try:
            await sio.shutdown()
        except Exception:
            LOGGER.exception("Socket.IO shutdown failed")

        # 工业相机仍可能使用 MQTT，所有数据源都可能使用状态表，二者最后回收。
        for component in (
            self.industrial_camera_streamer, self.video_streamer, self.udp_receiver,
            self.udp_sender, self.mqtt_publisher, self.state_manager,
        ):
            if component is None:
                continue
            try:
                await asyncio.to_thread(component.stop)
            except Exception:
                LOGGER.exception("Could not stop %s", type(component).__name__)
