"""AT-008/010/011/013/014/018/046/047. Hold the heavy client's MQTT acknowledgements."""
import asyncio

from check_mqtt_receive import HEAVY_TOPICS, require
from periodic_pending import CAPACITY, check_attempts, confirm, hold_subscription, publish, release_batch
from sentry_status_pending import barrier


TOPIC = "TechCoreMotionStateSync"
STATIC = "RobotStaticStatus"
LOGISTICS = "GlobalLogisticsStatus"
VALUE = "techCoreMotionState"
AT = "techCoreMotionStateAt"
# §2.2.22 in field order, independent of the shared codec and simulator.
FULL_WIRE = "080410031801200028013002382d400f"
FULL = dict(maximum_difficulty_level=4, basic_state=3, putin_state=1, move_state=0, rotate_state=1,
            enemy_core_status=2, remain_time_all=45, remain_time_step=15)


def cleared(row):
    return (row[VALUE] is None and row[AT] is None
            and TOPIC not in row["topics"] and TOPIC not in row["staleTopics"])


def logistics_at(row, *, stale=False):
    entries = [item for item in row["ui"]["topics"] if item["topic"] == LOGISTICS]
    summary = "数据已过期，等待新的报文。" if stale else "累计经济 123\n重装成功最高装配难度 2  ·  雷达加密等级 —"
    require(LOGISTICS in row["topics"] and (LOGISTICS in row["staleTopics"]) == stale
            and row["totalEconomy"] == "123" and row["ui"]["logistics"] == summary
            and len(entries) == 1 and entries[0]["received"] and entries[0]["stale"] == stale
            and entries[0]["receivedAtMs"] >= 0, f"wrong held logistics reading: {entries}")
    return entries[0]["receivedAtMs"]


async def fill(qt, reader, writer, subscriptions):
    # Eight valid reports, separated by both a round change and a change of owner.
    for name, wire in (
        ("GameStatus", "08012804303d38c801"), (STATIC, "20012803"),
        (TOPIC, "08021001"), (TOPIC, "3800"), (TOPIC, ""),
        ("GameStatus", "08022804303b38c801"),
        (TOPIC, "30ffffffff0f"), (TOPIC, "4000"),
        (STATIC, "20652801"), (STATIC, "2001"),
        (TOPIC, "180020002800"), (TOPIC, "38ffffffff0f"), (TOPIC, FULL_WIRE),
    ):
        publish(writer, name, wire)
    # Neither an invalid report nor a retained or misrouted one may take the ninth slot.
    publish(writer, TOPIC, "085b", retained=True)
    publish(writer, TOPIC + "/1", "085c")
    publish(writer, TOPIC, "080440")
    publish(writer, TOPIC, "4080808080104000")
    publish(writer, TOPIC, "1a001800", number=10)
    await confirm(reader, writer, 10)
    held = await asyncio.to_thread(qt.perform, "none", lambda s: True, "before first SUBACK")
    require(held["connected"] and all(not r["subscriptionsReady"] and not r["topics"] and cleared(r)
                                      for r in qt.samples), "reports escaped before first SUBACK")
    for name, number in subscriptions.items():
        if name != TOPIC:
            writer.write(b"\x90\x03" + number.to_bytes(2, "big") + b"\x01")


def check_order(rows):
    sequence = []
    for row in rows:
        value = row[VALUE]
        if value is None:
            require(cleared(row), "unbound report retained its timestamp or topic state")
        else:
            require(row["subscriptionsReady"] and row["receivedRobotId"] == 1 and row[AT] is not None
                    and TOPIC in row["topics"] and TOPIC not in row["staleTopics"]
                    and all(type(v) is int for v in value.values()), "invalid queued receipt")
        step = (row["receivedRobotId"], row["gameCountdown"], value)
        if not sequence or sequence[-1] != step:
            sequence.append(step)
        if row["gameCountdown"] == "41":
            break
    expected = [
        (None, None, None), (None, "61", None), (1, "61", None),
        (1, "61", {"maximum_difficulty_level": 2, "basic_state": 1}),
        (1, "61", {"remain_time_all": 0}), (1, "61", {}),
        (1, "59", None), (1, "59", {"enemy_core_status": 4294967295}),
        (1, "59", {"remain_time_step": 0}), (None, "59", None), (1, "59", None),
        (1, "59", {"putin_state": 0, "move_state": 0, "rotate_state": 0}),
        (1, "59", {"remain_time_all": 4294967295}), (1, "59", FULL), (1, "41", FULL),
    ]
    require(sequence == expected, f"queued reports crossed an identity or round: {sequence}")
    return sequence


async def exercise(qt, reader, writer, mode):
    batch = mode in ("full", "overflow")
    subscriptions = await hold_subscription(reader, writer, TOPIC, robot_id=1, topics=HEAVY_TOPICS,
                                            defer_all=batch)
    result = {"subscriptions": subscriptions}
    if batch:
        await fill(qt, reader, writer, subscriptions)
        result["beforeFirstAck"] = CAPACITY
    else:
        publish(writer, TOPIC, "085b")
        publish(writer, STATIC, "2065")
        publish(writer, TOPIC, "085c")
        publish(writer, STATIC, "2001")
        if mode == "oldSample":
            publish(writer, LOGISTICS, "107b1802", number=11)  # 123 earned, highest successful level 2.
            await confirm(reader, writer, 11)
            # Separate the arrivals so a bad packet that only refreshes the clock also fails.
            await asyncio.sleep(.55)
            publish(writer, LOGISTICS, "1a001804")  # Wrong wire type for field 3, then a valid level 4.
        publish(writer, TOPIC, "085d" if mode in ("reject", "timeout", "qos2") else FULL_WIRE)
    publish(writer, "GameStatus", "08022804303b38c801", number=1)
    if mode in ("oldSample", "oldIdentity"):
        result["heldSeconds"] = 1.25 if mode == "oldSample" else 3.25
    if await release_batch(qt, reader, writer, mode, result, topic=TOPIC, label="科技核心运动状态", cleared=cleared):
        end = await barrier(qt, reader, writer, 2)
        if mode == "full":
            result["order"] = check_order(qt.samples)
        elif mode == "oldIdentity":
            require(STATIC in end["staleTopics"] and all(cleared(r) for r in qt.samples),
                    "expired identity admitted a held report")
        else:
            require(end[VALUE] == FULL and TOPIC not in end["staleTopics"], "missing held report")
        publish(writer, STATIC, "2001")
        updated = await barrier(qt, reader, writer, 3)
        require(updated[AT] == end[AT] and updated[VALUE] == end[VALUE], "identity update revived a report")
        if mode == "oldSample":
            # Replaying the earlier mismatched identity can replace the pending diagnostic.
            require(any(f"{LOGISTICS} 坏包" in r["error"] and "第 3 字段" in r["error"] for r in qt.samples),
                    "missing diagnostic for malformed pending logistics")
            at = logistics_at(end)
            result["logisticsAgeAtReleaseMs"] = end["elapsedMs"] - at
            require(end[AT] - at >= 500 and logistics_at(updated) == at,
                    "bad report, SUBACK or identity refresh renewed pending logistics")
            result["ageAtReleaseMs"] = end["elapsedMs"] - end[AT]
            require(result["ageAtReleaseMs"] >= 1200, "arrival clock started at SUBACK")
            await asyncio.to_thread(qt.wait, lambda r: {TOPIC, LOGISTICS} <= set(r["staleTopics"]),
                                    "core and logistics expiry", 5)
            # Check the first expiry of each topic so an early timeout cannot hide behind the other.
            logistics = next(r for r in qt.samples if LOGISTICS in r["staleTopics"])
            result["logisticsAgeAtExpiryMs"] = logistics["elapsedMs"] - at
            require(logistics_at(logistics, stale=True) == at and 2950 <= result["logisticsAgeAtExpiryMs"] <= 3500,
                    "held logistics gained time in the queue")
            expired = next(r for r in qt.samples if TOPIC in r["staleTopics"])
            result["ageAtExpiryMs"] = expired["elapsedMs"] - end[AT]
            require(expired[VALUE] == FULL and expired[AT] == end[AT] and STATIC not in expired["staleTopics"]
                    and 2950 <= result["ageAtExpiryMs"] <= 3500, "held report gained time in the queue")
        publish(writer, TOPIC, "4000")
        fresh = await barrier(qt, reader, writer, 4)
        require(fresh[VALUE] == {"remain_time_step": 0} and TOPIC not in fresh["staleTopics"],
                "fresh report did not replace held value")
        for number, (name, retained) in enumerate(((TOPIC, True), ("AssemblyCommand", False),
                                                   (TOPIC.lower(), False), (TOPIC + "/1", False)), 5):
            publish(writer, name, "085d", retained=retained)
            rejected = await barrier(qt, reader, writer, number)
            reason = "保留报文" if retained else "未经订阅"
            require(rejected[AT] == fresh[AT] and rejected[VALUE] == fresh[VALUE] and reason in rejected["error"],
                    f"failed to reject {name}, retained={retained}")
        require(cleared(await asyncio.to_thread(qt.stop)), "report survived stop")
        require(all(not r[VALUE] or r[VALUE].get("maximum_difficulty_level") not in (91, 92, 93)
                    for r in qt.samples), "unbound or rejected report became visible")
    require(await reader.read() in (b"", b"\xe0\x00"), f"unexpected client traffic in {mode}")
    return result


async def check_pending(executable, evidence):
    pairs = (("reject", "full"), ("overflow", "oldIdentity"), ("timeout", "oldSample"), ("qos2", "qos0"))
    return await check_attempts(executable, evidence, "tech-core", pairs, exercise, robot_id=1, seat="heavy")
