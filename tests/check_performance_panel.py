"""AT-029. Inspect read-only infantry performance selections in the normal Windows workbench."""
import argparse
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import datetime
import json
import socket
import traceback
import uuid

from amqtt.broker import Broker

from check_mqtt_receive import ROOT, require
from check_performance_receive import FULL, TOPIC, SelectionLog, check_packets
from check_rune_receive import dump
from check_udp_receive import exclusive_udp, open_window


EMPTY = ("—", "—")
MISSING = ("未提供", "未提供")
CHOICE = ("功率优先", "冷却优先")  # chassis, shooter
OTHER = ("血量优先", "爆发优先")
BAD = "080210"  # Valid shooter followed by a truncated chassis.


@asynccontextmanager
async def feed(folder, robot, name, port=0):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": f"127.0.0.1:{port}"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{SelectionLog.__module__}.SelectionLog": {}}})
    rows = broker.plugins_manager.get_plugin("SelectionLog").packets
    sent = []

    async def send(topic, wire):
        await broker.internal_message_broadcast(topic, bytes.fromhex(wire), qos=0)
        if topic == TOPIC:
            sent.append(wire)

    await broker.start()
    try:
        yield broker._servers["default"].instance.sockets[0].getsockname()[1], send
    finally:
        await broker.shutdown()
        dump(folder / f"{name}-packets.json", rows)
    checks = check_packets(rows, robot, True, sent)
    if name == "initial":
        require(sent.count(BAD) >= 2, "Malformed reports did not continue during expiry")
    dump(folder / f"{name}-checks.json", checks)


async def panel(window, label, values=EMPTY, *, freshness="未收到", connection="订阅就绪", **other):
    chassis, shooter = values
    return await window.observe(label, connectionValue=f"^{connection}$",
                                performanceFreshness=f"^{freshness}$",
                                RobotPerformanceSelectionSyncStatus=f"^{freshness}$",
                                performanceChassis=f"^{chassis}$", performanceShooter=f"^{shooter}$", **other)


@asynccontextmanager
async def live(window, robot, send):
    # A UI Automation round trip can exceed the freshness window. Hold each
    # independent fixture at 1 Hz until observed, including an empty payload.
    changes = asyncio.Queue()

    async def transmit():
        request = await changes.get()
        while request is not None:
            owner, current_round, wire, submitted = request
            await send("GameStatus", f"08{current_round:02x}280438c801")
            # Static performance is deliberately different from FULL. Keep
            # maximum HP 345 and cooldown 12.5 distinct from dynamic HP 321.
            await send("RobotStaticStatus", f"20{owner:02x}28033002380148d9025d00004841")
            await send("RuneStatusSync", "08011000")
            if wire is not None:
                await send(TOPIC, wire)
            for tick in range(10):
                await send("RobotDynamicStatus", "08c102")
                if tick == 0:
                    submitted.set()
                await asyncio.sleep(0.1)
            if not changes.empty():
                request = changes.get_nowait()

    async def observe(label, wire=None, values=EMPTY, *, freshness=None, owner=robot, current_round=1, **other):
        submitted = asyncio.Event()
        changes.put_nowait((owner, current_round, wire, submitted))
        await asyncio.wait_for(submitted.wait(), 5)
        if owner == robot:
            other.update(identityValue=rf"^ID {robot} · 步兵$", healthValue="^321$",
                         staticSummary=(r"(?s)^(?=.*发射性能\s+爆发)(?=.*底盘性能\s+血量)"
                                        r"(?=.*血量上限\s+345 点)(?=.*每秒冷却\s+12\.5)"),
                         runeFreshness="^已收到$", runeStatus="^未激活$", runeArms=r"^0\s*个$")
        else:
            other.update(identityValue="^—$", healthValue="^—$", runeFreshness="^未收到$")
        expected = freshness or ("未收到" if values == EMPTY else "已收到")
        return await panel(window, label, values, freshness=expected, **other)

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
        await observe("identity and static choices cannot revive an earlier report")
        await observe("independent performance choices", FULL, CHOICE)
        await observe("shooter zero replaces both fields", "0800", ("未提供", "未知值 0"))
        await observe("only chassis present", "1001", ("血量优先", "未提供"))
        await observe("automatic sentry only", "1800", MISSING)
        await observe("unknown chassis, known shooter", "080210ffffffff0f", ("未知值 4294967295", "爆发优先"))
        await observe("empty report after explicit choices", "", MISSING)
        await observe("chassis zero, unknown shooter", "08ffffffff0f1000", ("未知值 0", "未知值 4294967295"))
        await observe("semi-automatic sentry only", "1801", MISSING)
        await observe("fresh before malformed reports", FULL, CHOICE)
        await observe("malformed reports cannot renew choices", BAD, freshness="已过期",
                      diagnosticLabel=TOPIC + ".*坏包")
        await observe("valid after malformed reports", "08021001", OTHER)
        await observe("only selection falls silent", freshness="已过期")
        await observe("fresh after silence", FULL, CHOICE)
        await observe("new round needs a new choice", current_round=2)
        await observe("round two", FULL, CHOICE, current_round=2)
        await observe("mismatch rejects choices", "08021001", owner=103 if robot == 3 else 3, current_round=2)
        await observe("restoring identity does not restore choices", current_round=2)
        await observe("fresh before disconnect", FULL, CHOICE, current_round=2)


async def check_seat(configuration, folder, robot):
    folder.mkdir()
    config = folder / "infantry.json"
    title = "RM27 performance panel " + uuid.uuid4().hex
    with exclusive_udp(0) as reservation:
        udp = reservation.getsockname()[1]
    async with AsyncExitStack() as initial:
        port, send = await initial.enter_async_context(feed(folder, robot, "initial"))
        dump(config, {"mode": "simulation", "seat": "infantry", "window": {"title": title},
                      "mqtt": {"host": "127.0.0.1", "port": port, "robotId": robot},
                      "video": {"bindAddress": "127.0.0.1", "port": udp}})
        async with open_window(config, title, configuration) as window:
            await exercise(window, robot, send)
            await initial.aclose()
            await panel(window, "disconnect clears selections", connection="等待重连")
            async with feed(folder, robot, "recovery", port) as (_, resumed):
                await panel(window, "resubscription does not restore selections")
                async with live(window, robot, resumed) as observe:
                    await observe("matching identity after reconnect", current_round=2)
                    await observe("replacement report", "08021001", OTHER, current_round=2)
                await window.action("stopButton")
                await panel(window, "stop clears selections", connection="已停止")
    with exclusive_udp(udp), socket.socket() as probe:
        probe.settimeout(2)
        require(probe.connect_ex(("127.0.0.1", port)) != 0, "test broker still listening")
    closed = json.loads((folder / "closed.json").read_text(encoding="utf-8"))
    checks = [json.loads((folder / f"{name}-checks.json").read_text(encoding="utf-8"))
              for name in ("initial", "recovery")]
    return {"closedProductPid": closed["productPid"], "releasedUdpPort": udp, "releasedMqttPort": port,
            "observations": len((folder / "window.jsonl").read_text(encoding="utf-8").splitlines()),
            "delivered": sum(item["delivered"] for item in checks), "clientBusinessPublishes": 0}


async def verify(configuration, folder, result):
    for robot in (3, 103):
        result[str(robot)] = await check_seat(configuration, folder / str(robot), robot)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Debug")
    args = parser.parse_args()
    folder = ROOT / "logs" / datetime.now().strftime("check-performance-panel-%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(f"Performance panel evidence: {folder}", flush=True)
    result = {"configuration": args.configuration, "passed": False}
    try:
        asyncio.run(verify(args.configuration, folder, result))
        result["passed"] = True
    except Exception:
        (folder / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
    finally:
        dump(folder / "summary.json", result)
    print("PASS: red 3 and blue 103 selection panels, independent readings, reconnect and no business publishes.")


if __name__ == "__main__":
    main()
