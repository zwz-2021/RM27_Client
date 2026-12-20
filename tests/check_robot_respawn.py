"""AT-023 infantry read-only respawn state through the normal simulator and Qt entry points."""
from __future__ import annotations

import argparse
import asyncio
from contextlib import AsyncExitStack
from datetime import datetime
import logging
import sys
import traceback
import uuid

from amqtt.broker import Broker

from check_hevc_decode import json_file
from check_mqtt_receive import ROOT, INFANTRY_TOPICS, require
from check_robot_injury import submit_form, until_packets
from check_robot_module_status import console_service
from check_udp_receive import exclusive_udp, open_window


TOPIC = "RobotRespawnStatus"
FULL = {"is_pending_respawn": True, "total_respawn_progress": 10, "current_respawn_progress": 3,
        "can_free_respawn": False, "gold_cost_for_respawn": 42, "can_pay_for_respawn": True}
# Independent §2.2.9 literal, including a present false in field 4.
FULL_WIRE = "0801100a18032000282a3001"


async def verify(configuration, evidence, browser_form):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 "check_mqtt_receive.RecoveryPacketLog": {}}})
    async with AsyncExitStack() as stack:
        await broker.start()
        stack.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        packets = broker.plugins_manager.get_plugin("RecoveryPacketLog").packets
        stack.callback(json_file, evidence / "broker.json", packets)
        url, command, _ = await stack.enter_async_context(console_service(port))
        await command("set_current_robot", robot_id=3)
        await command("send_robot_static_status", alive_state=2)
        with exclusive_udp(0) as reservation:
            udp = reservation.getsockname()[1]
        title = "RM27 respawn " + uuid.uuid4().hex
        config = evidence / "infantry.json"
        json_file(config, {"mode": "simulation", "seat": "infantry", "window": {"title": title},
                           "mqtt": {"host": "127.0.0.1", "port": port, "robotId": 3},
                           "video": {"bindAddress": "127.0.0.1", "port": udp}})
        window = await stack.enter_async_context(open_window(config, title, configuration))
        await window.observe("matching static death without a respawn sample",
                             identityValue="ID 3 ·", respawnLife="静态存活状态：战亡",
                             respawnStatus="未收到", respawnSummary="^$")

        async def save(**fields):
            await command("set_robot_respawn_status", robot_id=3, **fields)

        async def set_publishing(enabled):
            await command("set_robot_respawn_publishing", enabled=enabled)

        async def wire(start, expected, count=1):
            return await until_packets(packets, start, TOPIC, lambda data: data == expected, count)

        first = len(packets)
        if browser_form:
            await submit_form(url, evidence, FULL, form="respawn")
        else:
            await save(**FULL)
        await window.observe("all six fields are shown independently",
                             respawnStatus="已收到", respawnLife="战亡",
                             respawnSummary=r"(?s)待复活 是.*读条进度 3 / 10.*免费复活 否.*付费复活 是.*所需金币 42")
        rows = await wire(first, FULL_WIRE, 4)
        periods = [round(b["at"] - a["at"], 3) for a, b in zip(rows, rows[1:])]
        require(all(.75 < value < 1.25 for value in periods), f"Unexpected 1 Hz sample cadence: {periods}")

        sparse = {"is_pending_respawn": False, "current_respawn_progress": 0, "gold_cost_for_respawn": 0}
        mark = len(packets)
        if browser_form:
            await submit_form(url, evidence, {key: sparse.get(key, "") for key in FULL}, True, form="respawn")
        else:
            await save(**sparse)
        sparse_summary = r"(?s)待复活 否.*读条进度 0 / —.*免费复活 —.*付费复活 —.*所需金币 0"
        await window.observe("partial replacement distinguishes explicit false and zero from omissions",
                             respawnSummary=sparse_summary, respawnLife="战亡")
        await wire(mark, "080018002800")
        await set_publishing(False)
        await broker.internal_message_broadcast(TOPIC, bytes.fromhex("18 80"), qos=1)
        await window.observe("invalid progress never replaces the accepted sample",
                             diagnosticLabel="RobotRespawnStatus.*坏包", respawnSummary=sparse_summary)
        await window.observe("only the paused respawn sample expires", respawnStatus="过期", respawnSummary="^$",
                             respawnLife="战亡", identityValue="ID 3 ·", connectionValue="^订阅就绪$")
        await set_publishing(True)
        await window.observe("fresh progress returns", respawnStatus="已收到", respawnSummary=sparse_summary)
        mark = len(packets)
        await save()
        await window.observe("empty message retains all fields as missing", respawnStatus="已收到",
                             respawnSummary=r"(?s)待复活 —.*读条进度 — / —.*免费复活 —.*付费复活 —.*所需金币 —")
        await wire(mark, "")

        await save(is_pending_respawn=True, current_respawn_progress=10, total_respawn_progress=10,
                   can_free_respawn=True, can_pay_for_respawn=False)
        await window.observe("complete progress and free eligibility do not change the static death state",
                             respawnSummary=r"(?s)10 / 10.*免费复活 是.*付费复活 否",
                             respawnLife=r"(?s)静态存活状态：战亡.*等待静态状态确认存活")
        await command("send_robot_static_status", alive_state=1)
        await window.observe("matching static confirmation clears prior death's progress",
                             respawnLife="静态存活状态：存活", respawnStatus="未收到", respawnSummary="^$")
        await command("send_robot_static_status", alive_state=2)
        await save(gold_cost_for_respawn=19)
        await window.observe("next death has a new sample", respawnLife="战亡", respawnSummary="所需金币 19")
        await command("set_round_config", current_round=2, total_rounds=3)
        await window.observe("new round removes the previous sample", respawnStatus="未收到", respawnSummary="^$")

        await save(gold_cost_for_respawn=25)
        await window.observe("current round receives new data", respawnSummary="所需金币 25")
        await command("set_current_robot", robot_id=103)
        await command("set_robot_respawn_status", robot_id=103, gold_cost_for_respawn=103)
        await window.observe("another robot cannot populate the selected infantry seat",
                             respawnStatus="等待本机器人身份", respawnSummary="^$")
        await set_publishing(False)
        await command("set_current_robot", robot_id=3)
        await window.observe("restored identity waits for a fresh sample", identityValue="ID 3 ·",
                             respawnStatus="未收到", respawnSummary="^$")
        await set_publishing(True)
        await window.observe("restored robot receives its own cost", respawnSummary="所需金币 25")
        await set_publishing(False)
        await window.action("stopButton")
        await window.observe("stop clears old data", connectionValue="已停止", respawnSummary="^$")
        await window.action("startButton")
        await window.observe("new session waits for its own sample", connectionValue="^订阅就绪$",
                             identityValue="ID 3 ·", respawnStatus="未收到", respawnSummary="^$")
        await set_publishing(True)
        await window.observe("new session accepts fresh data", respawnSummary="所需金币 25")

    clients = [p for p in packets if p["clientId"] == "3"]
    topics = [tuple(pair) for p in clients if p["kind"] == "subscribe" for pair in p["topics"]]
    require(sorted(topics) == sorted([(t, 1) for t in INFANTRY_TOPICS] * 2), "Unexpected Qt subscriptions or QoS")
    require(not any(p["kind"] == "client-publish" for p in clients), "Read-only client published business data")
    publications = [p for p in packets if p["kind"] == "client-publish" and p["topic"] == TOPIC]
    require(publications and all(p["qos"] == 1 for p in publications), "Unexpected simulator publishing QoS")
    with exclusive_udp(udp):
        pass
    return {"periodsSeconds": periods, "qtSessions": 2, "clientBusinessPublishes": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Debug")
    parser.add_argument("--browser", action="store_true", help="Exercise installed Edge with Node and playwright-core")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-respawn-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"AT-023 evidence: {evidence}", flush=True)
    logging.basicConfig(level=logging.ERROR)
    result = {"passed": False, "browser": args.browser, "configuration": args.configuration}
    try:
        result.update(asyncio.run(verify(args.configuration, evidence, args.browser)))
        result["passed"] = True
        print("PASS: read-only respawn wire, visible Qt state, authoritative life and lifecycle.")
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"], file=sys.stderr)
    json_file(evidence / "summary.json", result)
    raise SystemExit(0 if result["passed"] else 1)
