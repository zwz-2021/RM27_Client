"""AT-011/014/049/062/063. Edge sample editor to two real read-only commander windows."""
import argparse
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from functools import partial
import json
from time import monotonic
from urllib.parse import urlsplit
import uuid

from amqtt.broker import Broker

from check_commander_seat import COMMANDER_TOPICS
from check_heavy_seat import check_connection
from check_mqtt_receive import require
from check_outpost_stopped import simulator_page
from check_robot_module_status import console_service
from check_rune_live import publications
from check_rune_receive import dump
from check_sentry_status_panel import EMPTY, MOVING, panel
from check_sentry_status_publish import BLUE, EMPTY as OMITTED, RED, ZERO
from check_sentry_status_receive import STATIC, TOPIC, SentryLog
from check_udp_receive import exclusive_udp, open_window
from seat_sample_live import check_streams, inspect_wire
from simulator_publications import run_publication_check, wait_for
from static_limits import check_closed, static_fields


ROBOTS = (6, 106)
SNAPSHOT = "sentrySnapshot"
# §2.2.28. Form data and hand-written bytes, independent of both codecs.
ATTACK = (dict(posture_id=1, is_weakened=True, is_powered=True), "080110011801")
DEFENSE = (dict(posture_id=2, is_weakened=True, is_powered=False), "080210011800")
BARE = (dict(posture_id=2), "0802")
POWERED = (dict(is_powered=False), "1800")
TEXT = {ATTACK[1]: ("进攻", "是", "是"), DEFENSE[1]: ("防御", "是", "否"), RED[1]: MOVING,
        ZERO[1]: ("未知值 0", "否", "未提供"), BLUE[1]: ("未知值 4294967295", "是", "是"),
        BARE[1]: ("防御", "未提供", "未提供"), POWERED[1]: ("未提供", "未提供", "否"),
        OMITTED[1]: ("未提供", "未提供", "未提供")}


class SentryTrace(SentryLog):
    def _record(self, row, session, packet):
        if row["kind"] == "client-publish" and row["topic"] in (TOPIC, STATIC, "GameStatus"):
            row["hex"] = packet.payload.data.hex()
        super()._record(row, session, packet)


def check_sessions(rows, robot):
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
            elif row["kind"] == "client-puback" and pending.pop(row["id"], None) == TOPIC:
                confirmed += 1
        # The forced disconnect may interrupt an unrelated in-flight topic.
        require(TOPIC not in pending.values(), f"{robot}: missing posture PUBACKs {pending}")
    require(not any(r["kind"] == "client-publish" for r in packets), f"{robot}: unexpected business uplink")
    return confirmed


async def expiry(window, rows, step, previous):
    # Observe the change while the 5 Hz game and 1 Hz identity continue.
    # The window read has nonzero latency. Record both ends, relative to
    # the last broker delivery to this specific commander.
    last = publications(rows, TOPIC, step["robot"])[-1]
    samples = step["expiry"] = []
    async with asyncio.timeout(7):
        while True:
            before = monotonic()
            view = await window.action(SNAPSHOT)
            start, end = round(before - last["at"], 4), round(monotonic() - last["at"], 4)
            status = view["sentryFreshness"]
            values = view["sentryPosture"], view["sentryWeakened"], view["sentryPowered"]
            samples.append(dict(start=start, end=end, status=status, values=values))
            if status == "已过期":
                require(values == EMPTY and len(samples) > 1 and 2.9 <= end <= 5,
                        f"unexpected expiry after last delivery: {samples}")
                return
            require(status == "已收到" and values == TEXT[previous] and start < 3.5,
                    f"unexpected values before expiry: {samples}")
            await asyncio.sleep(.06)


async def disconnect(window, broker, rows, step, previous):
    # The form has just been cleared. Qt should still show the last fresh
    # report until the connection is actually lost.
    robot = str(step["robot"])
    old = broker.sessions[robot][1]
    await panel(window, step["name"] + "-before", TEXT[previous], "已收到")
    step["disconnect"] = len(rows)
    await old.writer.close()
    await panel(window, step["name"] + "-waiting", connection="等待重连")
    await wait_for(lambda: robot in broker.sessions and broker.sessions[robot][1] not in (None, old))
    await panel(window, step["name"] + "-resubscribed")
    require(not publications(rows[step["settled"]:], TOPIC), "unexpected report during reconnect")
    step["reconnected"] = len(rows)


async def read_window(window, robot, step, expired):
    active = robot == step["robot"]
    status = "未收到"
    if not active:
        status = "身份不符"
    elif step["wire"] is not None:
        status = "已收到"
    elif expired:
        status = "已过期"
    values = TEXT.get(step["wire"], EMPTY) if active else EMPTY
    await panel(window, step["name"], values, status,
                identityValue=f"^ID {robot} · 空中$" if active else "^—$",
                gameSummary=rf"^局号 {step['round']} / 3\s")


def first_delivery(rows, step):
    # The two clients receive identical bytes. Ignore the last tick on the
    # old identity even if its report happens to have the same payload.
    owner = None
    for row in rows[step["before"]:]:
        if row["clientId"] != str(step["robot"]) or row["kind"] != "broker-publish":
            continue
        if row["topic"] == STATIC:
            owner = static_fields(row["hex"])["robot_id"]
        elif row["topic"] == TOPIC and owner == step["robot"] and row["hex"] == step["wire"]:
            return row["at"]
    raise AssertionError(f"{step['name']}: no matching delivery")


@asynccontextmanager
async def watch_switch(windows, rows, step, previous):
    """Sample both panels from the browser click through a complete new tick."""
    if not previous or (previous["robot"], previous["round"]) == (step["robot"], step["round"]):
        yield
        return
    readings = step["transition"] = {str(robot): [] for robot in windows}
    stop = asyncio.Event()

    async def watch(window, robot):
        while not stop.is_set():
            start = monotonic()
            view = await window.action(SNAPSHOT)
            values = view["sentryPosture"], view["sentryWeakened"], view["sentryPowered"]
            status = view["sentryFreshness"]
            identity = view["identityValue"]
            game = view["gameSummary"].split(" · ")[0].strip()
            readings[str(robot)].append(dict(start=start, end=monotonic(), game=game, identity=identity,
                                             status=status, values=values))
            if status == "已收到":
                allowed = [TEXT[s["wire"]] for s in (previous, step) if s["robot"] == robot and s["wire"] is not None
                           and game == f"局号 {s['round']} / 3"]
                require(identity == f"ID {robot} · 空中" and values in allowed, f"{robot}: wrong seat or round {view}")
            else:
                require(values == EMPTY, f"{robot}: unbound values {view}")
            await asyncio.sleep(.05)

    async with asyncio.TaskGroup() as group:
        for robot, window in windows.items():
            group.create_task(watch(window, robot))
        try:
            yield
            if previous["robot"] != step["robot"] and step["wire"] is not None:
                selected = readings[str(step["robot"])]
                await wait_for(lambda: any(r["status"] == "已收到" for r in selected))
                first = next(r["end"] for r in selected if r["status"] == "已收到")
                delivery = first_delivery(rows, step)
                require(first >= delivery, f"{step['name']}: restored an old value before the new delivery")
                step["firstReadAfterDelivery"] = round(first - delivery, 5)
        finally:
            stop.set()
    require(all(readings.values()), f"missing transition observations at {step['name']}")


async def exercise(submit, state, windows, broker, rows, steps):
    selected, current = ROBOTS[0], 1
    samples = dict.fromkeys(ROBOTS)

    async def run(name, report=None, *, robot=None, next_round=False, expire=False, reconnect=False, count=1):
        nonlocal selected, current
        before = len(rows)
        print(f"Checking {name}", flush=True)
        action = "inspect"
        if robot is not None:
            selected = robot
        if next_round:
            current += 1
            samples.update(dict.fromkeys(ROBOTS))
        if report is not None or expire or reconnect:
            action = "save" if report is not None else "clear"
            samples[selected] = report
        sample, wire = samples[selected] or (None, None)
        step = dict(name=name, robot=selected, round=current, wire=wire, before=before)
        steps.append(step)
        async with watch_switch(windows, rows, step, steps[-2] if len(steps) > 1 else None):
            if robot is not None:
                await submit("seat", {"to": selected})
            if next_round:
                await submit("round", {"to": current, "total": 3})
            await submit("sentry-live", dict(action=action, step=name, robot=selected, round=current, sample=sample))
            web = await state()
            saved = web["sentryStatusSample"]
            require((web["currentRobotId"], web["gameStatus"]["current_round"], saved, web["mqttConnected"])
                    == (selected, current, sample, True) and all(type(saved[k]) is type(v) for k, v in (sample or {}).items()),
                    f"wrong HTTP state at {name}")
            step.update(settled=len(rows), saved=saved, generation=web["sentryStatusGeneration"])
            window = windows[selected]
            if reconnect:
                await disconnect(window, broker, rows, step, steps[-2]["wire"])
            async with asyncio.TaskGroup() as group:
                group.create_task(inspect_wire(rows, step, count, TOPIC, ROBOTS))
                if expire:
                    group.create_task(expiry(window, rows, step, steps[-2]["wire"]))
        async with asyncio.TaskGroup() as group:
            for seat, client in windows.items():
                group.create_task(read_window(client, seat, step, expire))
        await window.action("captureCommander")
        (window.evidence / "commander.png").rename(window.evidence / (name + ".png"))

    await run("red-opening")
    await run("red-moving", RED, count=4)
    await run("blue-opening", robot=106)
    await run("blue-defending", DEFENSE, count=4)
    await run("red-restored", robot=6)
    await run("blue-restored", robot=106)
    for robot, side in zip(ROBOTS, ("red", "blue")):
        await run(side + "-selected", robot=robot)
        await run(side + "-attack", ATTACK)
        await run(side + "-defense", DEFENSE)
        await run(side + "-bare", BARE)
        await run(side + "-movement", RED)
        await run(side + "-zero", ZERO)
        await run(side + "-powered-only", POWERED)
        await run(side + "-unknown", BLUE)
        await run(side + "-empty", OMITTED, count=3)
        await run(side + "-expired", expire=True)
        await run(side + "-recovered", RED)
        await run(side + "-reconnected", reconnect=True)
        await run(side + "-new", ATTACK if robot == 6 else DEFENSE)
    # Change the round with a fresh value still visible, then revisit the
    # other seat, which also had a stored sample.
    await run("blue-round-two", next_round=True)
    await run("blue-round-two-new", RED)
    await run("red-round-two", robot=6)
    await run("red-round-two-new", DEFENSE)
    await run("blue-final", robot=106)
    await run("blue-final-expired", expire=True)


async def verify(folder, *, configuration):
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
            title = "RM27 live sentry " + uuid.uuid4().hex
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
    check_streams(rows, steps, result, TOPIC, ROBOTS)
    senders = {r["clientId"] for r in rows if r["kind"] == "client-publish"}
    require(senders == {r["clientId"] for r in publications(rows, TOPIC)}, f"unexpected publishers {senders}")
    result["confirmed"] = {str(robot): check_sessions(rows, robot) for robot in ROBOTS}
    result["switchObservations"] = sum(len(views) for s in steps for views in s.get("transition", {}).values())
    return dict(result, passed=True, steps=len(steps), subscriptions=len(COMMANDER_TOPICS),
                qtConnections=4, clientBusinessPublishes=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    run_publication_check("AT-011/014/049/062/063", "sentry-status-live",
                          partial(verify, configuration=args.configuration))
