"""AT-011/014/049. Read-only sentry posture in the normal commander workbench."""
import argparse
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from functools import partial
import json
import uuid

from amqtt.broker import Broker

from check_mqtt_receive import COMMANDER_TOPICS, require
from check_rune_receive import dump
from check_sentry_status_receive import FULL, STATIC, TOPIC, SentryLog, check_packets
from check_udp_receive import exclusive_udp, open_window
from simulator_publications import run_publication_check
from static_limits import check_closed


EMPTY = ("—", "—", "—")
MOVING = ("移动", "否", "是")
BAD = "08011002"  # A valid attack posture followed by an invalid bool.


@asynccontextmanager
async def feed(folder, robot, name, port=0, *, topic=TOPIC, topics=COMMANDER_TOPICS):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": f"127.0.0.1:{port}"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{SentryLog.__module__}.SentryLog": {}}})
    rows = broker.plugins_manager.get_plugin("SentryLog").packets
    sent = []

    async def send(channel, wire):
        payload = bytes.fromhex(wire)
        await broker.internal_message_broadcast(channel, payload, qos=0)
        if channel == topic:
            sent.append((payload.hex(), 0))

    await broker.start()
    try:
        yield broker._servers["default"].instance.sockets[0].getsockname()[1], send
    finally:
        await broker.shutdown()
        dump(folder / f"{name}-packets.json", rows)
    checks = check_packets(rows, robot, topics, [sent], topic=topic)
    if name == "initial" and topic == TOPIC:
        require(sent.count((BAD, 0)) >= 2, "malformed reports did not continue through expiry")
    dump(folder / f"{name}-checks.json", checks)


async def panel(window, label, values=EMPTY, freshness="未收到", connection="订阅就绪", **other):
    posture, weakened, powered = values
    # A rejected or expired static identity clears the sample. The generic
    # receipt marker has no identity-specific reason of its own.
    receipt = "未收到" if freshness in ("缺少编号", "身份不符", "身份已过期") else freshness
    return await window.observe(label, snapshot_action="sentrySnapshot", connectionValue=f"^{connection}$",
                                sentryFreshness=f"^{freshness}$", SentryStatusSyncStatus=f"^{receipt}$",
                                sentryPosture=f"^{posture}$", sentryWeakened=f"^{weakened}$",
                                sentryPowered=f"^{powered}$", **other)


@asynccontextmanager
async def live(window, robot, send):
    # Keep each independent fixture running at 1 Hz during UI Automation.
    # A distinct countdown after the report proves the window progressed.
    changes = asyncio.Queue()
    countdown = 120

    async def transmit():
        request = await changes.get()
        while request is not None:
            static, wire, clock, submitted = request
            if static is not None:
                await send(STATIC, static)
            if wire is not None:
                await send(TOPIC, wire)
            await send("GameStatus", clock)
            submitted.set()
            await asyncio.sleep(1)
            if not changes.empty():
                request = changes.get_nowait()

    async def observe(label, wire=None, values=EMPTY, *, owner=robot, current_round=1, freshness=None, **other):
        nonlocal countdown
        countdown -= 1
        static = None if owner is None else ("2806" if owner == "missing" else f"20{owner:02x}2806")
        clock = f"08{current_round:02x}1003280430{countdown:02x}38c801"
        submitted = asyncio.Event()
        changes.put_nowait((static, wire, clock, submitted))
        await asyncio.wait_for(submitted.wait(), 5)
        expected = freshness or ("未收到" if values == EMPTY else "已收到")
        await panel(window, label, values, expected,
                    identityValue=f"^ID {robot} · 空中$" if owner == robot else "^—$",
                    gameSummary=rf"(?s)^局号 {current_round} / 3\s.*剩余 {countdown} 秒", **other)

    async with asyncio.TaskGroup() as group:
        group.create_task(transmit())
        try:
            yield observe
        finally:
            changes.put_nowait(None)


async def exercise(window, robot, send):
    await panel(window, "subscribed without identity", identityValue="^—$")
    await send(TOPIC, FULL)
    async with live(window, robot, send) as observe:
        await observe("identity cannot revive an earlier report")
        await observe("movement, explicit no and yes", FULL, MOVING)
        await window.action("competitionActionButton")
        await window.observe("read-only while reporting", seatLabel="^本地席位 · 指挥（只读）$",
                             actionFeedbackLabel="指挥席.*尚未开放", sentryPosture="^移动$")
        await observe("attack with both flags", "080110011801", ("进攻", "是", "是"))
        await observe("defense clears both flags", "0802", ("防御", "未提供", "未提供"))
        await observe("explicit zero and false", "08001000", ("未知值 0", "否", "未提供"))
        await observe("maximum ID", "08ffffffff0f", ("未知值 4294967295", "未提供", "未提供"))
        await observe("only powered false", "1800", ("未提供", "未提供", "否"))
        await observe("empty report", "", ("未提供", "未提供", "未提供"))
        await observe("fresh before malformed reports", FULL, MOVING)
        await observe("reject entire malformed report", BAD, MOVING, diagnosticLabel=TOPIC + ".*坏包")
        await observe("malformed reports do not renew posture", BAD, freshness="已过期")
        await observe("recover after expiry", FULL, MOVING)
        await observe("posture alone falls silent", freshness="已过期")
        await observe("recover after silence", "0801", ("进攻", "未提供", "未提供"))
        await observe("missing ID despite aerial type", FULL, owner="missing", freshness="缺少编号")
        await observe("identity restored without posture")
        await observe("fresh before wrong team", FULL, MOVING)
        await observe("other team's ID", FULL, owner=112 - robot, freshness="身份不符")
        await observe("rebind before silence", FULL, MOVING)
        await observe("identity alone falls silent", FULL, owner=None, freshness="身份已过期")
        await observe("identity renewal cannot revive posture")
        await observe("fresh before round change", FULL, MOVING)
        await observe("new round clears posture", current_round=2)
        await observe("fresh before disconnect", FULL, MOVING, current_round=2)


async def recovery(window, robot, resumed):
    async with live(window, robot, resumed) as observe:
        await observe("identity after reconnect", current_round=2)
        await observe("independent replacement", "080210011800", ("防御", "是", "否"), current_round=2)


async def check_seat(configuration, folder, robot, *, topic=TOPIC, exercise=exercise, panel=panel, recovery=recovery):
    folder.mkdir()
    config = folder / "commander.json"
    title = "RM27 sentry panel " + uuid.uuid4().hex
    async with AsyncExitStack() as initial:
        reservation = initial.enter_context(exclusive_udp(0))
        udp = reservation.getsockname()[1]
        port, send = await initial.enter_async_context(feed(folder, robot, "initial", topic=topic))
        dump(config, {"mode": "simulation", "seat": "commander", "window": {"title": title},
                      "mqtt": {"host": "127.0.0.1", "port": port, "robotId": robot},
                      "video": {"bindAddress": "127.0.0.1", "port": udp}})
        original = config.read_bytes()
        async with open_window(config, title, configuration) as window:
            await exercise(window, robot, send)
            await initial.aclose()
            await panel(window, "disconnect clears panel", connection="等待重连")
            async with feed(folder, robot, "recovery", port, topic=topic) as (_, resumed):
                await panel(window, "resubscription does not restore panel data")
                await recovery(window, robot, resumed)
                await window.action("stopButton")
                await panel(window, "stop clears panel", connection="已停止")
    require(config.read_bytes() == original, "read-only commander configuration changed")
    check_closed(port)
    closed = json.loads((folder / "closed.json").read_text(encoding="utf-8"))
    checks = [json.loads((folder / f"{name}-checks.json").read_text(encoding="utf-8"))
              for name in ("initial", "recovery")]
    return {"closedProductPid": closed["productPid"], "releasedMqttPort": port,
            "observations": len((folder / "window.jsonl").read_text(encoding="utf-8").splitlines()),
            "delivered": sum(item["delivered"] for item in checks), "clientBusinessPublishes": 0}


async def verify(folder, *, configuration):
    seats = {}
    for robot in (6, 106):
        seats[str(robot)] = await check_seat(configuration, folder / str(robot), robot)
    return {"passed": True, "configuration": configuration, "seats": seats, "clientBusinessPublishes": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    run_publication_check("AT-011/014/049", "sentry-status-panel", partial(verify, **vars(parser.parse_args())))
