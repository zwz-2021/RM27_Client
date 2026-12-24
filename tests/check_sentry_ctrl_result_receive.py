"""AT-008/010/011/013/014/050. Independent result bytes through AMQTT to the Qt session."""
import argparse
import asyncio
from datetime import datetime
import traceback

from amqtt.broker import Broker

from check_mqtt_receive import COMMANDER_TOPICS, HEAVY_TOPICS, INFANTRY_TOPICS, ROOT, TOPICS, QtProbe, require
from check_rune_receive import dump, executable_for
from check_sentry_status_receive import STATIC, TOPIC as STATUS, check_packets
from sentry_ctrl_pending import check_pending
from static_limits import check_closed


TOPIC = "SentryCtrlResult"
SUCCESS = {"command_id": 7, "result_code": 0}
BAD = (("080710", "第 2 字段"), ("0a0008071000", "第 1 字段"),
       ("080710001a02ff", "负载不完整或格式错误"), ("080712001000", "第 2 字段"),
       ("08878080801008071000", "第 1 字段"), ("08071080808080101000", "第 2 字段"))


def check_results(row, reports, eligible=True):
    present = bool(reports)
    require(row["sentryResultVisible"] == eligible, "result panel visibility disagrees with seat")
    at = row["sentryResultAt"]
    latest, history = row["sentryResult"], row["sentryResultHistory"]
    require(row["sentryResultCount"] == len(reports) and history == reports[-5:]
            and latest == (reports[-1] if present else None)
            and all(type(value) is int for item in history for value in item.values())
            and (TOPIC in row["topics"]) == present == (at is not None)
            and TOPIC not in row["staleTopics"], f"wrong result state at {row['elapsedMs']} ms: {history}")
    entries = [item for item in row["ui"]["topics"] if item["topic"] == TOPIC]
    entry = dict(topic=TOPIC, received=present, stale=False, state="已收到" if present else "未收到",
                 receivedAtMs=at if present else -1)
    require(entries == ([entry] if eligible else []), f"wrong result diagnostics: {entries}")


async def exercise(qt, broker, robot, wanted, sent):
    eligible = TOPIC in wanted
    identity = f"20{robot:02x}"
    token, reports = 0, []

    async def send(topic, wire, qos=0):
        if topic == TOPIC:
            sent[-1].append((wire, qos))
        await broker.internal_message_broadcast(topic, bytes.fromhex(wire), qos=qos)

    async def observe(number=1):
        # Use a unique, subsequent game countdown as an ordered observation barrier.
        nonlocal token
        token += 1
        current = f"08{number:02x}" if number is not None else ""
        await send("GameStatus", current + f"280430{token:02x}38c801")
        row = await asyncio.to_thread(qt.wait, lambda r: r["gameCountdown"] == str(token), f"clock {token}", 6)
        check_results(row, reports, eligible)
        return row

    async def receive(wire="08071000", value=SUCCESS, *, qos=0, number=1):
        await send(TOPIC, wire, qos)
        if eligible:
            reports.append(value)
        return await observe(number)

    async def connect(start=False):
        seq = qt.command("start") if start else None
        row = await asyncio.to_thread(qt.wait, lambda r: r["subscriptionsReady"], "result subscriptions", 10, seq)
        require(sorted(i["topic"] for i in row["ui"]["topics"]) == sorted(wanted)
                and f"{len(wanted)} 类消息订阅就绪" in row["connectionDetail"] and not row["topics"],
                "unexpected subscriptions or old session data")
        check_results(row, [], eligible)
        await send(TOPIC, "08091001")  # No matching static ID yet.
        await observe()
        await send(STATIC, identity + "2807")  # P-003. A conflicting type cannot override a known ID.
        bound = await observe()
        require(bound["receivedRobotId"] == robot, "missing matching identity")
        return await receive(qos=1)

    await connect()
    if not eligible:
        for row in qt.samples:
            check_results(row, [], False)
        return {}

    # §2.2.32. Field presence is independent. Identical packets count separately.
    await send(STATUS, "080310001801")
    posture = await observe()
    require(posture["sentryStatus"] == dict(posture_id=3, is_weakened=False, is_powered=True), "missing posture")
    for wire, value in (("08071000", SUCCESS), ("0807", {"command_id": 7}), ("1000", {"result_code": 0}),
                        ("", {}), ("", {}), ("08001000", {"command_id": 0, "result_code": 0}),
                        ("08021001", {"command_id": 2, "result_code": 1}),
                        ("08ffffffff0f10ffffffff0f", {"command_id": 4294967295, "result_code": 4294967295}),
                        ("08031000080c1a020801108001", {"command_id": 12, "result_code": 128})):
        last = await receive(wire, value)
        require(last["sentryStatus"] == posture["sentryStatus"] and last["sentryAt"] == posture["sentryAt"],
                "triggered report altered periodic posture")
    await send(STATIC, identity)
    for wire, reason in BAD:
        await send(TOPIC, wire)
        bad = await observe()
        require(bad["sentryResultAt"] == last["sentryResultAt"] and f"{TOPIC} {reason}" in bad["error"],
                f"bad report {wire} renewed results or lacked a diagnostic: {bad['error']}")
    recovered = await receive("1001", {"result_code": 1})
    for partial in (None, 0, 1):
        require((await observe(partial))["sentryResultAt"] == recovered["sentryResultAt"], "false round reset")
    for number in (2, 1):
        reports.clear()
        await observe(number)
        await receive(number=number)
    for wrong in ("2806", "2000", f"20{112 - robot:02x}", "2007", "206b", "207f"):
        await send(STATIC, wrong)
        reports.clear()
        await send(TOPIC, "080c1001")
        await observe()
        await send(STATIC, identity)
        await observe()
        await receive()

    # Silence of a trigger is normal. Keep the identity live while only the posture expires.
    await send(STATUS, "0801")
    last = await receive("080810ffffffff0f", dict(command_id=8, result_code=4294967295))
    for _ in range(4):
        await asyncio.sleep(.85)
        await send(STATIC, identity)
        quiet = await observe()
        require(quiet["sentryResultAt"] == last["sentryResultAt"], "identity renewed a result")
    silence = quiet["elapsedMs"] - last["sentryResultAt"]
    require(silence >= 3000 and STATUS in quiet["staleTopics"], "missing independent posture expiry")
    expired = await asyncio.to_thread(qt.wait, lambda r: STATIC in r["staleTopics"], "static identity expiry", 6)
    reports.clear()
    check_results(expired, reports)
    await send(TOPIC, "08091001")
    await observe()
    await send(STATIC, identity)
    await observe()
    await receive()

    await broker._sessions[str(robot)][1].writer.close()
    retry = await asyncio.to_thread(qt.wait, lambda r: r["retryWaiting"], "automatic retry")
    check_results(retry, [])
    reports.clear()
    sent.append([])
    await connect()
    check_results(await asyncio.to_thread(qt.stop), [])
    reports.clear()
    sent.append([])
    await connect(start=True)
    return dict(badReports=len(BAD), silenceMs=silence, identityExpiredAtMs=expired["elapsedMs"])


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
            check_results(await asyncio.to_thread(qt.stop), [], TOPIC in wanted)
    finally:
        await broker.shutdown()
        dump(folder / f"broker-{tag}.json", rows)
    check_closed(port)
    result.update(check_packets(rows, robot, wanted, sent, topic=TOPIC), closedPort=port)
    return result


async def verify(executable, folder, result):
    require(TOPIC not in TOPICS | INFANTRY_TOPICS | HEAVY_TOPICS, "result topic leaked to another seat")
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
    folder = ROOT / "logs" / datetime.now().strftime("check-sentry-ctrl-result-receive-%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(f"Sentry result receive evidence: {folder}", flush=True)
    result = {"configuration": args.configuration, "passed": False}
    try:
        asyncio.run(verify(executable, folder, result))
        result["passed"] = True
    except Exception:
        (folder / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
    finally:
        dump(folder / "summary.json", result)
    print("PASS: two commanders, six exclusions, ordered results, identity expiry, restart and held subscriptions.")


if __name__ == "__main__":
    main()
