# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""控制台的一键演示入口。演示帧和状态变化通知独立于网页的周期读数。"""

from .console_status import ConsoleStatus
from .roster import CLIENT_IDS
from .simulator_services import ClientLab


class SimulationControl:
    def __init__(self, lab: ClientLab, sio, console: ConsoleStatus) -> None:
        self._lab = lab
        self._sio = sio
        self._console = console

    @property
    def _engine(self):
        return self._lab.active.match_simulation_engine

    @property
    def _state(self):
        return self._lab.active.state_manager

    async def handle(self, sid, data) -> dict:
        """返回操作后的状态。参数错误只通知发起页，成功后同步所有控制台。"""
        payload = data if isinstance(data, dict) else {}
        action = payload.get("action")
        try:
            if payload.get("_selection", self._lab.selection) != self._lab.selection:
                raise ValueError("当前席位已变更，请刷新操作")
            status = self._engine.control(
                action=action,
                mode=payload.get("mode"),
                speed=payload.get("speed"),
                features=payload.get("features"),
            )
        except (TypeError, ValueError) as error:
            status = self._engine.get_status()
            status["error"] = str(error)
            await self._sio.emit("simulation_status", status, to=sid)
            return status

        self._state.log(
            "MatchSimulation",
            f"Control: action={action} mode={status.get('mode')} speed={status.get('speed')} "
            f"status={status.get('status')}",
            type="command",
        )
        await self._sio.emit("simulation_status", status)
        await self._sio.emit("update", self._console.snapshot())
        return status

    async def select_robot(self, requested) -> None:
        if type(requested) is not int or requested not in CLIENT_IDS:
            raise ValueError("请从四个接入对象中选择编号")
        await self._lab.focus(requested)
        self._state.log("WebConsole", f"测试对象已切换为 ID {requested}")
        await self._sio.emit("simulation_status", self._engine.get_status())

    async def _publish_tick(self, previous_status):
        frame = self._engine.tick()
        if frame is not None:
            await self._sio.emit("simulation_frame", frame)
        status = self._engine.get_status()
        current = status.get("status")
        if current != previous_status:
            await self._sio.emit("simulation_status", status)
        return current

    async def broadcast(self) -> None:
        """按引擎频率推进。单帧失败暂停演示并上报，保留任务供后续手动控制。"""
        last_status = self._engine.get_status().get("status")
        while True:
            await self._sio.sleep(1.0 / self._engine.TICK_HZ)
            try:
                last_status = await self._publish_tick(last_status)
            except Exception as error:
                self._state.log("MatchSimulation", f"Engine tick failed: {error}", "error")
                self._engine.pause(reason="engine_error")
                await self._sio.emit("simulation_status", self._engine.get_status())
