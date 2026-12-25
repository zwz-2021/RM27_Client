"""Edge, the simulator, and a pair of read-only Qt seats on an isolated broker."""
from contextlib import AsyncExitStack, ExitStack
from dataclasses import dataclass
from functools import partial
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
from check_udp_receive import open_window
from live_udp import live_udp_port
from static_limits import check_closed


@dataclass(frozen=True)
class ReadOnlyPair:
    robots: tuple[int, int]
    seat: str
    label: str
    identity: str
    topics: set[str]

    async def capture(self, window, name):
        await window.action("capture" + self.seat.capitalize())
        (window.evidence / (self.seat + ".png")).rename(window.evidence / (name + ".png"))


ROBOTS = (6, 106)
COMMANDERS = ReadOnlyPair(ROBOTS, "commander", "指挥", "空中", COMMANDER_TOPICS)
capture_commander = COMMANDERS.capture


class SentryTrace(SentryLog):
    def _record(self, row, session, packet):
        if row["kind"] == "client-publish" and row["topic"] in (
                POSTURE, "SentryCtrlResult", "DartSelectTargetStatusSync", "TechCoreMotionStateSync",
                STATIC, "GameStatus", "GlobalLogisticsStatus", "Event"):
            row["hex"] = packet.payload.data.hex()
        super()._record(row, session, packet)


def check_sessions(rows, robot, topic, topics=COMMANDER_TOPICS):
    packets = [r for r in rows if r["clientId"] == str(robot)]
    starts = [i for i, r in enumerate(packets) if r["kind"] == "connect"]
    require(len(starts) == 2 and starts[0] == 0, f"{robot}: unexpected connections {starts}")
    confirmed = 0
    for first, last in zip(starts, [starts[1], len(packets)]):
        connection = packets[first:last]
        check_connection(connection, str(robot), topics)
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


async def run_readonly(folder, configuration, *, pair, topic, exercise, panel, check, timing=None):
    robots = pair.robots
    plugin = timing or SentryTrace
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{plugin.__module__}.{plugin.__name__}": {}}})
    trace = broker.plugins_manager.get_plugin(plugin.__name__)
    rows = trace.packets
    windows, originals, steps = {}, {}, []
    async with AsyncExitStack() as services:
        ports = {robot: services.enter_context(live_udp_port()) for robot in robots}
        services.callback(dump, folder / "steps.json", steps)
        services.callback(dump, folder / "broker.json", rows)
        if timing:
            services.callback(trace.save, folder, robots)
            # Keep watching until the console stops its publisher, even on a failed step.
            observer = services.enter_context(ExitStack())
        await broker.start()
        services.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        url, _, state, app = await services.enter_async_context(console_service(port, include_app=True))
        if timing:
            observer.enter_context(trace.watch(app.fastapi_app.state.simulator.mqtt_publisher))
        submit = await services.enter_async_context(simulator_page(url, folder, robots[0], True))
        for robot in robots:
            seat = folder / str(robot)
            seat.mkdir()
            config = seat / (pair.seat + ".json")
            title = f"RM27 live {pair.seat} " + uuid.uuid4().hex
            dump(config, {"mode": "simulation", "seat": pair.seat,
                          "window": {"title": title, "width": 1440, "height": 1440},
                          "mqtt": {"host": "127.0.0.1", "port": port, "robotId": robot},
                          "video": {"bindAddress": "127.0.0.1", "port": ports[robot]}})
            originals[config] = config.read_bytes()
            window = windows[robot] = await services.enter_async_context(open_window(config, title, configuration))
            await window.observe("ready", connectionValue="^订阅就绪$", seatLabel=f"^本地席位 · {pair.label}（只读）$")
        await exercise(submit, state, windows, broker, rows, steps)
        for window in windows.values():
            await window.action("stopButton")
            await panel(window, "stopped", connection="已停止")
    for config, original in originals.items():
        require(config.read_bytes() == original, f"changed read-only config {config}")
    for tcp in (port, urlsplit(url).port):
        check_closed(tcp)
    result = dict(configuration=configuration, closedTcp=[port, urlsplit(url).port], closedUdp=ports,
                  closedQt=[json.loads((w.evidence / "closed.json").read_text(encoding="utf-8"))["productPid"]
                            for w in windows.values()])
    check(rows, steps, result, robots=robots)
    senders = {r["clientId"] for r in rows if r["kind"] == "client-publish"}
    require(senders == {r["clientId"] for r in publications(rows, topic)}, f"unexpected publishers {senders}")
    result["confirmed"] = {str(robot): check_sessions(rows, robot, topic, pair.topics) for robot in robots}
    if timing:
        result["timing"] = trace.check()
    result["switchObservations"] = sum(len(views) for s in steps for views in s.get("transition", {}).values())
    return dict(result, passed=True, steps=len(steps), subscriptions=len(pair.topics),
                qtConnections=4, clientBusinessPublishes=0)


run_commanders = partial(run_readonly, pair=COMMANDERS)
