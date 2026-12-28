# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""控制台地图操作。编辑位置使用场地米值与朝向度数，路线起点和增量使用分米。"""

import asyncio
import time

from .radar_info import RADAR_SUBMIT_SECONDS
from .simulator_services import SimulatorServices


class MapCommands:
    def __init__(self, services: SimulatorServices, sio) -> None:
        self._services = services
        self._state = services.state_manager
        self._engine = services.match_simulation_engine
        self._sio = sio
        self._radar_submissions = asyncio.Lock()

    async def _notify_pause(self, status) -> None:
        self._state.log("MatchSimulation", "手动编辑了机器人位置，演示已暂停")
        await self._sio.emit("simulation_status", status)

    async def _edit_position(self, data) -> None:
        publisher = self._services.mqtt_publisher
        generation = publisher.connection_generation if publisher else None
        edit, was_running = self._engine.edit_robot_position(data)
        # 编辑已保存，先排队再等待任何通知，避免后来的位置抢先发布。
        expires = time.monotonic() + RADAR_SUBMIT_SECONDS
        async with self._radar_submissions:
            if was_running:
                await self._notify_pause(self._engine.get_status())
            if not publisher:
                return
            try:
                await asyncio.to_thread(publisher.publish_radar_info_to_client, edit, generation, expires=expires)
            except (OSError, RuntimeError, ValueError) as error:
                self._state.log("WebConsole", f"已保存位置，雷达发布未确认：{error}", type="error")

    async def _submit_radar(self, data) -> dict:
        publisher = self._services.mqtt_publisher
        if not publisher:
            raise ValueError("MQTT 未启动，无法提交雷达样本")
        # 手动提交可拒绝，不能抢占已保存的位置编辑。
        if self._radar_submissions.locked():
            raise ValueError("上次雷达发布仍在等待确认，请稍后再试")
        async with self._radar_submissions:
            return await asyncio.to_thread(publisher.submit_radar_info, data)

    async def apply(self, cmd, data) -> dict | None:
        """返回网页结果，非地图命令返回 None。四点预览只写本机。"""
        publisher = self._services.mqtt_publisher
        match cmd:
            case "set_position":
                await self._edit_position(data)
            case "set_radar_info":
                return await self._submit_radar(data)
            case "set_map_click_info":
                if not publisher:
                    raise ValueError("MQTT 未启动，无法提交地图标记样本")
                return await asyncio.to_thread(publisher.submit_map_click_info, data)
            case "set_robot_path_preview":
                self._state.set_robot_path_preview(data)
            case "set_robot_path_plan":
                if not publisher:
                    raise ValueError("MQTT 未启动，无法提交路径样本")
                return await asyncio.to_thread(publisher.submit_robot_path_plan, data)
            case _:
                return None
        return {}
