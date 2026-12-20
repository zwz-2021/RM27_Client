"""Shared loopback Broker, Qt window and publication checks for AT-019 and AT-020."""
import argparse
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager, redirect_stderr, redirect_stdout
from datetime import datetime
import logging
import socket
import traceback

from amqtt.broker import Broker

from check_hevc_decode import json_file
from check_mqtt_receive import ROOT, INFANTRY_TOPICS, require
from check_udp_receive import exclusive_udp, open_window
from simulator.protocol.rm27_base_pb2 import RobotStaticStatus


STATIC = "RobotStaticStatus"
DYNAMIC = "RobotDynamicStatus"


def static_fields(wire):
    return {field.name: value for field, value in RobotStaticStatus.FromString(bytes.fromhex(wire)).ListFields()}


def check_closed(port):
    with socket.socket() as probe:
        require(probe.connect_ex(("127.0.0.1", port)) != 0, f"Temporary port {port} still listening")


@asynccontextmanager
async def limit_window(robot, configuration, directory, port, *, window_size=None):
    directory.mkdir()
    title = f"RM27 {directory.parent.name} {robot}"
    config = directory / "infantry.json"
    with exclusive_udp(0) as reservation:
        udp = reservation.getsockname()[1]
    window_config = {"title": title}
    if window_size is not None:
        window_config.update(width=window_size[0], height=window_size[1])
    json_file(config, {"mode": "simulation", "seat": "infantry", "window": window_config,
                       "mqtt": {"host": "127.0.0.1", "port": port, "robotId": robot},
                       "video": {"bindAddress": "127.0.0.1", "port": udp}})
    async with open_window(config, title, configuration) as window:
        yield window
    with exclusive_udp(udp):
        pass


async def verify(configuration, evidence, verify_seat, monitored):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 "check_mqtt_receive.RecoveryPacketLog": {}}})
    seats = {}
    async with AsyncExitStack() as services:
        await broker.start()
        services.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        packets = broker.plugins_manager.get_plugin("RecoveryPacketLog").packets
        services.callback(json_file, evidence / "broker.json", packets)
        for robot in (3, 103):
            seats[str(robot)] = await verify_seat(robot, configuration, evidence / str(robot), broker, port, packets)
    check_closed(port)
    for client in seats:
        rows = [p for p in packets if p["clientId"] == client]
        connections = [i for i, p in enumerate(rows) if p["kind"] == "connect"]
        require(len(connections) == 2, f"Expected a reconnect for {client}")
        for begin, end in zip(connections, [connections[1], len(rows)]):
            topics = [tuple(pair) for p in rows[begin:end] if p["kind"] == "subscribe" for pair in p["topics"]]
            require(sorted(topics) == sorted((topic, 1) for topic in INFANTRY_TOPICS), f"Unexpected subscriptions: {topics}")
        require(not any(p["kind"] == "client-publish" for p in rows), f"Read-only seat {client} published data")
    sent = [p for p in packets if p["kind"] == "client-publish" and p["topic"] in monitored]
    require({p["topic"] for p in sent} == set(monitored), "Missing simulator publications")
    require(all(p["qos"] == 1 and not p["retain"] for p in sent), "Unexpected MQTT flags")
    return {"seats": seats, "qtConnections": 4, "clientBusinessPublishes": 0,
            "publications": {topic: sum(p["topic"] == topic for p in sent) for topic in monitored}}


def run_limit_check(name, description, verify_seat, monitored, *, acceptance="AT-019"):
    parser = argparse.ArgumentParser(description=description)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime(f"check-{name}-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"{acceptance} evidence: {evidence}", flush=True)
    logging.basicConfig(level=logging.ERROR)
    result = {"passed": False, "configuration": args.configuration}
    try:
        with (evidence / "service.log").open("w", encoding="utf-8") as log, redirect_stdout(log), redirect_stderr(log):
            result.update(asyncio.run(verify(args.configuration, evidence, verify_seat, monitored)))
        result["passed"] = True
        print(f"PASS: {name} on both seats through edits, invalid reports and reconnect.")
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"])
    json_file(evidence / "summary.json", result)
    raise SystemExit(0 if result["passed"] else 1)
