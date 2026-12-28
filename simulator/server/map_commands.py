# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""控制台地图操作。编辑位置使用场地米值与朝向度数，路线起点和增量使用分米。"""

import asyncio

from .simulator_services import SimulatorServices


class MapCommands:
    def __init__(self, services: SimulatorServices, sio) -> None:
        self._services = services
        self._state = services.state_manager
        self._engine = services.match_simulation_engine
        self._sio = sio

    async def _notify_pause(self, status) -> None:
        self._state.log("MatchSimulation", "Paused because a robot position was changed manually")
        await self._sio.emit("simulation_status", status)

    def _publish_position(self, publisher, index, x, y) -> None:
        # 网页和 MQTT 都使用左下角原点，蓝方显示旋转不改变这里的 Y。
        angle_degrees = 0.0
        try:
            array_index = int(index)
            x = float(x)
            y = float(y)
            poses = self._state.get_positions()
            if 0 <= array_index < len(poses):
                angle_degrees = float(poses[array_index].get("angle", 0.0))
        except (TypeError, ValueError, OverflowError, AttributeError):
            # 兼容未保存朝向的旧面板，原始坐标交给发布层核对。
            angle_degrees = 0.0
        ok = publisher.publish_radar_info_to_client(
            robot_index=index, x=x, y=y, angle=angle_degrees, is_high_light=0,
        )
        pose = {"robot_index": index, "x": x, "y_web": y, "y_mqtt": y, "angle": angle_degrees}
        print(f"set_position mqtt publish: radar_ok={ok} pose={pose}")

    async def _edit_position(self, data) -> None:
        was_running, status = self._engine.pause_for_manual_override()
        index = data.get("robot_id")  # 旧表单字段实际为地图下标。
        x, y = data.get("x"), data.get("y")
        self._state.set_robot_position(index, x, y, data.get("angle"))
        publisher = self._services.mqtt_publisher
        if publisher:
            self._publish_position(publisher, index, x, y)
        if was_running:
            await self._notify_pause(status)

    async def apply(self, cmd, data) -> dict | None:
        """返回网页结果，非地图命令返回 None。四点预览只写本机。"""
        publisher = self._services.mqtt_publisher
        match cmd:
            case "set_position":
                await self._edit_position(data)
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
