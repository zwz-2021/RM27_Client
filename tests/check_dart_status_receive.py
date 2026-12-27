"""AT-008/010/011/013/014/051. Independent §2.2.30 bytes through AMQTT to Qt."""
import argparse
import asyncio
from datetime import datetime
import time
import traceback

from amqtt.broker import Broker

from check_mqtt_receive import COMMANDER_TOPICS, HEAVY_TOPICS, INFANTRY_TOPICS, ROOT, TOPICS, QtProbe, require
from check_rune_receive import dump, executable_for
from check_sentry_status_receive import STATIC, TOPIC as POSTURE, check_packets
from dart_status_pending import check_pending
from static_limits import check_closed


TOPIC = "DartSelectTargetStatusSync"
RESULT = "SentryCtrlResult"
FULL = {"target_id": 5, "open": 2}
UNKNOWN = {"target_id": 4294967295, "open": 4294967295}
# Alternate diagnostics so a persistent error from one case cannot satisfy the next.
BAD = (("080210", "第 2 字段"), ("0a0008041001", "第 1 字段"),
       ("08051002232c", "负载不完整或格式错误"), ("12001000", "第 2 字段"),
       ("0880808080100801", "第 1 字段"), ("1080808080101002", "第 2 字段"))


def check_sample(row, expected, *, eligible=True, stale=False):
    require(row["dartVisible"] == eligible, "dart panel visibility disagrees with seat")
    value, at = row["dartStatus"], row["dartAt"]
    present = expected is not None
    require(value == expected and (not present or all(type(v) is int for v in value.values()))
            and (TOPIC in row["topics"]) == present == (at is not None)
            and (TOPIC in row["staleTopics"]) == stale,
            f"wrong dart status at {row['elapsedMs']} ms: {value}, expected {expected}, stale={stale}")
    # Only the test probe may export target_id/open. The topic list is strictly metadata.
    entries = [item for item in row["ui"]["topics"] if item["topic"] == TOPIC]
    entry = dict(topic=TOPIC, state="已过期" if stale else "已收到" if present else "未收到",
                 received=present, stale=stale, receivedAtMs=at if present else -1)
    require(entries == ([entry] if eligible else []), f"wrong dart diagnostics: {entries}")


async def exercise(qt, broker, robot, wanted, sent):
    eligible = TOPIC in wanted
    identity = f"20{robot:02x}"
    token = 0

    async def send(topic, wire, qos=0):
        if topic == TOPIC:
            sent[-1].append((wire, qos))
        await broker.internal_message_broadcast(topic, bytes.fromhex(wire), qos=qos)

    async def observe(expected, number=1, *, stale=False):
        # A unique following countdown also lets us check deliberate non-delivery.
        nonlocal token
        token += 1
        current = f"08{number:02x}" if number is not None else ""
        await send("GameStatus", current + f"280430{token:02x}38c801")
        row = await asyncio.to_thread(qt.wait, lambda r: r["gameCountdown"] == str(token), f"clock {token}", 6)
        check_sample(row, expected, eligible=eligible, stale=stale)
        return row

    async def connect(start=False):
        seq = qt.command("start") if start else None
        row = await asyncio.to_thread(qt.wait, lambda r: r["subscriptionsReady"], "dart subscriptions", 10, seq)
        require(sorted(i["topic"] for i in row["ui"]["topics"]) == sorted(wanted)
                and f"{len(wanted)} 类消息订阅就绪" in row["connectionDetail"] and not row["topics"],
                "unexpected inventory or old session data")
        check_sample(row, None, eligible=eligible)
        await send(TOPIC, "08061003")
        await observe(None)
        await send(STATIC, identity + "2808")  # A conflicting type cannot override the matching ID.
        require((await observe(None))["receivedRobotId"] == robot, "missing matching identity")
        await send(TOPIC, "08051002", qos=1)
        return await observe(FULL if eligible else None)

    first = await connect()
    if not eligible:
        return {}

    require(not {"Event", POSTURE, RESULT}.intersection(first["topics"]), "dart status fabricated another topic")
    for wrong in ("DartCommand", TOPIC.lower(), TOPIC + "/6"):
        await send(wrong, "080110001801")
    await send(POSTURE, "0803")
    await send(RESULT, "08071000")
    await send("Event", "08091203312c35")  # Hit report and opponent gate notification are independent.
    await send("Event", "080a")
    others = await observe(FULL)
    require(others["dartAt"] == first["dartAt"] and others["sentryStatus"] == {"posture_id": 3}
            and others["sentryResult"] == {"command_id": 7, "result_code": 0}
            and "Event" in others["topics"], "cross-topic update or missing independent message")

    for wire, reason in BAD:
        await send(TOPIC, wire)
        bad = await observe(FULL)
        require(bad["dartAt"] == first["dartAt"] and f"{TOPIC} {reason}" in bad["error"],
                f"bad report {wire} renewed the sample or lacked a diagnostic: {bad['error']}")
    # The gate is uint32, not the command's bool. Field 3 has no confirmation semantics here.
    for wire, value in (
        ("08011000", {"target_id": 1, "open": 0}), ("0802", {"target_id": 2}),
        ("1002", {"open": 2}), ("08031001", {"target_id": 3, "open": 1}),
        ("080410021801", {"target_id": 4, "open": 2}), ("1801", {}),
        ("08001000", {"target_id": 0, "open": 0}), ("", {}), ("1000", {"open": 0}),
        ("0801100008051002", FULL), ("08ffffffff0f10ffffffff0f", UNKNOWN),
    ):
        await send(TOPIC, wire)
        last = await observe(value)
        require(last["sentryAt"] == others["sentryAt"] and last["sentryResultAt"] == others["sentryResultAt"]
                and last["sentryResultCount"] == 1 and last["ui"]["static"] == others["ui"]["static"]
                and last["ui"]["eventHistorySummary"] == others["ui"]["eventHistorySummary"],
                "dart status altered identity, posture, result or event history")
    for partial in (None, 0, 1):
        require((await observe(UNKNOWN, partial))["dartAt"] == last["dartAt"], "false round change")
    for number in (2, 1):
        await observe(None, number)
        await send(TOPIC, "08051002")
        await observe(FULL, number)
    for wrong in ("2806", "2000", f"20{112 - robot:02x}", "2008", "206c", "207f"):
        await send(STATIC, wrong)
        await send(TOPIC, "0801")
        await observe(None)
        await send(STATIC, identity)
        await observe(None)
        await send(TOPIC, "08051002")
        await observe(FULL)

    # Three equal 1 Hz samples must each renew freshness. A later bad packet must not.
    arrivals = []
    start = time.monotonic()
    for i in range(12):
        await asyncio.sleep(max(0, start + i * .5 - time.monotonic()))
        await send(STATIC, identity)
        if i in (0, 2, 4):
            await send(TOPIC, "08051002")
        if i == 8:
            await send(TOPIC, "080110")
        if i == 10:
            continue  # No assertion on the exact timer boundary.
        row = await observe(FULL, stale=i == 11)
        if i == 8:
            require(f"{TOPIC} 第 2 字段" in row["error"], "missing diagnostic during dart silence")
        if i in (0, 2, 4):
            arrivals.append(row["dartAt"])
        require(row["dartAt"] == arrivals[-1], "dart receipt time moved during silence")
    require(row["staleTopics"] == [TOPIC], "dart silence affected another topic")
    require(all(750 <= b - a <= 1250 for a, b in zip(arrivals, arrivals[1:])), "expected 1 Hz receipts")
    expired = next(s for s in qt.samples if s["dartAt"] == arrivals[-1] and TOPIC in s["staleTopics"])
    require(2950 <= expired["elapsedMs"] - arrivals[-1] <= 3500, "unexpected dart lifetime")
    # Keep this report younger than the identity when the latter expires.
    await asyncio.sleep(.6)
    await send(TOPIC, "1000")
    fresh = await observe({"open": 0})
    identity_expired = await asyncio.to_thread(qt.wait, lambda r: STATIC in r["staleTopics"], "identity expiry", 6)
    check_sample(identity_expired, None)
    require(identity_expired["elapsedMs"] - fresh["dartAt"] < 3000, "dart expired before its owner")
    await send(TOPIC, "0807")
    await observe(None)
    await send(STATIC, identity)
    await observe(None)
    await send(TOPIC, "1002")
    await observe({"open": 2})

    async def interrupt():
        await broker._sessions[str(robot)][1].writer.close()
        retry = await asyncio.to_thread(qt.wait, lambda r: r["retryWaiting"], "disconnect clears dart data")
        check_sample(retry, None)

    await interrupt()
    sent.append([])
    await connect()
    await interrupt()
    check_sample(await asyncio.to_thread(qt.stop), None)
    await asyncio.sleep(.8)  # Past the 500 ms retry. The wire log must show only the explicit restart.
    stopped = await asyncio.to_thread(qt.perform, "none", lambda r: True, "stop cancels retry")
    require(not stopped["running"] and not stopped["retryWaiting"], "retry survived stop")
    check_sample(stopped, None)
    sent.append([])
    await connect(start=True)
    return dict(arrivalsMs=arrivals, expiredAtMs=expired["elapsedMs"], badReports=len(BAD) + 1,
                identityExpiredAtMs=identity_expired["elapsedMs"], cancelledRetry=True)


async def check_seat(executable, folder, tag, robot, seat, wanted):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 "check_sentry_status_receive.SentryLog": {}}})
    rows = broker.plugins_manager.get_plugin("SentryLog").packets
    sent = [[]]
    await broker.start()
    try:
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        with QtProbe(executable, folder, tag, port, robot, seat=seat, timeout_ms=4000) as qt:
            result = await exercise(qt, broker, robot, wanted, sent)
            check_sample(await asyncio.to_thread(qt.stop), None, eligible=TOPIC in wanted)
            for row in qt.samples:
                if TOPIC not in wanted:
                    check_sample(row, None, eligible=False)
                else:
                    require(row["dartStatus"] not in ({"target_id": 6, "open": 3}, {"target_id": 1}, {"target_id": 7}),
                            "unbound, wrong-seat or stale-identity report transiently reached Qt")
    finally:
        await broker.shutdown()
        dump(folder / f"broker-{tag}.json", rows)
    check_closed(port)
    require(all(r["topic"] in wanted for r in rows if r["kind"] == "broker-publish"), "wrong topic delivered")
    result.update(check_packets(rows, robot, wanted, sent, topic=TOPIC), closedPort=port)
    return result


async def verify(executable, folder, result):
    require(TOPIC not in TOPICS | INFANTRY_TOPICS | HEAVY_TOPICS and COMMANDER_TOPICS == TOPICS | {"CustomByteBlock", "PenaltyInfo", "RobotPosition", POSTURE, RESULT, TOPIC},
            "unexpected commander-only topics")
    for seat, robots, wanted in (("commander", (6, 106), COMMANDER_TOPICS),
                                ("infantry", (3, 4, 5, 103, 104, 105), INFANTRY_TOPICS),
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
    folder = ROOT / "logs" / datetime.now().strftime("check-dart-status-receive-%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(f"Dart status receive evidence: {folder}", flush=True)
    result = {"configuration": args.configuration, "passed": False}
    try:
        asyncio.run(verify(executable, folder, result))
        result["passed"] = True
    except Exception:
        (folder / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
    finally:
        dump(folder / "summary.json", result)
    print("PASS: two commanders, ten exclusions, dart expiry, retry, stop and held subscriptions.")


if __name__ == "__main__":
    main()
