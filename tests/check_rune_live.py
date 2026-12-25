"""AT-048/060/062/063/065/066. Real Edge controls, one local referee stream and two read-only Qt windows."""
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
from check_robot_module_status import console_service
from check_rune_panel import EMPTY, NO_EVENTS, PENDING, VALID, panel
from check_rune_publish import IDLE, PROGRESS, STARTED, TOPIC
from check_rune_receive import dump
from check_udp_receive import exclusive_udp, open_window
from live_delivery import DeliveryTrace, check_deliveries
from panel_layout import check_panel_capture
from simulator.protocol.rm27_base_pb2 import GameStatus, RobotStaticStatus
from simulator_publications import wait_for
from static_limits import check_closed


ROBOTS = (3, 103)
UNBOUND = dict(NO_EVENTS, runeEventStatus="等待本机器人身份$", runeResultEventStatus="等待本机器人身份$")
ZERO = r"^0\s*个$"
NA = "^原值 0 · 不适用$"
INACTIVE = ("^未激活$", ZERO, NA)
SMALL = ("^正在激活 · 小机关$", ZERO, NA)
LARGE = ("^正在激活 · 大机关$", ZERO, "^原值 0 · 暂无有效成绩$")
AMBIGUOUS = ("^正在激活 · 大小待定$", ZERO, "^原值 0 · 待核对$")


def check_rune_deliveries(rows, result):
    check_deliveries(rows, result["interruptions"], TOPIC, result)
    sources = [i for i, r in enumerate(rows) if r["kind"] == "client-publish" and r["topic"] == TOPIC]
    publishers = {rows[i]["clientId"] for i in sources}
    require(len(publishers) == 1 and next(iter(publishers)).startswith("rm27_simulator_")
            and all(type(rows[i].get("connection")) is int and rows[i]["connection"] == 1
                    and type(rows[i].get("qos")) is int and rows[i]["qos"] == 0 and rows[i].get("retain") is False
                    and rows[i].get("hex") in (IDLE[0], STARTED[0], PROGRESS[0]) for i in sources),
            "unexpected rune source, sample, QoS or retain flag")
    result.update(published=len(sources), delivered={}, runeConnections=[])
    matched = {item["index"]: item for item in result["acknowledgements"]["matched"]}
    for link in result["acknowledgements"]["connections"]:
        client, number = link["clientId"], link["connection"]
        context = f"{client}/{number}"
        indices = [i for i in range(link["connect"], link["boundary"])
                   if rows[i]["clientId"] == client and rows[i].get("connection") == number]
        requests = [i for i in indices if rows[i]["kind"] == "subscribe"
                    and any(t == TOPIC for t, _ in rows[i]["topics"])]
        require(len(requests) == 1, f"{context}: expected one rune subscription")
        request = rows[requests[0]]
        subscription_id = request.get("id")
        require(type(subscription_id) is int and 1 <= subscription_id <= 65535, f"{context}: invalid rune subscription ID")
        acks = [i for i in indices if rows[i]["kind"] == "suback" and rows[i].get("id") == subscription_id]
        require([tuple(t) for t in request["topics"]] == [(TOPIC, 1)] and type(request["topics"][0][1]) is int
                and len(acks) == 1 and requests[0] < acks[0] and type(rows[acks[0]]["id"]) is int
                and rows[acks[0]]["codes"] == [1] and type(rows[acks[0]]["codes"][0]) is int,
                f"{context}: incorrect rune subscription or SUBACK")

        # The simulator is already publishing before either window opens and
        # continues while one seat is offline. Compare only this subscription.
        suback = acks[0]
        expected = [i for i in sources if suback < i < link["boundary"]]
        received = [i for i in indices if rows[i]["kind"] == "broker-publish" and rows[i]["topic"] == TOPIC]
        require(received and len(expected) == len(received),
                f"{context}: expected {len(expected)} rune reports, got {len(received)}")
        # One delivery per source interval. Equal bytes in consecutive
        # reports must not hide a missing report followed by a duplicate.
        for sent, delivery, limit in zip(expected, received, expected[1:] + [link["boundary"]], strict=True):
            source, packet = rows[sent], rows[delivery]
            require(sent < delivery < limit and rows[suback]["at"] <= source["at"] <= packet["at"]
                    and packet.get("retain") is False and source["hex"] == packet.get("hex") and delivery in matched,
                    f"{context}: wrong rune delivery {delivery} for source {sent}")
            matched[delivery]["sourceIndex"] = sent
        result["runeConnections"].append(dict(clientId=client, connection=number, subscribe=requests[0],
                                               suback=suback, readyAt=rows[suback]["at"],
                                               boundary=link["boundary"], delivered=len(received)))
        result["delivered"][client] = result["delivered"].get(client, 0) + len(received)
    require(result["delivered"] == result["confirmed"], "missing rune PUBACKs")


def check_sessions(packets, robot, connections):
    rows = [r for r in packets if r["clientId"] == str(robot)]
    starts = [i for i, row in enumerate(rows) if row["kind"] == "connect"]
    require(len(starts) == connections and starts[0] == 0, f"{robot}: unexpected attempts {starts}")
    for first, last in zip(starts, starts[1:] + [len(rows)]):
        segment = rows[first:last]
        requests = [r for r in segment if r["kind"] == "subscribe"]
        require(segment[0]["cleanSession"] and sorted(t for r in requests for t in r["topics"])
                == sorted((topic, 1) for topic in INFANTRY_TOPICS)
                and sorted((r["id"], [1]) for r in requests)
                == sorted((r["id"], r["codes"]) for r in segment if r["kind"] == "suback"),
                f"{robot}: incorrect subscriptions or acknowledgements")
    require(not any(r["kind"] == "client-publish" for r in rows), f"{robot}: unexpected business publication")


def matching_clock(row, current, second):
    game = GameStatus.FromString(bytes.fromhex(row["hex"]))
    if game.current_round != current or game.total_rounds != 3 or not game.HasField("current_stage"):
        return False
    if second is None:
        return game.current_stage == 0
    return (game.current_stage, game.stage_elapsed_sec, game.is_paused) == (4, second, True)


def publications(rows, topic, client=None):
    kind = "client-publish" if client is None else "broker-publish"
    return [r for r in rows if r["kind"] == kind and r["topic"] == topic
            and (client is None or r["clientId"] == str(client))]


def check_split_tick(packets, clock, start, selected, current, second, expected):
    # The 5 Hz clock may land between the preceding identity and its 1 Hz
    # rune report. Prove that pair on all three streams before checking
    # the next complete tick. A silent step must still have no report.
    tail = packets[clock:start]
    if not any(publications(tail, TOPIC, client) for client in (None, *ROBOTS)):
        return

    def previous(topic, end):
        for i in range(end - 1, -1, -1):
            if packets[i]["kind"] == "client-publish" and packets[i]["topic"] == topic:
                return i
        raise AssertionError(f"rune report without preceding {topic}")

    identity = previous("RobotStaticStatus", clock)
    if not publications(tail, TOPIC):
        # An earlier publish can be in flight at the sampling boundary.
        # Every late delivery still needs its own matching source sample.
        history = publications(packets[identity:clock], TOPIC)
        require(len(history) == 1 and history[0]["clientId"] == packets[identity]["clientId"],
                "rune delivery without a unique source report")
        for robot in ROBOTS:
            late = publications(tail, TOPIC, robot)
            if late:
                require(len(publications(packets[identity:start], TOPIC, robot)) == 1
                        and late[0]["hex"] == history[0]["hex"], f"{robot}: invalid late rune delivery")
        return

    require(expected, "unexpected rune report during silence")
    begin = previous("GameStatus", identity)
    require(not any(r["kind"] == "connect" for r in packets[identity:start]),
            "split rune tick across a reconnect")
    for client in (None, *ROBOTS):
        # A newly reconnected seat can only see clocks in its own session.
        joined = [i for i in range(begin, identity)
                  if packets[i]["kind"] == "connect" and packets[i]["clientId"] == str(client)]
        segment = packets[joined[-1] if joined else begin:start]
        clocks = publications(segment, "GameStatus", client)
        identities = publications(segment, "RobotStaticStatus", client)
        reports = publications(segment, TOPIC, client)
        require(len(identities) == len(reports) == 1 and len(clocks) >= (1 if joined else 2),
                f"{client}: incomplete or repeated split rune tick")
        owner, report = identities[0], reports[0]
        if client is None:
            require(report["clientId"] == owner["clientId"] == packets[start]["clientId"]
                    and report["qos"] == 0 and not report["retain"], "invalid split rune publication")
        require(RobotStaticStatus.FromString(bytes.fromhex(owner["hex"])).robot_id == selected
                and owner["hex"] == packets[identity]["hex"] and report["hex"] == expected[0],
                f"{client}: wrong identity or sample in split rune tick")
        tick = clocks[0 if joined else 1]
        require((joined or clocks[0]["at"] <= owner["at"])
                and owner["at"] <= tick["at"] <= report["at"]
                and all(matching_clock(r, current, second) for r in clocks),
                f"{client}: wrong time or order in split rune tick")


async def inspect_tick(packets, selected, current, second, expected):
    # Wait for the 5 Hz clock update first. A separate 1 Hz tick can overlap a web edit.
    offset = len(packets)
    await wait_for(lambda: any(matching_clock(r, current, second)
                               for r in publications(packets[offset:], "GameStatus")))
    clock = next(i for i, r in enumerate(packets[offset:], offset)
                 if r["kind"] == "client-publish" and r["topic"] == "GameStatus"
                 and matching_clock(r, current, second))
    # The broker may still be forwarding the previous report when the next
    # clock arrives. Follow the next source identity and its two deliveries.
    await wait_for(lambda: publications(packets[clock:], "RobotStaticStatus"))
    start = next(i for i, r in enumerate(packets[clock:], clock)
                 if r["kind"] == "client-publish" and r["topic"] == "RobotStaticStatus")
    check_split_tick(packets, clock, start, selected, current, second, expected)
    if expected:
        await wait_for(lambda: all(publications(packets[start:], TOPIC, robot) for robot in ROBOTS))
    else:
        await wait_for(lambda: all(len(publications(packets[start:], "RobotStaticStatus", robot)) >= 2
                                   for robot in ROBOTS))
        boundary = publications(packets[start:], "RobotStaticStatus")[1]["at"]
        await wait_for(lambda: any(r["at"] > boundary + .1 for r in publications(packets[start:], "GameStatus")))
    end = len(packets)
    for client in (None, *ROBOTS):
        clocks = publications(packets[clock:end], "GameStatus", client)
        identities = publications(packets[start:end], "RobotStaticStatus", client)
        runes = publications(packets[start:end], TOPIC, client)
        context = f"client={client}, seat={selected}, round={current}, elapsed={second}"
        owners = [RobotStaticStatus.FromString(bytes.fromhex(r["hex"])).robot_id for r in identities]
        require(owners and set(owners) == {selected}, f"wrong identity: {context}, got {owners}")
        require(any(r["at"] <= identities[0]["at"] and matching_clock(r, current, second) for r in clocks)
                and matching_clock(clocks[-1], current, second), f"missing or wrong game clock: {context}")
        if expected:
            require(len(identities) == len(runes) == 1 and runes[0]["hex"] == expected[0]
                    and identities[0]["at"] <= runes[0]["at"],
                    f"{client}: wrong order or sample at {second}s: {runes}")
        else:
            require(len(identities) >= 2 and not runes, f"{client}: missing live ticks or expected silence at {second}s")
    return clock, start, end


async def ready(packets, robot):
    def confirmed():
        count = 0
        for row in reversed(packets):
            if row["clientId"] != str(robot):
                continue
            if row["kind"] == "connect":
                return count == len(INFANTRY_TOPICS)
            if row["kind"] == "suback" and row["codes"] == [1]:
                count += 1
        return False
    await wait_for(confirmed)


async def watch_expiry(window, packets, robot, step):
    # Bound the UI change between successive real reads. The times include
    # MQTT delivery and UI Automation latency, not just the Qt timer.
    samples = step["expirySamples"] = []
    last = publications(packets, TOPIC, robot)[-1]["at"]
    async with asyncio.timeout(7):
        while True:
            before = monotonic()
            view = await window.action("runeSnapshot")
            after = monotonic()
            status = view.get("runeFreshness")
            samples.append(dict(start=round(before - last, 4), end=round(after - last, 4), status=status))
            if status == "已过期":
                break
            require(status == "已收到", f"unexpected reading while waiting for expiry: {view}")
            await asyncio.sleep(.06)
    age = after - last
    step["observedExpiredAfter"] = round(age, 3)
    require(len(samples) >= 2 and 2.9 <= age <= 5,
            f"{step['name']}: expiry not observed around 3s after last delivery: {samples}")


async def exercise(submit, windows, broker, packets, result):
    selected = 3
    current = 1
    second = None
    scene = None

    async def form(action, step, **extra):
        await submit("rune-live", dict(action=action, step=step, expected=scene, **extra))

    async def scenario(value, kind, red, blue, *, team=None):
        nonlocal scene, second
        second = value
        scene = dict(second=second, type=kind, red=red, blue=blue)
        if team:
            await form("start", f"{team}-start-{second}", team=team)
        else:
            await form("clock", f"clock-{second}", second=second)

    async def switch(robot):
        nonlocal selected
        await submit("seat", {"to": robot})
        selected = robot

    async def observe(name, wire=None, fields=EMPTY, *, expired=False, capture=False):
        print(f"Checking {name} on {selected} in round {current} at {second}", flush=True)
        stage = "^未开始$" if second is None else "^比赛阶段$"
        game = rf"(?s)^局号 {current} / 3\s"
        if second is not None:
            game += rf".*已过 {second} 秒\s+·\s+暂停 是"
        step = dict(name=name, selected=selected, round=current, second=second, wire=wire and wire[0])
        result["steps"].append(step)

        async def read(robot, window):
            matched = robot == selected
            freshness = "未收到"
            if matched and (wire or expired):
                freshness = "已过期" if expired else "已收到"
            if expired and matched:
                await watch_expiry(window, packets, robot, step)
            view = await panel(window, name, fields if matched else EMPTY, freshness=freshness,
                               snapshot_action="runeSnapshot", RuneStatusSyncStatus=f"^{freshness}$",
                               identityValue=f"^ID {robot} · 步兵$" if matched else "^—$",
                               gameValue=stage, gameSummary=game, **(NO_EVENTS if matched else UNBOUND))
            if capture and matched:
                shape = await window.action("captureRune")
                expected = {key: view[key] for key in ("runeFreshness", "runeStatus", "runeArms", "runeAverage")}
                check_panel_capture(shape, name, robot, current, expected, panel="runePanel", surface="runeAverage")
                require(shape["gameSummary"] == view["gameSummary"], f"{name}: game clock changed at capture")
                step["capture"] = shape
                (window.evidence / "rune.png").rename(window.evidence / f"{name}.png")

        # During silence keep observing the live clock and identities in parallel with Qt expiry.
        if expired:
            async with asyncio.TaskGroup() as tasks:
                tick = tasks.create_task(inspect_tick(packets, selected, current, second, wire))
                for robot, window in windows.items():
                    tasks.create_task(read(robot, window))
            first, identity, last = tick.result()
        else:
            first, identity, last = await inspect_tick(packets, selected, current, second, wire)
            async with asyncio.TaskGroup() as tasks:
                for robot, window in windows.items():
                    tasks.create_task(read(robot, window))
        step.update(first=first, identity=identity, end=last)

    async def reconnect():
        client = str(selected)
        previous = broker.sessions[client][1]
        cut = dict(clientId=client, connection=1, action="disconnect", start=len(packets), requestedAt=monotonic())
        result["interruptions"].append(cut)
        await previous.writer.close()
        await wait_for(lambda: client in broker.sessions and broker.sessions[client][1] is not previous
                       and broker.sessions[client][1] is not None)
        await ready(packets, selected)
        cut.update(end=len(packets), observedAt=monotonic())

    await observe("opening", IDLE, INACTIVE)
    await form("manual", "manual")
    await observe("manual", PROGRESS, PENDING, capture=True)
    await form("begin", "begin")
    await scenario(90, 1, [1, 2], [1, 2])
    await observe("scenario-masks-manual", IDLE, INACTIVE)
    await scenario(90, 1, [2, 1], [1, 2], team="red")
    await observe("red-start", STARTED, SMALL)
    await switch(103)
    await observe("blue-unaffected", IDLE, INACTIVE)
    await switch(3)
    await scenario(109, 1, [2, 1], [1, 2])
    await observe("red-small-19", STARTED, SMALL, capture=True)
    await scenario(110, 1, [1, 1], [1, 2])
    await observe("red-small-20", IDLE, INACTIVE, capture=True)

    await switch(103)
    await scenario(160, 1, [1, 1], [1, 2])
    await scenario(160, 1, [1, 1], [2, 1], team="blue")
    await observe("blue-start", STARTED, SMALL)
    await scenario(179, 1, [1, 1], [2, 1])
    await observe("blue-small-19", STARTED, SMALL, capture=True)
    await scenario(180, 2, [1, 1], [None, 1])
    await observe("blue-unresolved", expired=True, capture=True)
    await reconnect()
    await observe("blue-reconnected-still-unknown", capture=True)

    await switch(3)
    await observe("large-opening", IDLE, INACTIVE)
    await scenario(180, 2, [2, 0], [None, 1], team="red")
    await observe("large-after-idle", STARTED, LARGE)
    await scenario(199, 2, [2, 0], [None, 1])
    await observe("red-large-19", STARTED, LARGE, capture=True)
    # The new connection cannot infer that this attempt started after the phase change.
    await reconnect()
    await observe("red-reconnected-at-199", STARTED, AMBIGUOUS, capture=True)
    await scenario(200, 2, [1, 0], [None, 1])
    await observe("red-large-20", IDLE, INACTIVE, capture=True)
    await scenario(255, 2, [1, 1], [None, 2])
    await scenario(255, 2, [2, 0], [None, 2], team="red")
    await observe("red-later-large", STARTED, LARGE)
    await scenario(254, None, [None, None], [None, None])
    await observe("red-rewound", expired=True, capture=True)
    await switch(103)
    await observe("blue-rewound")
    await switch(3)
    await observe("red-reselected-without-data")
    scene = None
    await form("end", "restore")
    await observe("restored-manual", PROGRESS, VALID, capture=True)
    current = 2
    await submit("round", {"to": current, "total": 3})
    await form("inspect", "new-round")
    await observe("new-round", IDLE, INACTIVE, capture=True)
    await switch(103)
    await observe("blue-new-round", IDLE, INACTIVE)


async def verify(configuration, folder, result):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{DeliveryTrace.__module__}.DeliveryTrace": {}}})
    packets = broker.plugins_manager.get_plugin("DeliveryTrace").packets
    windows, ports = {}, {}
    result["interruptions"] = []
    async with AsyncExitStack() as services:
        services.callback(dump, folder / "broker.json", packets)
        await broker.start()
        services.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        url, _, _ = await services.enter_async_context(console_service(port))
        submit = await services.enter_async_context(simulator_page(url, folder, 3, True))
        for robot in ROBOTS:
            seat = folder / str(robot)
            seat.mkdir()
            config = seat / "infantry.json"
            title = "RM27 live rune " + uuid.uuid4().hex
            with exclusive_udp(0) as reservation:
                ports[robot] = reservation.getsockname()[1]
            dump(config, {"mode": "simulation", "seat": "infantry",
                          "window": {"title": title, "width": 1280, "height": 1560},
                          "mqtt": {"host": "127.0.0.1", "port": port, "robotId": robot},
                          "video": {"bindAddress": "127.0.0.1", "port": ports[robot]}})
            windows[robot] = await services.enter_async_context(open_window(config, title, configuration))
            await ready(packets, robot)
        await exercise(submit, windows, broker, packets, result)
        for robot, window in windows.items():
            stop = dict(clientId=str(robot), connection=2, action="stop", start=len(packets), requestedAt=monotonic())
            result["interruptions"].append(stop)
            await window.action("stopButton")
            await panel(window, "stopped", connection="已停止", snapshot_action="runeSnapshot", **UNBOUND)
            stop["stoppedAt"] = monotonic()
            await wait_for(lambda: any(r["kind"] == "closed" and r["clientId"] == str(robot)
                                       and r.get("connection") == 2 for r in packets[stop["start"]:]))
            stop.update(end=len(packets), observedAt=monotonic())
    for robot in ROBOTS:
        check_sessions(packets, robot, 2)
        with exclusive_udp(ports[robot]):
            pass
    for tcp in (port, urlsplit(url).port):
        check_closed(tcp)
    result.update(closedTcp=[port, urlsplit(url).port], closedUdp=ports)
    check_rune_deliveries(packets, result)
    require(not any(r.get("topic") == "Event" for r in packets), "unexpected event during rune scenario")
    result.update(qtConnections=4, clientBusinessPublishes=0, events=0)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    logging.basicConfig(level=logging.ERROR)
    folder = ROOT / "logs" / datetime.now().strftime("check-rune-live-%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(f"AT-048/060/062/063/065/066 evidence: {folder}", flush=True)
    result = {"configuration": args.configuration, "passed": False, "steps": []}
    try:
        asyncio.run(verify(args.configuration, folder, result))
        result["passed"] = True
    except Exception:
        (folder / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
    finally:
        dump(folder / "summary.json", result)
    print("PASS: real referee form, MQTT and both read-only infantry windows.")


if __name__ == "__main__":
    main()
