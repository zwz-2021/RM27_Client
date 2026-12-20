"""AT-029/062/063. Real referee controls, loopback MQTT and two infantry windows."""
import argparse
import asyncio
from contextlib import AsyncExitStack
from datetime import datetime
import logging
from time import monotonic
import traceback
from urllib.parse import urlsplit
import uuid

from amqtt.broker import Broker

from check_mqtt_receive import INFANTRY_TOPICS, ROOT, require
from check_outpost_stopped import simulator_page
from check_performance_panel import CHOICE, EMPTY, MISSING, OTHER, panel
from check_performance_publish import BLUE, EMPTY as OMITTED, RED, SENTRY_ONLY, TOPIC, UNKNOWN, ZERO
from check_performance_receive import SelectionLog
from check_robot_module_status import console_service
from check_rune_live import ROBOTS, check_sessions, publications, ready
from check_rune_receive import dump
from check_udp_receive import exclusive_udp, open_window
from simulator.protocol.rm27_base_pb2 import GameStatus
from simulator_publications import wait_for
from static_limits import STATIC, check_closed, static_fields


# Each pair is a form input and an independent hand-written §2.2.24 payload.
# None means no publication. A zero-byte PUBLISH is a real, fresh report.
CHASSIS = ({"chassis": 1}, "1001")
TEXT = {RED[1]: CHOICE, BLUE[1]: OTHER, OMITTED[1]: MISSING, SENTRY_ONLY[1]: MISSING,
        ZERO[1]: ("未提供", "未知值 0"), CHASSIS[1]: ("血量优先", "未提供"),
        UNKNOWN[1]: ("未知值 0", "未知值 4294967295")}
SNAPSHOT = "performanceSnapshot"


class PerformanceTrace(SelectionLog):
    def _record(self, row, session, packet):
        if row["kind"] == "client-publish" and row["topic"] in (TOPIC, STATIC, "GameStatus"):
            row["hex"] = packet.payload.data.hex()
        super()._record(row, session, packet)


def game(row):
    msg = GameStatus.FromString(bytes.fromhex(row["hex"]))
    require(msg.total_rounds == 3 and msg.current_round in (1, 2), f"unexpected game: {msg}")
    return msg.current_round


def static_choices(fields):
    return fields.get("performance_system_shooter"), fields.get("performance_system_chassis")


def check_trace(rows, steps, result):
    # Follow the actual ordering on each connection, including web transitions.
    # Both deliberate disconnects happen after clearing, so no missing report
    # is excused. Reconnecting clients must receive fresh context first.
    streams = []
    sent = publications(rows, TOPIC)
    sources = {r["clientId"] for r in sent}
    require(len(sources) == 1 and next(iter(sources)).startswith("rm27_simulator_"),
            f"expected one simulator publisher: {sources}")
    # A static edit or seat switch must not trigger an extra immediate report.
    # Long gaps are expected when the selected seat has no sample.
    gaps = [b["at"] - a["at"] for a, b in zip(sent, sent[1:])]
    require(gaps and min(gaps) >= .8, f"unexpected burst across form operations: {gaps}")
    result["minimumSourceInterval"] = round(min(gaps), 4)
    for robot in (None, *ROBOTS):
        stream = []
        owner = current = identity = previous = None
        step = 0
        for i, row in enumerate(rows):
            if robot is not None:
                if row["clientId"] != str(robot):
                    continue
                if row["kind"] == "connect":
                    owner = current = identity = None
                if row["kind"] != "broker-publish":
                    continue
            elif row["kind"] != "client-publish" or row["clientId"] not in sources:
                continue
            if row["topic"] == "GameStatus":
                current = game(row)
            elif row["topic"] == STATIC:
                owner = static_fields(row["hex"])["robot_id"]
                identity = i
            elif row["topic"] == TOPIC:
                require(identity is not None and current and (previous is None or previous < identity),
                        f"{robot}: repeated or unbound report at {i}")
                require(not row["retain"] and row["qos"] in (0, 1), f"invalid delivery: {row}")
                item = (owner, current, row["hex"])
                if robot is None:
                    require(row["qos"] == 0, f"invalid simulator PUBLISH: {row}")
                    while step + 1 < len(steps) and steps[step + 1]["before"] <= i:
                        step += 1
                    # While clicking, one last tick may still belong to the previous form.
                    first = step - 1 if step and i < steps[step]["settled"] else step
                    allowed = [(s["robot"], s["round"], s["wire"]) for s in steps[first:step + 1]]
                    require(item in allowed, f"unexpected report at {i}: {item}, allowed {allowed}")
                stream.append(item)
                previous = i
        streams.append(stream)
    require(streams[0] and streams[0] == streams[1] == streams[2], "source and seat deliveries differ")
    for robot in ROBOTS:
        check_sessions(rows, robot, 2)
    result.update(published=len(streams[0]), delivered=[len(s) for s in streams[1:]],
                  qtConnections=4, subscriptions=len(INFANTRY_TOPICS), clientBusinessPublishes=0,
                  sourceQoS=0, deliveryQoS=sorted({r["qos"] for r in rows if r["kind"] == "broker-publish"
                                                  and r["topic"] == TOPIC}), retained=False)


async def inspect_wire(rows, step, count):
    start = step.get("reconnected", step["settled"])
    # Use the next complete interval after the form is settled. A static edit
    # may also send an immediate identity, independent of the periodic report.
    await wait_for(lambda: publications(rows[start:], "GameStatus"))
    clock = next(i for i in range(start, len(rows))
                 if rows[i]["kind"] == "client-publish" and rows[i]["topic"] == "GameStatus")
    # The 5 Hz clock can fall between an identity and its 1 Hz report.
    # Start each stream at its next identity, never halfway through a tick.
    # check_trace still accounts for every report preceding this interval.
    expected = step["wire"]
    topic, needed = (STATIC, 2) if expected is None else (TOPIC, count)

    def interval(dest, end=None):
        segment = rows[clock:end]
        identities = publications(segment, STATIC, dest)
        if not identities:
            return []
        return segment[segment.index(identities[0]):]

    await wait_for(lambda: all(len(publications(interval(dest), topic, dest)) >= needed
                               for dest in (None, *ROBOTS)))
    if expected is None:
        await asyncio.sleep(.15)
    end = len(rows)
    step.update(clock=clock, end=end)
    for dest in (None, *ROBOTS):
        segment = interval(dest, end)
        identities = publications(segment, STATIC, dest)
        sync = publications(segment, TOPIC, dest)
        clocks = publications(rows[clock:end], "GameStatus", dest)
        require(clocks and all(game(r) == step["round"] for r in clocks), f"{dest}: wrong or missing round")
        require(identities and all((f["robot_id"], static_choices(f)) == (step["robot"], step["static"])
                                   for f in (static_fields(r["hex"]) for r in identities)),
                f"{dest}: unexpected static identity or performance at {step}")
        if expected is None:
            require(len(identities) >= 2 and len(clocks) >= 5 and not sync, f"{dest}: expected live silence at {step}")
            continue
        # A destination may already have begun the following tick. Count
        # completed ticks up to its last report, then check every payload.
        ticks = [r for r in identities if sync and r["at"] <= sync[-1]["at"]]
        require(len(ticks) == len(sync) >= count and all(r["hex"] == expected for r in sync)
                and identities[0]["at"] <= sync[0]["at"], f"{dest}: wrong order or value at {step}: {sync}")
        if len(sync) > 1:
            gaps = [round(b["at"] - a["at"], 4) for a, b in zip(sync, sync[1:])]
            require(all(.8 <= g <= 1.2 for g in gaps), f"{dest}: wrong cadence {gaps}")
            step.setdefault("intervals", {})[str(dest or "source")] = gaps


async def expiry(window, rows, step, previous):
    last = publications(rows, TOPIC, step["robot"])[-1]
    samples = step["expiry"] = []
    async with asyncio.timeout(7):
        while True:
            before = monotonic()
            view = await window.action(SNAPSHOT)
            after = monotonic()
            start, end = round(before - last["at"], 4), round(after - last["at"], 4)
            status = view["performanceFreshness"]
            values = view["performanceChassis"], view["performanceShooter"]
            samples.append(dict(start=start, end=end, status=status, values=values))
            if status == "已过期":
                require(values == EMPTY and len(samples) > 1 and 2.9 <= end <= 5,
                        f"unexpected expiry after last delivery: {samples}")
                return
            require(status == "已收到" and values == TEXT[previous] and start < 3.5,
                    f"unexpected values before expiry: {samples}")
            await asyncio.sleep(.06)


async def qt(window, robot, step, expired, capture):
    active = robot == step["robot"]
    wire = step["wire"] if active else None
    status = "已收到" if wire is not None else "已过期" if expired and active else "未收到"
    expected = dict(identityValue=f"^ID {robot} · 步兵$" if active else "^—$",
                    gameSummary=rf"^局号 {step['round']} / 3\s",
                    runeFreshness="^已收到$" if active else "^未收到$")
    if active:
        gun, base = step["static"]
        shooter = {1: "冷却", 2: "爆发"}[gun]
        chassis = {1: "血量", 2: "功率"}[base]
        expected["staticSummary"] = rf"(?s)发射性能\s+{shooter}.*底盘性能\s+{chassis}"
    await panel(window, step["name"], TEXT.get(wire, EMPTY), freshness=status, snapshot_action=SNAPSHOT, **expected)
    if capture and active:
        shape = await window.action("capturePerformance")
        x, y, w, h = shape["viewport"]
        require(0 <= x < x + w <= shape["width"] and 0 <= y < y + h <= shape["height"],
                f"performance readout outside window: {shape}")
        step["capture"] = shape
        (window.evidence / "performance.png").rename(window.evidence / (step["name"] + ".png"))


async def disconnect(window, broker, rows, step):
    # Clear in the browser while the old reading is still fresh in Qt.
    # Silence cannot by itself change it to "未收到" before the 3 s boundary.
    robot = str(step["robot"])
    previous = broker.sessions[robot][1]
    view = await window.action(SNAPSHOT)
    require(view["performanceFreshness"] == "已收到", f"missing reading before disconnect: {view}")
    step["disconnect"] = len(rows)
    await previous.writer.close()
    await panel(window, step["name"] + "-waiting", connection="等待重连", snapshot_action=SNAPSHOT)
    await wait_for(lambda: robot in broker.sessions and broker.sessions[robot][1] not in (None, previous))
    await ready(rows, robot)
    require(not publications(rows[step["settled"]:], TOPIC), "unexpected selection during reconnect")
    step["reconnected"] = len(rows)


async def exercise(submit, state, windows, broker, rows, result):
    selected, current = 3, 1
    static = dict.fromkeys(ROBOTS, (1, 1))
    samples = dict.fromkeys(ROBOTS)
    steps = result["steps"]

    async def run(name, action="inspect", report=None, *, robot=None, fields=None, expire=False,
                  reconnect=False, count=1, capture=False):
        nonlocal current, selected
        print(f"Checking {name}", flush=True)
        before = len(rows)
        extra = {}
        if robot is not None:
            await submit("seat", {"to": robot})
            selected = robot
        if action == "round":
            current += 1
            await submit("round", {"to": current, "total": 3})
            samples.update(dict.fromkeys(ROBOTS))
            action = "inspect"
        if action == "reset":
            samples.update(dict.fromkeys(ROBOTS))
            static.update(dict.fromkeys(ROBOTS, (1, 1)))
        elif action == "static":
            static[selected] = fields
            extra = dict(shooter=fields[0], chassis=fields[1])
        elif action in ("save", "clear"):
            samples[selected] = report
        sample, wire = samples[selected] if samples[selected] is not None else (None, None)
        step = dict(name=name, robot=selected, round=current, static=static[selected], wire=wire, before=before)
        steps.append(step)
        await submit("performance-live", dict(action=action, step=name, robot=selected, round=current,
                                              sample=sample, **extra))
        web = await state()
        require((web["currentRobotId"], web["gameStatus"]["current_round"], web["performanceSample"],
                 static_choices(web["robotStaticStatus"]), web["mqttConnected"])
                == (selected, current, sample, static[selected], True), f"wrong HTTP state at {name}")
        step.update(settled=len(rows), saved=sample, generation=web["performanceGeneration"])
        if reconnect:
            await disconnect(windows[selected], broker, rows, step)
        async with asyncio.TaskGroup() as group:
            group.create_task(inspect_wire(rows, step, count))
            if expire:
                group.create_task(expiry(windows[selected], rows, step, steps[-2]["wire"]))
        async with asyncio.TaskGroup() as group:
            for seat, window in windows.items():
                group.create_task(qt(window, seat, step, expire, capture))

    await run("red-opening", capture=True)
    await run("red-static-only", "static", fields=(2, 1))
    await run("red-full", "save", RED, count=4, capture=True)
    await run("red-static-changed", "static", fields=(2, 2), capture=True)
    await run("blue-opening", robot=103, capture=True)
    await run("blue-full", "save", BLUE, count=4, capture=True)
    await run("red-restored", robot=3, capture=True)
    await run("red-zero", "save", ZERO, capture=True)
    await run("red-chassis-only", "save", CHASSIS)
    await run("red-sentry-only", "save", SENTRY_ONLY, capture=True)
    await run("red-unknown", "save", UNKNOWN, capture=True)
    await run("red-empty", "save", OMITTED, count=3, capture=True)
    await run("red-expired", "clear", expire=True, capture=True)
    await run("red-recovered", "save", RED)
    await run("red-reconnected", "clear", reconnect=True, capture=True)
    await run("red-new", "save", UNKNOWN)
    await run("blue-restored", robot=103, capture=True)
    await run("blue-reconnected", "clear", reconnect=True, capture=True)
    await run("blue-new", "save", ZERO, capture=True)
    await run("blue-reset", "reset", expire=True, capture=True)
    await run("red-after-reset", robot=3)
    await run("red-before-round", "save", BLUE)
    await run("blue-before-round", robot=103)
    await run("blue-unknown", "save", UNKNOWN, capture=True)
    await run("blue-round-two", "round", capture=True)
    await run("red-round-two", robot=3)
    await run("red-last", "save", RED, capture=True)
    await run("blue-last", robot=103)
    await run("blue-empty", "save", OMITTED, capture=True)
    await run("blue-expired", "clear", expire=True, capture=True)


async def verify(configuration, folder, result):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{__name__}.PerformanceTrace": {}}})
    rows = broker.plugins_manager.get_plugin("PerformanceTrace").packets
    windows, ports = {}, {}
    async with AsyncExitStack() as services:
        services.callback(dump, folder / "broker.json", rows)
        await broker.start()
        services.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        url, _, state = await services.enter_async_context(console_service(port))
        submit = await services.enter_async_context(simulator_page(url, folder, 3, True))
        for robot in ROBOTS:
            seat = folder / str(robot)
            seat.mkdir()
            config = seat / "infantry.json"
            title = "RM27 live performance " + uuid.uuid4().hex
            with exclusive_udp(0) as reservation:
                ports[robot] = reservation.getsockname()[1]
            dump(config, {"mode": "simulation", "seat": "infantry",
                          "window": {"title": title, "width": 1440, "height": 1720},
                          "mqtt": {"host": "127.0.0.1", "port": port, "robotId": robot},
                          "video": {"bindAddress": "127.0.0.1", "port": ports[robot]}})
            windows[robot] = await services.enter_async_context(open_window(config, title, configuration))
            await ready(rows, robot)
        await exercise(submit, state, windows, broker, rows, result)
        for window in windows.values():
            await window.action("stopButton")
            await panel(window, "stopped", connection="已停止", snapshot_action=SNAPSHOT)
    for udp in ports.values():
        with exclusive_udp(udp):
            pass
    for tcp in (port, urlsplit(url).port):
        check_closed(tcp)
    result.update(closedTcp=[port, urlsplit(url).port], closedUdp=ports)
    check_trace(rows, result["steps"], result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    logging.basicConfig(level=logging.ERROR)
    folder = ROOT / "logs" / datetime.now().strftime("check-performance-live-%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(f"AT-029/062/063 evidence: {folder}", flush=True)
    result = {"configuration": args.configuration, "passed": False, "steps": []}
    try:
        asyncio.run(verify(args.configuration, folder, result))
        result["passed"] = True
    except Exception:
        (folder / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
    finally:
        dump(folder / "summary.json", result)
    print(f"PASS: {len(result['steps'])} form checks, {result['published']} reports, both Qt windows, no business uplink.")


if __name__ == "__main__":
    main()
