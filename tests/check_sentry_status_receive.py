"""AT-010/011/013/014/049. Independent wire reports through AMQTT to the Qt receiver."""
import argparse
import asyncio
from collections import Counter
from datetime import datetime
import time
import traceback

from amqtt.broker import Broker

from check_heavy_seat import check_connection
from check_mqtt_receive import COMMANDER_TOPICS, HEAVY_TOPICS, INFANTRY_TOPICS, ROOT, TOPICS, QtProbe, RecoveryPacketLog, require
from check_rune_receive import dump, executable_for
from sentry_status_pending import check_pending
from static_limits import check_closed


TOPIC = "SentryStatusSync"
STATIC = "RobotStaticStatus"
FULL = "080310001801"  # §2.2.28. Movement, explicitly not weakened, powered.
RAW = {"posture_id": 3, "is_weakened": False, "is_powered": True}


class SentryLog(RecoveryPacketLog):
    def _record(self, row, session, packet):
        if row["kind"] == "broker-publish":
            row.update(qos=packet.qos, retain=bool(packet.retain_flag), id=packet.variable_header.packet_id)
        super()._record(row, session, packet)


def check_packets(rows, robot, wanted, sent, *, topic=TOPIC):
    starts = [i for i, r in enumerate(rows) if r["kind"] == "connect"]
    require(starts and starts[0] == 0 and len(starts) == len(sent), "unexpected connection count")
    reports = []
    for start, end, expected in zip(starts, starts[1:] + [len(rows)], sent):
        connection = rows[start:end]
        check_connection(connection, str(robot), wanted)
        published = [r for r in connection if r["kind"] == "broker-publish"]
        delivered = [r for r in published if r["topic"] == topic]
        reports.extend(delivered)
        require([(r["hex"], r["qos"]) for r in delivered] == (expected if topic in wanted else [])
                and all(r["qos"] in (0, 1) and not r["retain"] for r in delivered),
                f"wrong {topic} delivery, QoS or retain flag")
        # Match actual wire QoS, including other topics on this connection.
        require(Counter(r["id"] for r in published if r["qos"] == 1)
                == Counter(r["id"] for r in connection if r["kind"] == "client-puback"), "wrong PUBACKs")
    require(not any(r["kind"] == "client-publish" for r in rows), "read-only receiver published data")
    return {"connections": len(starts), "subscriptionsPerConnection": len(wanted),
            "delivered": len(reports), "deliveryQoS": sorted({r["qos"] for r in reports}),
            "clientBusinessPublishes": 0}


def check_sample(row, expected, *, eligible=True, stale=False):
    present = expected is not None
    value = row["sentryStatus"]
    require(row["sentryVisible"] == eligible, "sentry panel visibility disagrees with seat")
    require(value == expected and (not present or all(type(v) is type(expected[k]) for k, v in value.items()))
            and (TOPIC in row["topics"]) == present == (row["sentryAt"] is not None)
            and (TOPIC in row["staleTopics"]) == stale, f"wrong posture at {row['elapsedMs']} ms: {value}")
    entries = [item for item in row["ui"]["topics"] if item["topic"] == TOPIC]
    entry = {"topic": TOPIC, "state": "已过期" if stale else "已收到" if present else "未收到",
             "received": present, "stale": stale, "receivedAtMs": row["sentryAt"] if present else -1}
    require(entries == ([entry] if eligible else []), f"wrong posture diagnostics: {entries}")


async def exercise(qt, broker, robot, wanted, sent):
    eligible = TOPIC in wanted
    identity = f"20{robot:02x}"
    token = 0

    async def send(topic, wire, qos=0):
        if topic == TOPIC:
            sent[-1].append((wire, qos))
        await broker.internal_message_broadcast(topic, bytes.fromhex(wire), qos=qos)

    async def observe(expected, round_id=2, *, stale=False):
        # A different countdown after each injection is an ordered observation barrier.
        nonlocal token
        token += 1
        current = f"08{round_id:02x}" if round_id is not None else ""
        await send("GameStatus", current + f"280430{token:02x}38c801")
        row = await asyncio.to_thread(qt.wait, lambda r: r["gameCountdown"] == str(token), f"clock {token}", 6)
        check_sample(row, expected, eligible=eligible, stale=stale)
        return row

    async def ready():
        row = await asyncio.to_thread(qt.wait, lambda r: r["subscriptionsReady"], "subscriptions ready")
        require(sorted(i["topic"] for i in row["ui"]["topics"]) == sorted(wanted)
                and f"{len(wanted)} 类消息订阅就绪" in row["connectionDetail"]
                and not row["topics"], "wrong seat inventory or old data after CONNECT")
        check_sample(row, None, eligible=eligible)

    await ready()
    await send(TOPIC, FULL)
    await observe(None, 1)
    # The conflicting type 7 must not override a known matching ID (P-003).
    await send(STATIC, identity + "2807")
    bound = await observe(None, 1)
    require(bound["receivedRobotId"] == robot, "missing matching identity")
    await send(TOPIC, FULL, qos=1)
    first = await observe(RAW if eligible else None, 1)
    if not eligible:
        for row in qt.samples:
            check_sample(row, None, eligible=False)
        return {}

    # The last diagnostic persists. Alternate error categories so an earlier
    # failure cannot satisfy the check for the next packet.
    for wire, reason in (("080210", "第 2 字段"), ("1802", "第 3 字段"),
                         ("10021000", "第 2 字段"), ("0a000803", "第 1 字段"),
                         ("0802232c", "负载不完整或格式错误"), ("088080808010", "第 1 字段")):
        await send(TOPIC, wire)
        bad = await observe(RAW, 1)
        require(bad["sentryAt"] == first["sentryAt"] and f"{TOPIC} {reason}" in bad["error"],
                f"invalid report {wire} moved arrival time or produced {bad['error']!r}")
    unknown = {"posture_id": 4294967295}
    for wire, expected in (
        ("08001000", {"posture_id": 0, "is_weakened": False}), ("", {}),
        ("1800", {"is_powered": False}), ("0801", {"posture_id": 1}),
        ("08030802100118012001", {"posture_id": 2, "is_weakened": True, "is_powered": True}),
        ("08ffffffff0f", unknown),
    ):
        await send(TOPIC, wire)
        last = await observe(expected, 1)
        require(last["ui"]["static"] == bound["ui"]["static"], "posture changed static identity")

    for partial in (None, 0, 1):
        require((await observe(unknown, partial))["sentryAt"] == last["sentryAt"], "false round change")
    await observe(None)
    await send(TOPIC, FULL)
    await observe(RAW)
    for wrong in ("2806", f"20{112 - robot:02x}2806", "20072807", "206b2807"):
        await send(STATIC, wrong)
        await send(TOPIC, "0802")
        await observe(None)
        await send(STATIC, identity)
        await observe(None)
        await send(TOPIC, FULL)
        await observe(RAW)

    # Keep the identity live. A malformed report during the gap must not renew the 3 s lifetime.
    arrivals = []
    start = time.monotonic()
    for i in range(12):
        await asyncio.sleep(max(0, start + i * 0.5 - time.monotonic()))
        await send(STATIC, identity)
        if i in (0, 2, 4):
            await send(TOPIC, FULL)
        if i == 8:
            await send(TOPIC, "1002")
        if i == 10:
            continue  # Either side of the exact timer boundary is possible.
        row = await observe(RAW, stale=i == 11)
        if i in (0, 2, 4):
            arrivals.append(row["sentryAt"])
        require(arrivals[-1] == row["sentryAt"], "posture arrival moved during silence")
    require(row["staleTopics"] == [TOPIC], "posture silence affected another sample")
    require(all(750 <= b - a <= 1250 for a, b in zip(arrivals, arrivals[1:])), "expected 1 Hz receipts")
    expired = next(s for s in qt.samples if s["sentryAt"] == arrivals[-1] and TOPIC in s["staleTopics"])
    require(2950 <= expired["elapsedMs"] - arrivals[-1] <= 3500, "unexpected posture expiry")
    await send(TOPIC, "1000")
    await observe({"is_weakened": False})

    # An interrupted connection must neither carry posture forward nor accept it before a new identity.
    await broker._sessions[str(robot)][1].writer.close()
    retry = await asyncio.to_thread(qt.wait, lambda s: s["retryWaiting"], "disconnect clears samples")
    check_sample(retry, None)
    sent.append([])
    await ready()
    await send(TOPIC, FULL)
    await observe(None)
    await send(STATIC, identity)
    await observe(None)
    await send(TOPIC, "0802")
    await observe({"posture_id": 2})
    return {"arrivalsMs": arrivals, "expiredAtMs": expired["elapsedMs"]}


async def check_seat(executable, folder, tag, robot, seat, wanted):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{__name__}.SentryLog": {}}})
    rows = broker.plugins_manager.get_plugin("SentryLog").packets
    sent = [[]]
    await broker.start()
    try:
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        with QtProbe(executable, folder, tag, port, robot, seat=seat, timeout_ms=4000) as qt:
            result = await exercise(qt, broker, robot, wanted, sent)
            check_sample(await asyncio.to_thread(qt.stop), None, eligible=TOPIC in wanted)
    finally:
        await broker.shutdown()
        dump(folder / f"broker-{tag}.json", rows)
    check_closed(port)
    result.update(check_packets(rows, robot, wanted, sent), closedPort=port)
    return result


async def verify(executable, folder, result):
    require(TOPIC not in TOPICS | INFANTRY_TOPICS | HEAVY_TOPICS, "posture leaked into another seat's inventory")
    for seat, robots, wanted in (("commander", (6, 106), COMMANDER_TOPICS), ("infantry", (3, 103), INFANTRY_TOPICS),
                                ("heavy", (1, 101), HEAVY_TOPICS), (None, (6, 106), TOPICS)):
        for robot in robots:
            tag = f"{seat or 'unspecified'}-{robot}"
            result[tag] = await check_seat(executable, folder, tag, robot, seat, wanted)
    result["pending"] = await check_pending(executable, folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Debug")
    args = parser.parse_args()
    executable = executable_for(args.configuration)
    folder = ROOT / "logs" / datetime.now().strftime("check-sentry-status-receive-%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(f"Sentry status receive evidence: {folder}", flush=True)
    result = {"configuration": args.configuration, "passed": False}
    try:
        asyncio.run(verify(executable, folder, result))
        result["passed"] = True
    except Exception:
        (folder / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
    finally:
        dump(folder / "summary.json", result)
    print("PASS: two commanders, six exclusions, independent reports, expiry, reconnect and held subscriptions.")


if __name__ == "__main__":
    main()
