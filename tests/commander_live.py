"""Shared Edge, simulator and two-commander fixture for periodic and triggered messages."""
from contextlib import AsyncExitStack
import json
from urllib.parse import urlsplit
import uuid

from amqtt.broker import Broker

from check_heavy_seat import check_connection
from check_mqtt_receive import COMMANDER_TOPICS, require
from check_outpost_stopped import simulator_page
from check_robot_module_status import console_service
from check_rune_live import publications
from check_rune_receive import dump
from check_sentry_status_receive import STATIC, TOPIC as POSTURE, SentryLog
from check_udp_receive import exclusive_udp, open_window
from static_limits import check_closed


ROBOTS = (6, 106)


class SentryTrace(SentryLog):
    def _record(self, row, session, packet):
        if row["kind"] == "client-publish" and row["topic"] in (
                POSTURE, "SentryCtrlResult", "DartSelectTargetStatusSync", STATIC, "GameStatus"):
            row["hex"] = packet.payload.data.hex()
        super()._record(row, session, packet)


def check_sessions(rows, robot, topic):
    packets = [r for r in rows if r["clientId"] == str(robot)]
    starts = [i for i, r in enumerate(packets) if r["kind"] == "connect"]
    require(len(starts) == 2 and starts[0] == 0, f"{robot}: unexpected connections {starts}")
    confirmed = 0
    for first, last in zip(starts, [starts[1], len(packets)]):
        connection = packets[first:last]
        check_connection(connection, str(robot), COMMANDER_TOPICS)
        # AMQTT can forward a QoS 0 submission at QoS 1. Attribute the ACK
        # to this connection only, even when the packet ID is reused.
        pending = {}
        for row in connection:
            if row["kind"] == "broker-publish" and row["qos"] == 1:
                require(row["id"] and row["id"] not in pending, f"{robot}: unexpected packet ID {row}")
                pending[row["id"]] = row["topic"]
            elif row["kind"] == "client-puback":
                require(row["id"] in pending, f"{robot}: duplicate or unpaired PUBACK {row}")
                if pending.pop(row["id"]) == topic:
                    confirmed += 1
        # The forced disconnect may interrupt an unrelated in-flight topic.
        require(topic not in pending.values(), f"{robot}: missing {topic} PUBACKs {pending}")
    require(not any(r["kind"] == "client-publish" for r in packets), f"{robot}: unexpected business uplink")
    return confirmed


async def capture_commander(window, name):
    await window.action("captureCommander")
    (window.evidence / "commander.png").rename(window.evidence / (name + ".png"))


async def run_commanders(folder, configuration, *, topic, exercise, panel, check):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{__name__}.SentryTrace": {}}})
    rows = broker.plugins_manager.get_plugin("SentryTrace").packets
    windows, ports, originals, steps = {}, {}, {}, []
    async with AsyncExitStack() as services:
        services.callback(dump, folder / "steps.json", steps)
        services.callback(dump, folder / "broker.json", rows)
        await broker.start()
        services.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        url, _, state = await services.enter_async_context(console_service(port))
        submit = await services.enter_async_context(simulator_page(url, folder, ROBOTS[0], True))
        for robot in ROBOTS:
            seat = folder / str(robot)
            seat.mkdir()
            config = seat / "commander.json"
            title = "RM27 live commander " + uuid.uuid4().hex
            with exclusive_udp(0) as reservation:
                ports[robot] = reservation.getsockname()[1]
            dump(config, {"mode": "simulation", "seat": "commander",
                          "window": {"title": title, "width": 1440, "height": 1440},
                          "mqtt": {"host": "127.0.0.1", "port": port, "robotId": robot},
                          "video": {"bindAddress": "127.0.0.1", "port": ports[robot]}})
            originals[config] = config.read_bytes()
            window = windows[robot] = await services.enter_async_context(open_window(config, title, configuration))
            await window.observe("ready", connectionValue="^订阅就绪$", seatLabel="^本地席位 · 指挥（只读）$")
        await exercise(submit, state, windows, broker, rows, steps)
        for window in windows.values():
            await window.action("stopButton")
            await panel(window, "stopped", connection="已停止")
    for config, original in originals.items():
        require(config.read_bytes() == original, f"changed read-only config {config}")
    for udp in ports.values():
        with exclusive_udp(udp):
            pass
    for tcp in (port, urlsplit(url).port):
        check_closed(tcp)
    result = dict(configuration=configuration, closedTcp=[port, urlsplit(url).port], closedUdp=ports,
                  closedQt=[json.loads((w.evidence / "closed.json").read_text(encoding="utf-8"))["productPid"]
                            for w in windows.values()])
    check(rows, steps, result, robots=ROBOTS)
    senders = {r["clientId"] for r in rows if r["kind"] == "client-publish"}
    require(senders == {r["clientId"] for r in publications(rows, topic)}, f"unexpected publishers {senders}")
    result["confirmed"] = {str(robot): check_sessions(rows, robot, topic) for robot in ROBOTS}
    result["switchObservations"] = sum(len(views) for s in steps for views in s.get("transition", {}).values())
    return dict(result, passed=True, steps=len(steps), subscriptions=len(COMMANDER_TOPICS),
                qtConnections=4, clientBusinessPublishes=0)
