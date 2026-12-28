# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""网页控制台状态和本机服务管理接口。"""

import asyncio
import hmac
import ipaddress
import os

from fastapi import HTTPException, Request

from .mqtt_publisher import ELIMINATION_ROBOT_IDS, TRIGGERED_EVENT_IDS
from .client_topics import REPORTS, REQUESTS
from .roster import CLIENT_IDS
from .simulator_services import ClientLab


BROADCAST_PERIOD_SECONDS = 0.5
BASIC_TOPICS = (
    "GameStatus", "GlobalUnitStatus", "GlobalLogisticsStatus",
    "RobotStaticStatus", "RobotDynamicStatus", "RobotModuleStatus",
    "RobotInjuryStat", "RobotRespawnStatus", "GlobalSpecialMechanism",
)


def _local_shutdown_allowed(request: Request) -> bool:
    """只接受本机启动器为当前进程设置的停止凭据。"""
    token = os.getenv("RM_SIM_SHUTDOWN_TOKEN", "")
    if not token or request.client is None:
        return False
    try:
        local = ipaddress.ip_address(request.client.host).is_loopback
    except ValueError:
        return False
    return local and hmac.compare_digest(request.headers.get("X-Simulator-Token", ""), token)


class ConsoleStatus:
    """首次连接、HTTP 查询和周期广播共用同一份状态拼装逻辑。"""

    def __init__(self, lab: ClientLab, sio) -> None:
        self.lab = lab
        self._sio = sio

    def snapshot(self) -> dict:
        services = self.lab.active
        state = services.mqtt_publisher.console_state()
        state["selection"] = self.lab.selection
        state["clients"] = CLIENT_IDS
        state["onlineClients"] = self.lab.online()
        state["clientLink"] = services.broker.status() if services.broker else None
        state["eliminationRobotIds"] = ELIMINATION_ROBOT_IDS
        state["videos"] = services.video_streamer.get_available_videos()
        state["videoStatus"] = services.video_streamer.get_status()
        return state

    def health(self, args) -> dict:
        """服务就绪与 MQTT 在线分开报告。启动器通过 instanceId 识别自己管理的实例。"""
        publisher = self.lab.active.mqtt_publisher
        return {
            "status": "ok",
            "protocol": "rm27-v1.0.0",
            "basicTopics": list(BASIC_TOPICS),
            "reports": list(REPORTS),
            "requests": list(REQUESTS),
            "localBroker": bool(self.lab.listener),
            "onlineClients": self.lab.online(),
            "triggeredTopics": {"Event": list(TRIGGERED_EVENT_IDS)},
            "instanceId": os.getenv("RM_SIM_INSTANCE_ID", ""),
            "mqttConnected": bool(publisher and publisher.connected),
            "currentRobotId": self.lab.active.state_manager.current_robot_id,
            "transports": {
                "mqtt": f"{args.mqtt_host}:{args.mqtt_port}",
                "video": f"{args.target_ip}:3334/UDP",
            },
        }

    async def broadcast(self) -> None:
        """网页按 2 Hz 更新，赛事演示帧独立推进。"""
        while True:
            await self._sio.sleep(BROADCAST_PERIOD_SECONDS)
            await self._sio.emit("update", self.snapshot())

    def register(self, app, args) -> None:
        sio = self._sio

        @sio.event
        async def connect(sid, environ):
            # 首帧只发给新连接，避免其他控制台重复处理。
            print(f"客户端已连接: {sid}")
            await sio.emit("update", self.snapshot(), to=sid)
            await sio.emit("simulation_status", self.lab.active.match_simulation_engine.get_status(), to=sid)

        @sio.event
        async def disconnect(sid, reason=None):
            # 一个网页断开只结束该页启动的样本。其他控制台仍可继续观察。
            publisher = self.lab.active.mqtt_publisher
            if publisher:
                publisher.stop_buff_stream(owner=sid)
                publisher.stop_custom_byte_stream(owner=sid)
            print(f"客户端已断开: {sid}")

        @app.get("/api/health")
        async def health():
            return self.health(args)

        @app.get("/api/state")
        async def state():
            return self.snapshot()

        @app.post("/api/shutdown")
        async def shutdown(request: Request):
            if not _local_shutdown_allowed(request):
                raise HTTPException(status_code=403, detail="Invalid local shutdown request")
            request_exit = getattr(app.state, "request_exit", None)
            if request_exit is None:
                raise HTTPException(status_code=409, detail="No managed server lifecycle")
            # 先安排退出，让当前请求仍能返回受理状态。
            asyncio.get_running_loop().call_soon(request_exit)
            return {"status": "stopping"}
