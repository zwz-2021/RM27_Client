"""AT-048. Inspect the infantry workbench through the Windows launcher and real MQTT."""
import argparse
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from datetime import datetime
import json
import socket
import traceback
import uuid

from amqtt.broker import Broker
from check_mqtt_receive import ROOT, RecoveryPacketLog, require
from check_rune_receive import check_packets, dump
from check_udp_receive import exclusive_udp, open_window
from rune_pending import PROGRESS, TOPIC
from simulator_publications import wait_for


IDENTITIES = {3: "2003", 103: "2067"}
SMALL, BORDER, LATE_BORDER, LARGE = ("0801280438b301", "0801280438b401",
                                     "0801280438c701", "0801280438c801")
ROUND_TWO = "0802280438c801"
EMPTY = ("^—$",) * 3
MISSING = "^未提供$"
FOUR = r"^4\s*个$"
SCORE = r"^7\.25\s*环$"


def includes(*patterns):
    return "(?s)^" + "".join(f"(?=.*{pattern})" for pattern in patterns)


PENDING = ("^正在激活 · 大小待定$", FOUR, r"^原值 7\.25 · 待核对$")
VALID = ("^正在激活 · 大机关$", FOUR, SCORE)
EVENTS = {"runeEventSummary": "小能量机关已激活", "runeResultEventSummary": r"激活灯臂数 8 .*平均环数 9\.5"}
NO_EVENTS = {"runeEventStatus": "未收到$", "runeResultEventStatus": "未收到$",
             "runeEventSummary": "^$", "runeResultEventSummary": "^$"}


async def panel(window, label, values=EMPTY, *, freshness="未收到", connection="订阅就绪", **other):
    status, arms, average = values
    return await window.observe(label, connectionValue=f"^{connection}$", runeFreshness=f"^{freshness}$",
                                runeStatus=status, runeArms=arms, runeAverage=average, **other)


class PanelLog(RecoveryPacketLog):
    def _record(self, row, session, packet):
        if row["kind"] == "broker-publish":
            row.update(qos=packet.qos, id=packet.variable_header.packet_id)
        super()._record(row, session, packet)


def delivered(packets, injected):
    reports, pending = [], {}
    for row in packets:
        if row["kind"] == "broker-publish":
            reports.append((row["topic"], row["hex"], row["qos"]))
            if row["qos"] == 1:
                key = row["clientId"], row["id"]
                if not row["id"] or not 1 <= row["id"] <= 65535 or key in pending:
                    return False
                pending[key] = row["at"]
        elif row["kind"] == "client-puback":
            key = row["clientId"], row["id"]
            if key not in pending or row["at"] < pending.pop(key):
                return False
    return reports == injected and not pending


@asynccontextmanager
async def feed(folder, robot, name, port=0):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": f"127.0.0.1:{port}"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{__name__}.PanelLog": {}}})
    packets = broker.plugins_manager.get_plugin("PanelLog").packets
    injected = []

    async def send(topic, wire):
        qos = 0 if topic in (TOPIC, "Event") else 1
        await broker.internal_message_broadcast(topic, bytes.fromhex(wire), qos=qos)
        injected.append((topic, wire, qos))

    await broker.start()
    try:
        yield broker._servers["default"].instance.sockets[0].getsockname()[1], send
        # The heartbeat may still have identity and clock packets in flight
        # after the last UI read. Drain them before forcing a disconnect.
        await wait_for(lambda: delivered(packets, injected))
    finally:
        try:
            await broker.shutdown()
        finally:
            dump(folder / f"{name}-packets.json", packets)
    require(delivered(packets, injected), f"{robot}/{name}: delivery or PUBACK mismatch at shutdown")
    sent = [wire for topic, wire, _ in injected if topic == TOPIC]
    dump(folder / f"{name}-checks.json", check_packets(packets, robot, True, sent))


async def exercise(window, robot, send):
    identity, clock = robot, SMALL

    async def refresh():
        await send("RobotStaticStatus", IDENTITIES[identity])
        if clock:
            await send("GameStatus", clock)

    async def heartbeat():
        # Keep unrelated streams fresh during UI Automation retries. Never repeat
        # the rune itself, so clock restoration and expiry are observable.
        while True:
            await asyncio.sleep(0.25)
            await refresh()

    async def observe(label, values=EMPTY, wire=None, *, freshness=None, **other):
        await refresh()
        if wire is not None:
            await send(TOPIC, wire)
        task = asyncio.create_task(heartbeat())
        try:
            expected = freshness or ("未收到" if values == EMPTY else "已收到")
            await panel(window, label, values, freshness=expected, **other)
        finally:
            task.cancel()
            with suppress(asyncio.CancelledError):
                await task

    matched = {"identityValue": f"ID {robot} ·"}
    await panel(window, "subscribed before identity", identityValue="^—$")
    await send(TOPIC, PROGRESS)
    await observe("no retroactive acceptance before identity", **matched, **NO_EVENTS)
    await observe("explicit zero arms and inapplicable zero rings",
                  ("^未激活$", r"^0\s*个$", includes("0", "不适用")), "080110001d00000000")
    await observe("179s small activation with a conflicting score",
                  (includes("正在激活", "小机关"), FOUR, includes(r"7\.25", "与状态不符")), PROGRESS)
    await observe("small rune rejects six arms independently",
                  (includes("正在激活", "小机关"), includes(r"6\s*个", "超出范围"), MISSING), "08021006")
    clock = BORDER
    await observe("180s cannot identify a crossing activation", PENDING, PROGRESS)
    clock = LATE_BORDER
    await observe("199s remains ambiguous", (PENDING[0], r"^5\s*个$", PENDING[2]), "080210051d0000e840")
    await observe("new large-phase idle report", ("^未激活$", MISSING, MISSING), "0801")
    await observe("idle then activation confirms large before 200s", VALID, PROGRESS)
    await observe("activated with no implied progress", ("^已激活$", MISSING, MISSING), "0803")
    await observe("empty message replaces every field", (MISSING,) * 3, "")
    await observe("unknown code and excessive count retain raw values",
                  (includes("未知", "99"), includes(r"11\s*个", "超出范围"), MISSING), "0863100b")

    clock = LARGE
    await observe("200s large activation with excessive rings",
                  (VALID[0], r"^10\s*个$", includes(r"11\.5", "超出范围")), "0802100a1d00003841")
    await observe("explicit large zero is not a valid score",
                  (VALID[0], FOUR, "^原值 0 · 暂无有效成绩$"), "080210041d00000000")
    await observe("signed zero retains its sign without becoming a score",
                  (VALID[0], FOUR, "^原值 -0 · 暂无有效成绩$"), "080210041d00000080")
    await observe("large score before clock silence", VALID, PROGRESS, **NO_EVENTS)
    clock = None
    await observe("clock expires while the rune stays fresh", PENDING, **matched)
    clock = LARGE
    await refresh()
    # Both notifications follow the restored clock on the same MQTT stream.
    # Their visible text proves the UI advanced beyond the stale-clock snapshot.
    await send("Event", "08031205382c392e35")
    await send("Event", "0804120131")
    await observe("fresh clock and events cannot restore old progress", PENDING, **EVENTS)
    await observe("new progress restores score without replacing events", VALID, PROGRESS, **EVENTS)
    await observe("rune expires independently of identity and events", freshness="已过期", **matched, **EVENTS)
    await observe("fresh progress after expiry", VALID, PROGRESS, **EVENTS)
    clock = ROUND_TWO
    await observe("round change clears progress and events", **matched, **NO_EVENTS)
    await observe("new round accepts fresh progress", VALID, PROGRESS)
    identity = 103 if robot == 3 else 3
    await observe("wrong identity clears and rejects progress", wire=PROGRESS, identityValue="^—$")
    identity = robot
    await observe("restoring the identity alone leaves the panel empty", **matched)
    await observe("matching identity receives progress before disconnect", VALID, PROGRESS)


async def check_seat(configuration, folder, robot):
    folder.mkdir()
    title = "RM27 rune panel " + uuid.uuid4().hex
    config = folder / "infantry.json"
    with exclusive_udp(0) as reservation:
        udp = reservation.getsockname()[1]
    async with AsyncExitStack() as first:
        port, send = await first.enter_async_context(feed(folder, robot, "initial"))
        dump(config, {"mode": "simulation", "seat": "infantry", "window": {"title": title},
                      "mqtt": {"host": "127.0.0.1", "port": port, "robotId": robot},
                      "video": {"bindAddress": "127.0.0.1", "port": udp}})
        async with open_window(config, title, configuration) as window:
            await exercise(window, robot, send)
            await first.aclose()
            await panel(window, "disconnect clears fresh progress", connection="等待重连")
            async with feed(folder, robot, "recovery", port) as (_, resumed):
                await panel(window, "resubscription without old readings")
                await resumed("RobotStaticStatus", IDENTITIES[robot])
                await resumed("GameStatus", ROUND_TWO)
                await panel(window, "new identity still needs a sample", identityValue=f"ID {robot} ·")
                await resumed("GameStatus", ROUND_TWO)
                await resumed(TOPIC, PROGRESS)
                await panel(window, "new sample on the replacement connection", VALID, freshness="已收到")
                await window.action("stopButton")
                await panel(window, "manual stop clears fresh progress", connection="已停止")
    with exclusive_udp(udp), socket.socket() as probe:
        probe.settimeout(2)
        require(probe.connect_ex(("127.0.0.1", port)) != 0, "test broker still listening")
    closed = json.loads((folder / "closed.json").read_text(encoding="utf-8"))
    return {"closedProductPid": closed["productPid"], "releasedUdpPort": udp, "releasedMqttPort": port}


async def verify(configuration, folder, result):
    for robot in IDENTITIES:
        result[str(robot)] = await check_seat(configuration, folder / str(robot), robot)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Debug")
    args = parser.parse_args()
    folder = ROOT / "logs" / datetime.now().strftime("check-rune-panel-%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(f"Rune panel evidence: {folder}", flush=True)
    result = {"configuration": args.configuration, "passed": False}
    try:
        asyncio.run(verify(args.configuration, folder, result))
        result["passed"] = True
    except Exception:
        (folder / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
    finally:
        dump(folder / "summary.json", result)
    print("PASS: red 3 and blue 103 rune workbench, event independence and no business publishes.")


if __name__ == "__main__":
    main()
