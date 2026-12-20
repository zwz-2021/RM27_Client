"""AT-022, local simulator -> MQTT -> production Qt window. --browser drives the actual Edge form."""
from __future__ import annotations

import argparse
import asyncio
from contextlib import AsyncExitStack
from datetime import datetime
import json
import logging
import sys
import traceback
import uuid

from amqtt.broker import Broker

from check_hevc_decode import json_file
from check_mqtt_receive import ROOT, INFANTRY_TOPICS, require
from check_robot_module_status import console_service
from check_udp_receive import exclusive_udp, open_window
from simulator.protocol.rm27_base_pb2 import RobotStaticStatus


TOPIC = "RobotInjuryStat"
FIELDS = ("total_damage", "collision_damage", "small_projectile_damage",
          "large_projectile_damage", "dart_splash_damage", "module_offline_damage",
          "offline_damage", "penalty_damage", "server_kill_damage", "killer_id")
VALUES = dict(zip(FIELDS, (36, 1, 2, 3, 4, 5, 6, 7, 8, 0), strict=True))
# Literal tags from communication §2.2.8, including explicitly present killer_id=0.
WIRE = "0824100118022003280430053806400748085000"


async def until_packets(packets, start, topic, matches, count=1, *, client_id="3"):
    async with asyncio.timeout(8):
        while True:
            rows = [p for p in packets[start:] if p["kind"] == "broker-publish"
                    and p["clientId"] == client_id and p["topic"] == topic and matches(p["hex"])]
            if len(rows) >= count:
                return rows
            await asyncio.sleep(.05)


async def submit_form(url, evidence, values, check_invalid=False, *, form="injury"):
    process = await asyncio.create_subprocess_exec(
        "node", str(ROOT / "tests" / "robot_status_form.cjs"), url, form, str(evidence / "web.png"),
        json.dumps(values), "sparse" if check_invalid else "full")
    require(await process.wait() == 0, "Browser form check failed")


async def verify(configuration, evidence, browser_form):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 "check_mqtt_receive.RecoveryPacketLog": {}}})
    async with AsyncExitStack() as stack:
        await broker.start()
        stack.push_async_callback(broker.shutdown)
        mqtt = broker._servers["default"].instance.sockets[0].getsockname()[1]
        packets = broker.plugins_manager.get_plugin("RecoveryPacketLog").packets
        stack.callback(json_file, evidence / "broker.json", packets)
        url, command, _ = await stack.enter_async_context(console_service(mqtt))
        await command("set_current_robot", robot_id=3)
        with exclusive_udp(0) as reservation:
            udp = reservation.getsockname()[1]
        title = "RM27 injury " + uuid.uuid4().hex
        config = evidence / "infantry.json"
        json_file(config, {"mode": "simulation", "seat": "infantry", "window": {"title": title},
                           "mqtt": {"host": "127.0.0.1", "port": mqtt, "robotId": 3},
                           "video": {"bindAddress": "127.0.0.1", "port": udp}})
        window = await stack.enter_async_context(open_window(config, title, configuration))
        await window.observe("matching identity without a statistics message",
                             identityValue="ID 3 ·", injuryStatus="未收到", injurySummary="^$")
        first = len(packets)
        if browser_form:
            await submit_form(url, evidence, VALUES)
        else:
            await command("set_robot_injury_stat", robot_id=3, **VALUES)
        await window.observe("all ten wire fields reach the visible read-only statistics",
                             injuryStatus="已收到", injurySummary=(
                                 r"(?s)累计受伤 36.*击杀者 ID 未检测到（0）.*撞击 1.*17mm 弹丸 2.*"
                                 r"42mm 弹丸 3.*飞镖溅射 4.*模块离线 5.*异常离线 6.*判罚 7.*服务器强制战亡 8"))
        rows = await until_packets(packets, first, TOPIC, lambda data: data == WIRE, 4)
        periods = [round(b["at"] - a["at"], 3) for a, b in zip(rows, rows[1:])]
        require(.8 < sum(periods) / len(periods) < 1.2, f"Unexpected sample cadence: {periods}")
        if browser_form:
            await submit_form(url, evidence, {key: 7 if key == "total_damage" else "" for key in FIELDS}, True)
        else:
            await command("set_robot_injury_stat", robot_id=3, total_damage=7)
        sparse = r"(?s)累计受伤 7.*击杀者 ID —.*撞击 —.*服务器强制战亡 —"
        await window.observe("partial message replaces all previous fields", injurySummary=sparse)
        await until_packets(packets, first, TOPIC, lambda data: data == "0807")
        await command("set_robot_injury_publishing", enabled=False)
        await broker.internal_message_broadcast(TOPIC, b"\x50\x80", qos=1)
        await window.observe("truncated payload keeps the last accepted fields",
                             diagnosticLabel="RobotInjuryStat.*坏包", injurySummary=sparse)
        await window.observe("only the paused statistics expire", injuryStatus="过期", injurySummary="^$",
                             connectionValue="^订阅就绪$", identityValue="ID 3 ·")
        await command("set_robot_injury_publishing", enabled=True)
        await window.observe("new sample recovers from staleness", injuryStatus="已收到", injurySummary=sparse)

        await command("set_robot_injury_stat", robot_id=3)
        await window.observe("explicitly empty message", injuryStatus="已收到", injurySummary="累计受伤 —.*击杀者 ID —")
        await until_packets(packets, first, TOPIC, lambda data: data == "")
        await command("set_robot_injury_stat", robot_id=3, total_damage=63, killer_id=103)
        await window.observe("nonzero killer ID", injurySummary="累计受伤 63.*击杀者 ID 103")
        mark = len(packets)
        await command("send_robot_static_status", alive_state=2)
        await until_packets(packets, mark, "RobotStaticStatus",
                            lambda data: RobotStaticStatus.FromString(bytes.fromhex(data)).alive_state == 2)
        await command("send_robot_static_status", alive_state=1)
        await window.observe("observed dead then alive clears the previous life", injuryStatus="未收到", injurySummary="^$")
        await command("set_robot_injury_stat", robot_id=3, total_damage=2)
        await window.observe("new life begins with its own total", injurySummary="累计受伤 2 .*击杀者 ID —")
        await command("set_round_config", current_round=2, total_rounds=3)
        await window.observe("round change clears the previous sample", injuryStatus="未收到", injurySummary="^$")
        await command("set_robot_injury_stat", robot_id=3, total_damage=9)
        await window.observe("new round can receive statistics", injurySummary="累计受伤 9 ")
        await command("set_current_robot", robot_id=103)
        await command("set_robot_injury_stat", robot_id=103, total_damage=123)
        await window.observe("another robot cannot populate this seat", injuryStatus="等待本机器人身份", injurySummary="^$")
        await command("set_robot_injury_publishing", enabled=False)
        await command("set_current_robot", robot_id=3)
        await window.observe("returning identity waits for a new message", identityValue="ID 3 ·",
                             injuryStatus="未收到", injurySummary="^$")
        await command("set_robot_injury_publishing", enabled=True)
        await window.observe("only the selected robot recovers", injurySummary="累计受伤 9 ")
        await command("set_robot_injury_publishing", enabled=False)
        await window.action("stopButton")
        await window.observe("stop clears statistics", connectionValue="已停止", injurySummary="^$")
        await window.action("startButton")
        await window.observe("new session awaits new statistics", connectionValue="订阅就绪",
                             identityValue="ID 3 ·", injuryStatus="未收到", injurySummary="^$")
        await command("set_robot_injury_publishing", enabled=True)
        await window.observe("new session accepts a fresh sample", injurySummary="累计受伤 9 ")

    clients = [p for p in packets if p["clientId"] == "3"]
    subs = [tuple(pair) for p in clients if p["kind"] == "subscribe" for pair in p["topics"]]
    require(sorted(subs) == sorted([(name, 1) for name in INFANTRY_TOPICS] * 2), "Incorrect subscription set or QoS")
    require(not any(p["kind"] == "client-publish" for p in clients), "Read-only client published business data")
    published = [p for p in packets if p["kind"] == "client-publish" and p["topic"] == TOPIC]
    require(published and all(p["qos"] == 1 for p in published), "Wrong simulator publishing QoS")
    with exclusive_udp(udp):
        pass
    return {"periodsSeconds": periods, "qtSessions": 2, "clientBusinessPublishes": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Debug")
    parser.add_argument("--browser", action="store_true", help="Exercise installed Edge using Node and playwright-core")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-injury-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"AT-022 evidence: {evidence}", flush=True)
    logging.basicConfig(level=logging.ERROR)
    result = {"passed": False, "browser": args.browser, "configuration": args.configuration}
    try:
        result.update(asyncio.run(verify(args.configuration, evidence, args.browser)))
        result["passed"] = True
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"], file=sys.stderr)
    json_file(evidence / "summary.json", result)
    raise SystemExit(0 if result["passed"] else 1)
