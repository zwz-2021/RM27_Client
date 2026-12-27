"""AT-008/010/011/013/014/015/016/018/046/047/060. Independent §§2.2.5 and 2.2.22 packets through AMQTT and Qt."""
import argparse
import asyncio
from datetime import datetime
import time
import traceback

from amqtt.broker import Broker

from check_mqtt_receive import COMMANDER_TOPICS, HEAVY_TOPICS, INFANTRY_TOPICS, ROOT, TOPICS, QtProbe, require
from check_rune_receive import dump, executable_for
from check_sentry_status_receive import check_packets
from static_limits import check_closed
from tech_core_motion_state_pending import AT, FULL, FULL_WIRE, STATIC, TOPIC, VALUE, check_pending


LOGISTICS = "GlobalLogisticsStatus"
READ_ONLY = "重装席暂只接收数据，控制器和赛事操作尚未开放。"
# Alternate diagnostics so a prior failure cannot satisfy the next check.
BAD = (("0a000804", "第 1 字段"), ("10031080", "第 2 字段"), ("1a001800", "第 3 字段"),
       ("2080808080102000", "第 4 字段"), ("080428", "第 5 字段"), ("32003002", "第 6 字段"),
       ("3880808080103800", "第 7 字段"), ("382d4080808080104000", "第 8 字段"),
       ("08044b54", "负载不完整或格式错误"))
VALID = (
    ("08001000180020002800300038004000", dict.fromkeys(FULL, 0)), ("", {}),
    ("0804", {"maximum_difficulty_level": 4}), ("1002", {"basic_state": 2}),
    ("1802", {"putin_state": 2}), ("2003", {"move_state": 3}), ("2804", {"rotate_state": 4}),
    ("3000", {"enemy_core_status": 0}), ("3800", {"remain_time_all": 0}), ("4000", {"remain_time_step": 0}),
    ("4801", {}), ("4000380010011003", {"basic_state": 3, "remain_time_step": 0, "remain_time_all": 0}),
    ("08ffffffff0f10ffffffff0f18ffffffff0f20ffffffff0f28ffffffff0f30ffffffff0f38ffffffff0f40ffffffff0f",
     dict.fromkeys(FULL, 4294967295)),
)


def check_sample(row, expected, *, eligible=True, stale=False):
    require(row["techCoreVisible"] == eligible, "core panel is exposed to the wrong seat or missing")
    value, at = row[VALUE], row[AT]
    present = expected is not None
    require(value == expected and (not present or all(type(v) is int for v in value.values()))
            and (TOPIC in row["topics"]) == present == (at is not None)
            and (TOPIC in row["staleTopics"]) == stale,
            f"wrong core reading at {row['elapsedMs']} ms: {value}, expected {expected}, stale={stale}")
    entries = [item for item in row["ui"]["topics"] if item["topic"] == TOPIC]
    entry = dict(topic=TOPIC, state="已过期" if stale else "已收到" if present else "未收到",
                 received=present, stale=stale, receivedAtMs=at if present else -1)
    require(entries == ([entry] if eligible else []), f"wrong core diagnostics: {entries}")


async def exercise(qt, broker, robot, wanted, sent):
    eligible = TOPIC in wanted
    identity = f"20{robot:02x}"
    token = 0

    async def send(topic, wire, qos=0):
        if topic == TOPIC:
            sent[-1].append((wire, qos))
        await broker.internal_message_broadcast(topic, bytes.fromhex(wire), qos=qos)

    async def observe(expected, number=1, *, stale=False):
        # A distinct following packet makes deliberate non-delivery observable.
        nonlocal token
        token += 1
        current = f"08{number:02x}" if number is not None else ""
        await send("GameStatus", current + f"280430{token:02x}38c801")
        row = await asyncio.to_thread(qt.wait, lambda r: r["gameCountdown"] == str(token), f"clock {token}", 6)
        check_sample(row, expected, eligible=eligible, stale=stale)
        return row

    async def connect(start=False):
        seq = qt.command("start") if start else None
        row = await asyncio.to_thread(qt.wait, lambda r: r["subscriptionsReady"], "core subscriptions", 10, seq)
        require(sorted(i["topic"] for i in row["ui"]["topics"]) == sorted(wanted)
                and f"{len(wanted)} 类消息订阅就绪" in row["connectionDetail"] and not row["topics"],
                "wrong subscriptions or old session data")
        check_sample(row, None, eligible=eligible)
        await send(TOPIC, "085b")
        await observe(None)
        await send(STATIC, identity + "2803")  # Per P-003, even a conflicting type cannot override the ID.
        require((await observe(None))["receivedRobotId"] == robot, "missing matching identity")
        await send(TOPIC, FULL_WIRE, qos=1)
        return await observe(FULL if eligible else None)

    first = await connect()
    if not eligible:
        return {}
    require(not {"Event", LOGISTICS}.intersection(first["topics"]), "core report fabricated related data")
    feedback = await asyncio.to_thread(qt.perform, "click-action", lambda r: r["qmlActionFeedback"] == READ_ONLY,
                                       "heavy read-only feedback")
    check_sample(feedback, FULL)
    for wrong in ("AssemblyCommand", TOPIC.lower(), TOPIC + "/1"):
        await send(wrong, "08021001")
    await send(LOGISTICS, "1802")  # Highest successful level is independent of selectable difficulty.
    await send("Event", "080e")
    await send("Event", "080f120138")
    others = await observe(FULL)
    require(others[AT] == first[AT] and {LOGISTICS, "Event"} <= set(others["topics"])
            and others["ui"]["heavyBufferEventSummary"] and others["ui"]["assemblyResultEventSummary"],
            "core report changed on another topic or lost independent messages")
    for wire, reason in BAD:
        await send(TOPIC, wire)
        bad = await observe(FULL)
        require(bad[AT] == first[AT] and f"{TOPIC} {reason}" in bad["error"],
                f"bad report {wire} renewed the sample or lacked a diagnostic: {bad['error']}")
    for wire, expected in VALID:
        await send(TOPIC, wire)
        last = await observe(expected)
        require(all(last["ui"][key] == others["ui"][key] for key in ("static", "logistics", "eventHistorySummary")),
                "core report changed identity, logistics or event history")
    for partial in (None, 0, 1):
        same = await observe(last[VALUE], partial)
        require(same[AT] == last[AT] and same["ui"]["logistics"] == others["ui"]["logistics"],
                "missing, zero or unchanged round reset a reading")
    for number in (2, 1):
        cleared = await observe(None, number)
        require(LOGISTICS not in cleared["topics"] and cleared["ui"]["economy"] == "—"
                and cleared["ui"]["logistics"].startswith("尚未收到本会话的数据。"),
                "previous success survived a round change")
        # Alternate diagnostics so a previous failure cannot satisfy a later check.
        for wire, reason in (("1880", "负载不完整"), ("1a001804", "第 3 字段"),
                             ("10808080808080808080021804", "第 2 字段"),
                             ("188480808010", "第 3 字段"), ("22001804", "第 4 字段")):
            await send(LOGISTICS, wire, qos=1)
            bad = await observe(None, number)
            require(LOGISTICS in bad["error"] and reason in bad["error"] and LOGISTICS not in bad["topics"],
                    f"malformed logistics {wire} restored a reading or lacked its diagnostic")
        await send(LOGISTICS, "08001800", qos=1)
        await send(TOPIC, FULL_WIRE)
        fresh = await observe(FULL, number)
        require(fresh["ui"]["economy"] == "0" and fresh["ui"]["logistics"]
                == "累计经济 —\n重装成功最高装配难度 0  ·  雷达加密等级 —", "new round lost zeros or merged old fields")
    for wrong in ("2801", "20002801", f"20{102 - robot:02x}2801", "20032801", "20672801", "207f2801"):
        await send(STATIC, wrong)
        await send(TOPIC, "085c")
        await observe(None)
        await send(STATIC, identity)
        await observe(None)
        await send(TOPIC, FULL_WIRE)
        await observe(FULL)

    # Three equal 1 Hz samples each renew the clock. A bad report during silence cannot.
    arrivals = []
    start = time.monotonic()
    for i in range(12):
        await asyncio.sleep(max(0, start + i * .5 - time.monotonic()))
        await send(STATIC, identity)
        await send(LOGISTICS, "1802")
        if i in (0, 2, 4):
            await send(TOPIC, FULL_WIRE)
        if i == 8:
            await send(TOPIC, "382d40")
        if i == 10:
            continue  # Leave the exact timer boundary to the deterministic session test.
        row = await observe(FULL, stale=i == 11)
        if i == 8:
            require(f"{TOPIC} 第 8 字段" in row["error"], "missing diagnostic during core silence")
        if i in (0, 2, 4):
            arrivals.append(row[AT])
        require(row[AT] == arrivals[-1], "receipt time moved during silence")
    require(row["staleTopics"] == [TOPIC], "core silence affected another topic")
    require(all(750 <= b - a <= 1250 for a, b in zip(arrivals, arrivals[1:])), "expected 1 Hz receipts")
    expired = next(r for r in qt.samples if r[AT] == arrivals[-1] and TOPIC in r["staleTopics"])
    require(2950 <= expired["elapsedMs"] - arrivals[-1] <= 3500, "unexpected report lifetime")
    await asyncio.sleep(.6)
    await send(TOPIC, "3800")
    fresh = await observe({"remain_time_all": 0})
    lost = await asyncio.to_thread(qt.wait, lambda r: STATIC in r["staleTopics"], "identity expiry", 6)
    check_sample(lost, None)
    require(lost["elapsedMs"] - fresh[AT] < 3000, "report expired before its owner")
    await send(TOPIC, "085d")
    await observe(None)
    await send(STATIC, identity)
    await observe(None)
    await send(TOPIC, "4000")
    await observe({"remain_time_step": 0})

    async def interrupt():
        await broker._sessions[str(robot)][1].writer.close()
        retry = await asyncio.to_thread(qt.wait, lambda r: r["retryWaiting"], "disconnect clears core data")
        check_sample(retry, None)

    await interrupt()
    sent.append([])
    await connect()
    await interrupt()
    check_sample(await asyncio.to_thread(qt.stop), None)
    await asyncio.sleep(.8)  # Past the first retry. Only an explicit restart may reconnect.
    stopped = await asyncio.to_thread(qt.perform, "none", lambda r: True, "stop cancels retry")
    require(not stopped["running"] and not stopped["retryWaiting"], "retry survived stop")
    check_sample(stopped, None)
    sent.append([])
    await connect(start=True)
    return dict(arrivalsMs=arrivals, expiredAtMs=expired["elapsedMs"], badReports=len(BAD) + 1,
                identityExpiredAtMs=lost["elapsedMs"], cancelledRetry=True)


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
                    require(not row[VALUE] or row[VALUE].get("maximum_difficulty_level") not in (91, 92, 93),
                            "unbound, wrong-seat or stale-identity reading transiently reached Qt")
    finally:
        await broker.shutdown()
        dump(folder / f"broker-{tag}.json", rows)
    check_closed(port)
    require(all(r["topic"] in wanted for r in rows if r["kind"] == "broker-publish"), "wrong topic delivered")
    result.update(check_packets(rows, robot, wanted, sent, topic=TOPIC), closedPort=port)
    return result


async def verify(executable, folder, result):
    require(TOPIC not in TOPICS | INFANTRY_TOPICS | COMMANDER_TOPICS and HEAVY_TOPICS == TOPICS | {"CustomByteBlock", "PenaltyInfo", "RobotPosition", "Buff", TOPIC},
            "unexpected heavy-only topics")
    for seat, robots, wanted in (("heavy", (1, 101), HEAVY_TOPICS), ("commander", (6, 106), COMMANDER_TOPICS),
                                ("infantry", (3, 4, 5, 103, 104, 105), INFANTRY_TOPICS), (None, (1, 101), TOPICS)):
        for robot in robots:
            tag = f"{seat or 'unspecified'}-{robot}"
            result[tag] = await check_seat(executable, folder, tag, robot, seat, wanted)
    result["pending"] = await check_pending(executable, folder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Debug")
    args = parser.parse_args()
    executable = executable_for(args.configuration)
    folder = ROOT / "logs" / datetime.now().strftime("check-tech-core-motion-state-receive-%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(f"Tech core receive evidence: {folder}", flush=True)
    result = {"configuration": args.configuration, "passed": False}
    try:
        asyncio.run(verify(executable, folder, result))
        result["passed"] = True
    except Exception:
        (folder / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
    finally:
        dump(folder / "summary.json", result)
    print("PASS: two heavy seats, ten exclusions, core expiry, retry, stop and held subscriptions.")


if __name__ == "__main__":
    main()
