"""AT-023. Two heavy windows must associate the ID-less report with the current robot."""
import argparse
import asyncio
from contextlib import AsyncExitStack
from functools import partial
from time import monotonic
from urllib.parse import urlsplit
import uuid

from amqtt.broker import Broker

from check_heavy_seat import check_connection
from check_mqtt_receive import require
from check_robot_injury import until_packets
from check_robot_module_status import console_service
from check_robot_respawn import FULL, FULL_WIRE, TOPIC
from check_rune_receive import dump
from check_udp_receive import open_window
from live_delivery import DeliveryTrace, check_deliveries
from live_udp import live_udp_port
from panel_layout import check_panel_capture
from simulator_publications import run_publication_check, wait_for
from static_limits import check_closed


ROBOTS = (1, 101)
UNBOUND = dict(identityValue="^—$", respawnStatus="等待本机器人身份$", respawnSummary="^$",
               respawnLife="^等待本机器人静态状态$")
DEAD = "^静态存活状态：战亡$"
FINISHED = "^静态存活状态：战亡.*读条已满，等待静态状态确认存活$"


async def exercise(broker, rows, command, windows, result):
    async def publishing(enabled):
        await command("set_robot_respawn_publishing", enabled=enabled)

    async def inspect(name, summary="^$", *, status="未收到", life=DEAD, capture=False, **extra):
        tag = f"{robot}-{name}"
        step = dict(name=tag, robot=robot, round=current, start=len(rows))
        result["steps"].append(step)
        view = await windows[robot].observe(tag, connectionValue="^订阅就绪$", seatLabel="^本地席位 · 重装（只读）$",
                                            identityValue=f"^ID {robot} · 重装$", gameSummary=f"^局号 {current} / 3",
                                            respawnStatus=f"^复活状态 · {status}$", respawnSummary=summary,
                                            respawnLife=life, **extra)
        await windows[other].observe(tag, connectionValue="^订阅就绪$", **UNBOUND)
        if capture:
            shape = await windows[robot].action("captureRespawn")
            expected = {key: view[key] for key in ("respawnStatus", "respawnSummary", "respawnLife")}
            check_panel_capture(shape, tag, robot, current, expected, panel="respawnPanel",
                                surface="respawnLife", seat="重装")
            step["capture"] = shape
            folder = windows[robot].evidence
            (folder / "respawn.png").rename(folder / (name + ".png"))
        step["end"] = len(rows)

    async def sample(name, fields, wire, summary, **extra):
        start = len(rows)
        await command("set_robot_respawn_status", robot_id=robot, **fields)
        await publishing(True)
        for seat in ROBOTS:
            await until_packets(rows, start, TOPIC, lambda data: data == wire, client_id=str(seat))
        await inspect(name, summary, status="已收到", **extra)
        result["steps"][-1].update(sourceStart=start, wire=wire)

    current = 1
    for robot in ROBOTS:
        other = 102 - robot
        await publishing(False)
        await command("set_current_robot", robot_id=robot)
        await command("send_robot_static_status", alive_state=2)
        await inspect("waiting")

        # §2.2.9. Independent wire literals, including explicit false, zero, and omitted fields.
        cost, full = (42, FULL_WIRE) if robot == 1 else (73, "0801100a1803200028493001")
        await sample("progress", dict(FULL, gold_cost_for_respawn=cost), full,
                     rf"(?s)^待复活 是.*读条进度 3 / 10.*免费复活 否.*付费复活 是.*所需金币 {cost}$", capture=True)
        sparse = r"(?s)^待复活 否.*读条进度 0 / —.*免费复活 —.*付费复活 —.*所需金币 0$"
        await sample("sparse", dict(is_pending_respawn=False, current_respawn_progress=0, gold_cost_for_respawn=0),
                     "080018002800", sparse, capture=True)
        await publishing(False)
        bad = len(rows)
        await broker.internal_message_broadcast(TOPIC, bytes.fromhex("1880"), qos=1)
        await inspect("bad", sparse, status="已收到", diagnosticLabel="RobotRespawnStatus.*坏包")
        result["steps"][-1]["injected"] = bad
        await inspect("expired", status="已过期")
        await sample("empty", {}, "", r"(?s)^待复活 —.*读条进度 — / —.*免费复活 —.*付费复活 —.*所需金币 —$")
        await sample("complete", dict(is_pending_respawn=True, current_respawn_progress=10, total_respawn_progress=10,
                                      can_free_respawn=True, can_pay_for_respawn=False),
                     "0801100a180a20013000", r"(?s)^待复活 是.*10 / 10.*免费复活 是.*付费复活 否.*所需金币 —$",
                     life=FINISHED, capture=True)
        await command("send_robot_static_status", alive_state=1)
        await inspect("alive", life="^静态存活状态：存活$")
        await command("send_robot_static_status", alive_state=2)
        await sample("next-life", dict(gold_cost_for_respawn=19), "2813", "所需金币 19$")
        await publishing(False)
        current += 1
        await command("set_round_config", current_round=current, total_rounds=3)
        await inspect("new-round")
        await sample("before-cut", dict(gold_cost_for_respawn=25), "2819", "所需金币 25$")
        await publishing(False)
        client = str(robot)
        previous = broker.sessions[client][1]
        cut = dict(clientId=client, connection=1, action="disconnect", start=len(rows), requestedAt=monotonic())
        result["interruptions"].append(cut)
        await previous.writer.close()
        await wait_for(lambda: any(r["kind"] == "connect" and r["clientId"] == client
                                   and r.get("connection") == 2 for r in rows[cut["start"]:]))
        await inspect("reconnected")
        cut.update(end=len(rows), observedAt=monotonic())
        await sample("renewed", dict(gold_cost_for_respawn=31), "281f", "所需金币 31$")


def verify_reports(rows, result):
    check_deliveries(rows, result["interruptions"], TOPIC, result)
    for link in result["acknowledgements"]["connections"]:
        client = link["clientId"]
        session = [r for r in rows if r["clientId"] == client and r.get("connection") == link["connection"]]
        check_connection(session, client)
        require(not any(r["kind"] == "client-publish" for r in session), f"{client}: unexpected business uplink")

    sources = [(i, r) for i, r in enumerate(rows) if r["kind"] == "client-publish" and r["topic"] == TOPIC]
    samples = {s["wire"] for s in result["steps"] if "wire" in s}
    require(len({r["clientId"] for _, r in sources}) == 1
            and all(r["clientId"].startswith("rm27_simulator_") and r["qos"] == 1 and not r["retain"]
                    and r["hex"] in samples for _, r in sources), "invalid simulator source or sample")
    for step in result["steps"]:
        if "wire" in step:
            require(any(step["sourceStart"] <= i < step["end"] and row["hex"] == step["wire"]
                        for i, row in sources), f"missing source for {step['name']}")

    # Both seats stay subscribed during publication. The broker directly
    # injects one malformed report per seat scenario, outside the simulator.
    injections = [(s["injected"], "1880") for s in result["steps"] if "injected" in s]
    expected = sorted([(i, r["hex"]) for i, r in sources] + injections)
    limits = [i for i, _ in expected[1:]] + [len(rows)]
    for robot in ROBOTS:
        client = str(robot)
        deliveries = sorted(m["index"] for m in result["acknowledgements"]["matched"] if m["clientId"] == client)
        require(len(deliveries) == len(expected), f"{robot}: wrong number of confirmed respawn reports")
        for (start, wire), index, end in zip(expected, deliveries, limits, strict=True):
            packet = rows[index]
            require(start <= index < end and packet["hex"] == wire and not packet["retain"],
                    f"{robot}: wrong respawn report {index} for source {start}")
    result.update(published=len(sources), injected=len(injections), qtConnections=4, clientBusinessPublishes=0)


async def verify(folder, *, configuration):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{DeliveryTrace.__module__}.DeliveryTrace": {}}})
    rows = broker.plugins_manager.get_plugin("DeliveryTrace").packets
    result = dict(configuration=configuration, steps=[], interruptions=[])
    windows = {}
    async with AsyncExitStack() as services:
        ports = {robot: services.enter_context(live_udp_port()) for robot in ROBOTS}
        services.callback(dump, folder / "steps.json", result["steps"])
        services.callback(dump, folder / "broker.json", rows)
        await broker.start()
        services.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        url, command, _ = await services.enter_async_context(console_service(port))
        for robot in ROBOTS:
            seat = folder / str(robot)
            seat.mkdir()
            title = "RM27 heavy respawn " + uuid.uuid4().hex
            config = seat / "heavy.json"
            dump(config, {"mode": "simulation", "seat": "heavy", "window": {"title": title},
                          "mqtt": {"host": "127.0.0.1", "port": port, "robotId": robot},
                          "video": {"bindAddress": "127.0.0.1", "port": ports[robot]}})
            windows[robot] = await services.enter_async_context(open_window(config, title, configuration))
        await exercise(broker, rows, command, windows, result)
        await command("set_robot_respawn_publishing", enabled=False)
        for robot, window in windows.items():
            stop = dict(clientId=str(robot), connection=2, action="stop", start=len(rows), requestedAt=monotonic())
            result["interruptions"].append(stop)
            await window.action("stopButton")
            await window.observe("stopped", connectionValue="^已停止$", **UNBOUND)
            stop["stoppedAt"] = monotonic()
            await wait_for(lambda: any(r["kind"] == "closed" and r["clientId"] == str(robot)
                                       and r.get("connection") == 2 for r in rows[stop["start"]:]))
            stop.update(end=len(rows), observedAt=monotonic())
    for tcp in (port, urlsplit(url).port):
        check_closed(tcp)
    verify_reports(rows, result)
    return dict(result, passed=True, closedTcp=[port, urlsplit(url).port], closedUdp=ports, steps=len(result["steps"]))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    run_publication_check("AT-023/060/062/063", "heavy-respawn", partial(verify, **vars(parser.parse_args())))
