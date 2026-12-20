"""AT-048. Independent wire fixtures -> isolated AMQTT -> production Qt transport and session."""
import argparse
import asyncio
from datetime import datetime
import json
import os
from pathlib import Path
import socket
import time
import traceback

from amqtt.broker import Broker
from check_mqtt_receive import INFANTRY_TOPICS, TOPICS, ROOT, QtProbe, RecoveryPacketLog, require
from rune_pending import PROGRESS, RAW, TOPIC, ZERO, check_pending, cleared


def dump(path, value):
    path.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding="utf-8")


def check_sample(row, expected, *, score=None, stale=False):
    present = expected is not None
    require(row["rune"] == expected and row["runeValidAverage"] == score
            and (row["runeAt"] is not None) == present == (TOPIC in row["topics"])
            and (TOPIC in row["staleTopics"]) == stale, f"wrong sample at {row['elapsedMs']} ms")
    entries = [item for item in row["ui"]["topics"] if item["topic"] == TOPIC]
    require(len(entries) == 1 and entries[0]["received"] == present and entries[0]["stale"] == stale
            and entries[0]["receivedAtMs"] == (row["runeAt"] if present else -1),
            "topic diagnostics do not reflect the session")


def check_packets(rows, robot, eligible, sent):
    require(rows and all(r["clientId"] == str(robot) for r in rows), "unexpected client ID")
    connections = [r for r in rows if r["kind"] == "connect"]
    require(len(connections) == 1 and connections[0]["cleanSession"], "expected one clean connection")
    requests = [r for r in rows if r["kind"] == "subscribe"]
    wanted = INFANTRY_TOPICS if eligible else TOPICS
    require(all(len(r["topics"]) == 1 for r in requests)
            and sorted(r["topics"][0] for r in requests) == sorted((t, 1) for t in wanted)
            and sorted((r["id"], [1]) for r in requests)
            == sorted((r["id"], r["codes"]) for r in rows if r["kind"] == "suback"),
            "wrong topics, duplicate subscriptions, QoS or SUBACKs")
    delivered = [r for r in rows if r["kind"] == "broker-publish" and r["topic"] == TOPIC]
    require([r["hex"] for r in delivered] == (sent if eligible else []), "wire delivery differs from injection")
    require(not any(r["kind"] == "client-publish" for r in rows), "a read-only client published")
    return {"subscriptions": len(requests), "delivered": len(delivered), "clientBusinessPublishes": 0}


async def exercise(qt, broker, robot, eligible, sent):
    async def send(topic, wire):
        if topic == TOPIC:
            sent.append(wire)
        await broker.internal_message_broadcast(topic, bytes.fromhex(wire), qos=0 if topic == TOPIC else 1)

    async def wait(predicate, description):
        return await asyncio.to_thread(qt.wait, predicate, description, 6)

    async def clock(token, round_id=1, second="c801"):
        # §2.2.3. Use a distinct countdown as a barrier, never as evidence of phase.
        await send("GameStatus", f"08{round_id:02x}280430{token:02x}38{second}")
        return await wait(lambda r: r["gameCountdown"] == str(token), f"clock barrier {token}")

    ready = await wait(lambda r: r["subscriptionsReady"], "all subscriptions")
    expected = INFANTRY_TOPICS if eligible else TOPICS
    require({i["topic"] for i in ready["ui"]["topics"]} == expected
            and f"{len(expected)} 类消息订阅就绪" in ready["connectionDetail"] and cleared(ready),
            "initial seat inventory or empty state")
    identity = f"20{robot:02x}"
    await send(TOPIC, PROGRESS)
    require(cleared(await clock(1)), "authorized by configuration alone")
    await send("RobotStaticStatus", identity)
    await send(TOPIC, PROGRESS)
    sample = await clock(2)
    require(sample["receivedRobotId"] == robot, "test lacks matching identity")
    if not eligible:
        require(all(cleared(row) for row in qt.samples), "unauthorized sample")
        return {}
    check_sample(sample, RAW, score=7.25)
    if robot not in (3, 103):
        return {}

    at = sample["runeAt"]
    for wire in ("08021d0000", "088080808010", "08021d0000807f", "0a0102"):
        await send(TOPIC, wire)
    bad = await clock(3)
    check_sample(bad, RAW, score=7.25)
    require(bad["runeAt"] == at and TOPIC in bad["error"], "bad packet renewed the sample or lacked a diagnostic")

    # Independent score and activation events. Neither is a periodic progress update.
    await send("Event", "08031205382c392e35")
    await send("Event", "0804120131")
    events = await clock(4)
    require(events["runeAt"] == at and events["ui"]["runeEventSummary"] == "小能量机关已激活"
            and events["ui"]["runeResultEventSummary"] == "激活灯臂数 8 · 平均环数 9.5", "event interaction")
    for token, wire, value in ((5, "080110001d00000000", ZERO), (6, "0801", {"rune_status": 1}),
                               (7, "", {}), (8, "0863100b", {"rune_status": 99, "activated_arms": 11})):
        await send(TOPIC, wire)
        row = await clock(token)
        check_sample(row, value)
        require(all(row["ui"][key] == events["ui"][key] for key in ("runeEventSummary", "runeResultEventSummary")),
                "periodic update changed event results")

    reset = await clock(9, 2, "b401")
    check_sample(reset, None)
    require(not reset["ui"]["runeEventSummary"] and not reset["ui"]["runeResultEventSummary"],
            "events carried across rounds")
    await send(TOPIC, PROGRESS)
    check_sample(await clock(10, 2, "b401"), RAW)
    await send(TOPIC, "0801")
    await send(TOPIC, PROGRESS)
    check_sample(await clock(11, 2, "b401"), RAW, score=7.25)
    await send("RobotStaticStatus", "2067" if robot == 3 else "2003")
    await send(TOPIC, PROGRESS)
    check_sample(await clock(12, 2), None)

    # Fixed input at 1 Hz. Continue identity and clock independently while
    # the periodic topic goes quiet, including an invalid late update.
    arrivals = []
    start = time.monotonic()
    for index in range(12):
        await asyncio.sleep(max(0, start + 0.5 * index - time.monotonic()))
        await send("RobotStaticStatus", identity)
        if index in (0, 2, 4):
            await send(TOPIC, PROGRESS)
        if index == 8:
            await send(TOPIC, "1d0000c07f")
        row = await clock(20 + index, 2)
        if index in (0, 2, 4):
            arrivals.append(row["runeAt"])
        if index < 10:
            check_sample(row, RAW, score=7.25)
        require(row["runeAt"] == arrivals[-1], "an unrelated or malformed message reset the deadline")
    check_sample(row, RAW, stale=True)
    require(row["staleTopics"] == [TOPIC], "rune silence affected other topics")
    require(all(750 <= b - a <= 1250 for a, b in zip(arrivals, arrivals[1:])), "missing 1 Hz sample")
    expired = next(r for r in qt.samples if TOPIC in r["staleTopics"])
    require(2950 <= expired["elapsedMs"] - arrivals[-1] <= 3500, "unexpected rune timeout")
    await send(TOPIC, PROGRESS)
    check_sample(await clock(32, 2), RAW, score=7.25)
    return {"arrivalsMs": arrivals, "expiredAtMs": expired["elapsedMs"]}


async def check_seat(executable, folder, robot, seat):
    tag = f"{seat or 'unspecified'}-{robot}"
    eligible = seat == "infantry" and robot in (3, 4, 5, 103, 104, 105)
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{RecoveryPacketLog.__module__}.RecoveryPacketLog": {}}})
    rows = broker.plugins_manager.get_plugin("RecoveryPacketLog").packets
    sent = []
    await broker.start()
    try:
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        with QtProbe(executable, folder, tag, port, robot, seat=seat, timeout_ms=4000) as qt:
            result = await exercise(qt, broker, robot, eligible, sent)
            require(cleared(await asyncio.to_thread(qt.stop)), "rune survived a manual stop")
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
    result["pending"] = await check_pending(executable, folder)


def executable_for(configuration):
    preset = "local-" + configuration.lower()
    exe = (ROOT / "build" / preset / "bin/RM27_MqttCheck.exe").resolve(strict=True)
    presets = json.loads((ROOT / "CMakeUserPresets.json").read_text(encoding="utf-8-sig"))
    tools = next(item["environment"] for item in presets["configurePresets"] if item["name"] == preset)
    os.environ["PATH"] = os.pathsep.join((str(Path(tools["RM27_QT_ROOT"]) / "bin"),
                                         str(Path(tools["RM27_MINGW_ROOT"]) / "bin"), os.environ["PATH"]))
    return exe


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Debug")
    args = parser.parse_args()
    exe = executable_for(args.configuration)
    folder = ROOT / "logs" / datetime.now().strftime("check-rune-receive-%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(f"Rune receive evidence: {folder}", flush=True)
    result = {"configuration": args.configuration, "passed": False}
    try:
        asyncio.run(verify(exe, folder, result))
        result["passed"] = True
    except Exception:
        (folder / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
    finally:
        dump(folder / "summary.json", result)
    print("PASS: six infantry seats, four exclusions, periodic data and held subscriptions.")


if __name__ == "__main__":
    main()
