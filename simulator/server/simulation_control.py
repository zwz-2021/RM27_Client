# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""控制台的一键演示入口。演示帧和状态变化通知独立于网页的周期读数。"""

from .console_status import ConsoleStatus
from .roster import team_for_robot
from .simulator_services import SimulatorServices


class SimulationControl:
    def __init__(self, resources: SimulatorServices, sio, console: ConsoleStatus) -> None:
        self._resources = resources
        self._engine = resources.match_simulation_engine
        self._state = resources.state_manager
        self._sio = sio
        self._console = console

    async def handle(self, sid, data) -> dict:
        """返回操作后的状态。参数错误只通知发起页，成功后同步所有控制台。"""
        payload = data if isinstance(data, dict) else {}
        action = payload.get("action")
        try:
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

    async def _allowed_robot(self, sid, requested, current: int) -> int:
        # 拒绝布尔值和未知编号，不自动改选名单首项。
        if type(requested) is not int or requested not in self._state.robot_ids:
            raise ValueError("请从当前机器人列表中选择有效的整数编号")
        status = self._engine.get_status()
        if status.get("status") not in ("running", "paused") or team_for_robot(current) == team_for_robot(requested):
            return requested

        # 暂停也保留原阵营的脚本进度。只通知发起页，其余页面收到原编号的快照。
        blocked = dict(status, message="赛事演示运行期间不能跨阵营切换当前机器人，请先停止并复位")
        self._state.log(
            "MatchSimulation",
            "Rejected cross-team operator switch while demonstration is active",
            type="error",
        )
        await self._sio.emit("simulation_status", blocked, to=sid)
        return current

    async def select_robot(self, sid, requested, args) -> None:
        """在网页事件循环内切换生效编号。发布器负责在发布锁内刷新状态及席位版本。"""
        current = int(getattr(self._state, "current_robot_id", None) or args.current_robot_id)
        robot_id = await self._allowed_robot(sid, requested, current)
        args.current_robot_id = robot_id
        publisher = self._resources.mqtt_publisher
        sender = self._resources.udp_sender
        if publisher:
            publisher.select_robot(robot_id)
        else:
            self._state.select_robot(robot_id)
        if sender:
            sender.current_robot_id = robot_id

        mqtt_id = getattr(publisher, "current_robot_id", robot_id)
        udp_id = sender.current_robot_id if sender else "disabled"
        self._state.log(
            "WebConsole",
            f"Current robot set: robot_id={robot_id}, state_manager={self._state.current_robot_id}, "
            f"mqtt={mqtt_id}, udp={udp_id}",
        )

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
