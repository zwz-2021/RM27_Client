"""AT-029. Independent selection reports through an isolated AMQTT broker and the Qt receiver."""
import argparse
import asyncio
from datetime import datetime
import socket
import time
import traceback

from amqtt.broker import Broker

from check_mqtt_receive import INFANTRY_TOPICS, TOPICS, ROOT, QtProbe, RecoveryPacketLog, require
from check_rune_receive import dump, executable_for
import performance_pending


TOPIC = "RobotPerformanceSelectionSync"
FULL = "080110021800"  # §2.2.24. Field 3 explicitly selects automatic control.
RAW = {"shooter": 1, "chassis": 2, "sentry_control": 0}


class SelectionLog(RecoveryPacketLog):
    def _record(self, row, session, packet):
        if row["kind"] == "broker-publish":
            row.update(qos=packet.qos, retain=bool(packet.retain_flag))
        super()._record(row, session, packet)


def check_packets(rows, robot, eligible, sent):
    require(rows and all(row["clientId"] == str(robot) for row in rows), "unexpected MQTT identity")
    connections = [row for row in rows if row["kind"] == "connect"]
    require(len(connections) == 1 and connections[0]["cleanSession"], "expected one clean session")
    requests = [row for row in rows if row["kind"] == "subscribe"]
    expected = INFANTRY_TOPICS if eligible else TOPICS
    require((TOPIC in expected) == eligible and "RobotPerformanceSelectionCommand" not in expected
            and all(len(row["topics"]) == 1 for row in requests)
            and sorted(row["topics"][0] for row in requests) == sorted((t, 1) for t in expected)
            and sorted((r["id"], [1]) for r in requests)
            == sorted((r["id"], r["codes"]) for r in rows if r["kind"] == "suback"),
            "wrong exact subscriptions, QoS or acknowledgements")
    delivered = [r for r in rows if r["kind"] == "broker-publish" and r["topic"] == TOPIC]
    require([r["hex"] for r in delivered] == (sent if eligible else [])
            and all(r["qos"] in (0, 1) and not r["retain"] for r in delivered), "unexpected selection delivery")
    require(not any(r["kind"] == "client-publish" for r in rows), "receiver made a business publication")
    return {"subscriptions": len(requests), "delivered": len(delivered),
            "deliveryQoS": sorted({r["qos"] for r in delivered}), "clientBusinessPublishes": 0}


def check_sample(row, expected, *, stale=False, eligible=True):
    require(row["performanceVisible"] == eligible, "incorrect visibility of the selection panel")
    present = expected is not None
    actual = row["performanceSelection"]
    require(actual == expected and (not present or all(type(value) is int for value in actual.values()))
            and (TOPIC in row["topics"]) == present == (row["performanceAt"] is not None)
            and (TOPIC in row["staleTopics"]) == stale, f"selection disagrees at {row['elapsedMs']} ms")
    items = [entry for entry in row["ui"]["topics"] if entry["topic"] == TOPIC]
    state = "已过期" if stale else "已收到" if present else "未收到"
    entry = {"topic": TOPIC, "state": state, "received": present, "stale": stale,
             "receivedAtMs": row["performanceAt"] if present else -1}
    require(items == ([entry] if eligible else []), f"wrong selection diagnostics: {items}")


async def exercise(qt, broker, robot, eligible, sent):
    async def send(topic, wire):
        if topic == TOPIC:
            sent.append(wire)
        await broker.internal_message_broadcast(topic, bytes.fromhex(wire), qos=0 if topic == TOPIC else 1)

    async def clock(token, round_id=1):
        # Unique countdown as an observation barrier. No authority inferred from the game stage.
        current_round = f"08{round_id:02x}" if round_id is not None else ""
        await send("GameStatus", current_round + f"280430{token:02x}38c801")
        return await asyncio.to_thread(qt.wait, lambda r: r["gameCountdown"] == str(token), f"clock {token}", 6)

    ready = await asyncio.to_thread(qt.wait, lambda r: r["subscriptionsReady"], "subscriptions ready")
    wanted = INFANTRY_TOPICS if eligible else TOPICS
    require(sorted(i["topic"] for i in ready["ui"]["topics"]) == sorted(wanted)
            and f"{len(wanted)} 类消息订阅就绪" in ready["connectionDetail"], "wrong seat inventory")
    check_sample(ready, None, eligible=eligible)
    identity = f"20{robot:02x}"
    await send(TOPIC, FULL)
    check_sample(await clock(1), None, eligible=eligible)
    # Static fields #6/#7 deliberately disagree. P-003 gives ID precedence over role type.
    await send("RobotStaticStatus", identity + "280130023801")
    before = await clock(2)
    require(before["receivedRobotId"] == robot, "missing matching identity")
    check_sample(before, None, eligible=eligible)
    await send(TOPIC, FULL)
    sample = await clock(3)
    if not eligible:
        for row in qt.samples:
            check_sample(row, None, eligible=False)
        return {}
    check_sample(sample, RAW)
    require(sample["ui"]["static"] == before["ui"]["static"]
            and "爆发" in sample["ui"]["static"] and "血量" in sample["ui"]["static"],
            "selection replaced the static performance")
    if robot not in (3, 103):
        return {}

    at = sample["performanceAt"]
    await send("RobotStaticStatus", identity + "30003800")
    await send("RuneStatusSync", "080210041d0000e840")
    separate = await clock(4)
    check_sample(separate, RAW)
    require(separate["performanceAt"] == at and separate["ui"]["static"] != sample["ui"]["static"]
            and separate["rune"] == {"rune_status": 2, "activated_arms": 4, "average_rings": 7.25},
            "static/rune update affected selection or did not reach Qt")
    for token, wire in enumerate(("080210", "12001002", "1881808080101800", "08012203ff"), 5):
        await send(TOPIC, wire)
        bad = await clock(token)
        check_sample(bad, RAW)
        require(bad["performanceAt"] == at and TOPIC in bad["error"], "bad packet refreshed or lacked diagnostic")
    unknown = {"shooter": 4294967295, "chassis": 0, "sentry_control": 7}
    for token, wire, fields in (
        (9, "0800", {"shooter": 0}), (10, "1801", {"sentry_control": 1}), (11, "", {}),
        (12, "080210011800", {"shooter": 2, "chassis": 1, "sentry_control": 0}),
        (13, "08ffffffff0f10001807", unknown),
    ):
        await send(TOPIC, wire)
        row = await clock(token)
        check_sample(row, fields)
        require(all(row[k] == separate[k] for k in ("rune", "runeAt"))
                and row["ui"]["static"] == separate["ui"]["static"], "cross-topic replacement")

    for token, round_id in ((14, None), (15, 0)):
        partial = await clock(token, round_id)
        check_sample(partial, unknown)
        require(partial["performanceAt"] == row["performanceAt"], "partial game report changed selection")
    check_sample(await clock(16, 2), None)
    await send(TOPIC, FULL)
    check_sample(await clock(17, 2), RAW)
    for token, wrong in ((18, "2067" if robot == 3 else "2003"), (21, "2803")):
        await send("RobotStaticStatus", wrong)
        await send(TOPIC, FULL)
        check_sample(await clock(token, 2), None)
        await send("RobotStaticStatus", identity)
        check_sample(await clock(token + 1, 2), None)
        await send(TOPIC, FULL)
        check_sample(await clock(token + 2, 2), RAW)

    # Fixed 1 Hz samples, then silence. An invalid report two seconds into the gap must not renew it.
    arrivals = []
    start = time.monotonic()
    for i in range(12):
        await asyncio.sleep(max(0, start + i * 0.5 - time.monotonic()))
        await send("RobotStaticStatus", identity)
        if i in (0, 2, 4):
            await send(TOPIC, FULL)
        if i == 8:
            await send(TOPIC, "088180808010")
        row = await clock(30 + i, 2)
        if i in (0, 2, 4):
            arrivals.append(row["performanceAt"])
        if i < 10:
            check_sample(row, RAW)
        require(row["performanceAt"] == arrivals[-1], "selection deadline moved")
    check_sample(row, RAW, stale=True)
    require(row["staleTopics"] == [TOPIC], "selection silence affected other samples")
    require(all(750 <= b - a <= 1250 for a, b in zip(arrivals, arrivals[1:])), "expected 1 Hz receipts")
    expired = next(r for r in qt.samples if r["performanceAt"] == arrivals[-1] and TOPIC in r["staleTopics"])
    require(2950 <= expired["elapsedMs"] - arrivals[-1] <= 3500, "unexpected selection timeout")
    await send(TOPIC, "1000")
    check_sample(await clock(42, 2), {"chassis": 0})
    # Keep the topic live while only the matching identity expires. A fresh
    # identity must not revive a report which arrived inside that gap.
    for i in range(1, 5):
        await asyncio.sleep(1)
        await send(TOPIC, FULL)
        row = await clock(42 + i, 2)
        if i < 3:
            check_sample(row, RAW)
    require("RobotStaticStatus" in row["staleTopics"], "identity did not expire")
    check_sample(row, None)
    await send("RobotStaticStatus", identity)
    check_sample(await clock(47, 2), None)
    await send(TOPIC, FULL)
    check_sample(await clock(48, 2), RAW)
    return {"arrivalsMs": arrivals, "expiredAtMs": expired["elapsedMs"]}


async def check_seat(executable, folder, robot, seat):
    tag = f"{seat or 'unspecified'}-{robot}"
    eligible = seat == "infantry" and robot in (3, 4, 5, 103, 104, 105)
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{__name__}.SelectionLog": {}}})
    rows = broker.plugins_manager.get_plugin("SelectionLog").packets
    sent = []
    await broker.start()
    try:
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        with QtProbe(executable, folder, tag, port, robot, seat=seat, timeout_ms=4000) as qt:
            result = await exercise(qt, broker, robot, eligible, sent)
            check_sample(await asyncio.to_thread(qt.stop), None, eligible=eligible)
    finally:
        await broker.shutdown()
        dump(folder / f"broker-{tag}.json", rows)
    with socket.socket() as check:
        check.settimeout(2)
        require(check.connect_ex(("127.0.0.1", port)) != 0, "test broker still active")
    result.update(check_packets(rows, robot, eligible, sent), closedPort=port)
    return result


async def verify(executable, folder, result):
    for seat, robots in (("infantry", (3, 103, 4, 5, 104, 105, 1, 106)), (None, (3, 103))):
        for robot in robots:
            result[f"{seat or 'unspecified'}-{robot}"] = await check_seat(executable, folder, robot, seat)
    result["pending"] = await performance_pending.check_pending(executable, folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Debug")
    args = parser.parse_args()
    executable = executable_for(args.configuration)
    folder = ROOT / "logs" / datetime.now().strftime("check-performance-receive-%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(f"Performance receive evidence: {folder}", flush=True)
    result = {"configuration": args.configuration, "passed": False}
    try:
        asyncio.run(verify(executable, folder, result))
        result["passed"] = True
    except Exception:
        (folder / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
    finally:
        dump(folder / "summary.json", result)
    print("PASS: six infantry seats, four exclusions, independent reports, expiry and held subscriptions.")


if __name__ == "__main__":
    main()
