"""Shared real-window checks for read-only seats without an active video receiver."""
import argparse
import asyncio
from contextlib import AsyncExitStack
from dataclasses import dataclass
from functools import partial
import json
import shutil
import uuid

from check_mqtt_receive import require
from check_robot_module_status import FIELDS
from check_rune_receive import dump
from check_sentry_status_panel import feed
from check_udp_receive import exclusive_udp, open_window
from live_udp import live_udp_port
from simulator_publications import run_publication_check
from static_limits import STATIC, check_closed


MODULE = "RobotModuleStatus"
UNVERIFIED = ("controller", "authorization", "physical_installation", "official_video", "field_conditions")
ROWS = {"selfcheck_" + field for field in ("heading", "mqtt", "identity", "modules", *UNVERIFIED)}
ROWS.update("selfcheck_module_" + field for field in FIELDS)


async def capture(window, name):
    await window.action("captureDiagnostics")
    picture = window.evidence / "udp-silence.png"
    require(picture.stat().st_size > 0, f"{name}: no capture")
    shutil.copyfile(picture, window.evidence / (name + ".png"))


async def renew_identity(send, identity):
    while True:
        await send(STATIC, identity)
        await asyncio.sleep(1)


@dataclass(frozen=True)
class SeatCheck:
    seat: str
    name: str
    identities: dict
    topics: set
    controller_hint: str
    waiting: dict
    recovery_packet: str
    recovered: dict

    async def check(self, window, label, *, mqtt="就绪", summary="", **expected):
        view = await window.observe(label, selfcheck_heading=f"^{self.name}本机接收自检$",
                                    selfcheck_mqtt="：" + mqtt, selfCheckSummary="^" + summary + ".*不代表比赛合格",
                                    **{"selfcheck_" + name: "：未验证" for name in UNVERIFIED}, **expected)
        keys = {key for key in view if key.startswith("selfcheck_")}
        require(keys == ROWS, f"{label}: wrong self-check rows {keys ^ ROWS}")
        require(self.controller_hint in view["selfcheck_controller"]
                and "尚未接入视频" in view["selfcheck_official_video"]
                and "图传模块在线不能证明有画面" in view["selfcheck_official_video"],
                f"{label}: missing hardware limitations")
        return view

    async def check_seat(self, folder, configuration, robot, width, exercise):
        folder.mkdir()
        title = f"RM27 {self.seat} self-check " + uuid.uuid4().hex
        config = folder / (self.seat + ".json")
        stream = partial(feed, folder, robot, topic=MODULE, topics=self.topics)
        with live_udp_port() as udp:
            async with AsyncExitStack() as initial:
                port, send = await initial.enter_async_context(stream("initial"))
                dump(config, {"mode": "simulation", "seat": self.seat,
                              "window": {"title": title, "width": width, "height": 900},
                              "mqtt": {"host": "127.0.0.1", "port": port, "robotId": robot},
                              "video": {"bindAddress": "127.0.0.1", "port": udp}})
                original = config.read_bytes()
                async with open_window(config, title, configuration) as window:
                    await window.observe("connected " + self.seat + " seat", connectionValue="^订阅就绪$",
                                         seatLabel=self.name + "（只读）")
                    with exclusive_udp(udp):
                        pass
                    await window.action("diagnosticsTab")
                    await exercise(window, robot, send)
                    await initial.aclose()
                    await self.check_recovery(window, robot, stream, port)
        check_closed(port)
        require(original == config.read_bytes(), self.seat + " configuration changed")
        checks = [json.loads((folder / f"{name}-checks.json").read_bytes()) for name in ("initial", "recovery")]
        return dict(delivered=sum(c["delivered"] for c in checks),
                    observations=len((folder / "window.jsonl").read_bytes().splitlines()),
                    connections=len(checks), releasedMqttPort=port, releasedUdpPort=udp)

    async def check_recovery(self, window, robot, stream, port):
        await self.check(window, "link failure clears reports", mqtt="异常", **self.waiting)
        async with stream("recovery", port) as (_, resumed):
            await self.check(window, "resubscription requires new data", **self.waiting)
            await resumed(STATIC, self.identities[robot])
            await self.check(window, "identity only", selfcheck_identity="：就绪", selfcheck_modules="：未收到")
            await resumed(MODULE, self.recovery_packet)
            await self.check(window, "new report on second connection", **self.recovered)
            await window.action("overviewTab")
            await window.action("competitionActionButton")
            await window.observe("still read-only", actionFeedbackLabel=self.name + "席.*尚未开放")
            await window.action("stopButton")
            await window.observe("stop button", connectionValue="^已停止$")
            await window.action("diagnosticsTab")
            await self.check(window, "stop clears self-check", mqtt="已停止", selfcheck_identity="：已停止",
                             selfcheck_modules="：已停止",
                             **{"selfcheck_module_" + field: "：已停止" for field in FIELDS})

    async def verify(self, folder, *, configuration, window_width, exercise):
        seats = {}
        for robot in self.identities:
            seats[str(robot)] = await self.check_seat(folder / str(robot), configuration, robot, window_width, exercise)
        return dict(passed=True, seats=seats, configuration=configuration, windowWidth=window_width, clientBusinessPublishes=0)

    def run(self, description, exercise):
        parser = argparse.ArgumentParser(description=description)
        parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
        parser.add_argument("--window-width", type=int, default=1160)
        args = parser.parse_args()
        if not 640 <= args.window_width <= 7680:
            parser.error("--window-width must be between 640 and 7680")
        run_publication_check("AT-008/010/013/014/021/057/060/067/080", self.seat + "-selfcheck",
                              partial(self.verify, exercise=exercise, **vars(args)))
