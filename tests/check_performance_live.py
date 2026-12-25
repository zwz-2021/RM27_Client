"""AT-029/060/062/063/066. Real referee controls, loopback MQTT and two infantry windows."""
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
from seat_sample_live import check_streams, inspect_wire
from simulator_publications import wait_for
from static_limits import STATIC, check_closed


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


def static_choices(fields):
    return fields.get("performance_system_shooter"), fields.get("performance_system_chassis")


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


def check_capture(shape, step, status):
    def contains(outer, inner):
        left, top, width, height = outer
        x, y, w, h = inner
        return left <= x < x + w <= left + width and top <= y < y + h <= top + height

    bounds = shape["bounds"]
    page, card = bounds["overviewPage"], bounds["performancePanel"]
    chassis, shooter = TEXT.get(step["wire"], EMPTY)
    expected = dict(performanceFreshness=status, performanceChassis=chassis, performanceShooter=shooter)
    require(shape["identity"] == f"ID {step['robot']} · 步兵" and shape["round"] == f"局号 {step['round']} / 3",
            f"wrong seat or round at {step['name']}: {shape}")
    require(shape["text"] == expected, f"performance changed before capture: {shape}, expected {expected}")
    require(contains((0, 0, shape["width"], shape["height"]), page) and contains(page, card)
            and all(contains(card, bounds[name]) for name in expected)
            and shape["viewport"] == bounds["performanceShooter"], f"clipped performance readout: {shape}")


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
        check_capture(shape, step, status)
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
            group.create_task(inspect_wire(rows, step, count, TOPIC, ROBOTS, static_choices))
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
    check_streams(rows, result["steps"], result, TOPIC, ROBOTS)
    for robot in ROBOTS:
        check_sessions(rows, robot, 2)
    result.update(qtConnections=4, subscriptions=len(INFANTRY_TOPICS), clientBusinessPublishes=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    logging.basicConfig(level=logging.ERROR)
    folder = ROOT / "logs" / datetime.now().strftime("check-performance-live-%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(f"AT-029/060/062/063/066 evidence: {folder}", flush=True)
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
