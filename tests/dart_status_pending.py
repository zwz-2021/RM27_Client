"""AT-008/010/011/013/014/051. Exercise the real Qt receiver before the first and last SUBACK."""
import asyncio

from check_mqtt_receive import COMMANDER_TOPICS, require
from periodic_pending import CAPACITY, check_attempts, confirm, hold_subscription, publish, release_batch
from sentry_status_pending import barrier


TOPIC = "DartSelectTargetStatusSync"
STATIC = "RobotStaticStatus"
POSTURE = "SentryStatusSync"
OPEN = {"target_id": 5, "open": 2}


def cleared(row):
    return (row["dartStatus"] is None and row["dartAt"] is None
            and TOPIC not in row["topics"] and TOPIC not in row["staleTopics"])


async def fill(qt, reader, writer, subscriptions):
    # Eight valid darts spanning a round change and an identity conflict.
    # Fill the separate posture queue too. Neither can consume the other's slots.
    for topic, data in (
        ("GameStatus", "08012804303d38c801"), (STATIC, "20062806"),
        (TOPIC, "08011001"), (TOPIC, "1000"), (TOPIC, ""),
        ("GameStatus", "08022804303b38c801"),
        (TOPIC, "08ffffffff0f"), (TOPIC, "08021002"),
        (STATIC, "206a2806"), (STATIC, "2006"),
        (TOPIC, "08001000"), (TOPIC, "10ffffffff0f"), (TOPIC, "08051002"),
    ):
        publish(writer, topic, data)
    for i in range(CAPACITY):
        publish(writer, POSTURE, f"08{i + 1:02x}")
    publish(writer, TOPIC, "0807", retained=True)
    publish(writer, TOPIC + "/6", "0808")
    publish(writer, TOPIC, "080110")
    publish(writer, TOPIC, "0880808080100801")
    publish(writer, TOPIC, "12001002", number=10)
    await confirm(reader, writer, 10)
    held = await asyncio.to_thread(qt.perform, "none", lambda s: True, "before first SUBACK")
    require(held["connected"] and all(not s["subscriptionsReady"] and not s["topics"] and cleared(s)
                                      for s in qt.samples), "pending data escaped before first SUBACK")
    for name, packet in subscriptions.items():
        if name != TOPIC:
            writer.write(b"\x90\x03" + packet.to_bytes(2, "big") + b"\x01")


def order(rows):
    sequence = []
    for row in rows:
        value = row["dartStatus"]
        if value is None:
            require(cleared(row), "unbound data retained a receipt or arrival time")
        else:
            require(row["subscriptionsReady"] and row["receivedRobotId"] == 6 and row["dartAt"] is not None
                    and TOPIC in row["topics"] and TOPIC not in row["staleTopics"]
                    and all(type(v) is int for v in value.values()), "invalid queued dart receipt")
        step = (row["receivedRobotId"], row["gameCountdown"], value)
        if not sequence or sequence[-1] != step:
            sequence.append(step)
        if row["gameCountdown"] == "41":
            break
    expected = [
        (None, None, None), (None, "61", None), (6, "61", None),
        (6, "61", {"target_id": 1, "open": 1}), (6, "61", {"open": 0}), (6, "61", {}),
        (6, "59", None), (6, "59", {"target_id": 4294967295}), (6, "59", {"target_id": 2, "open": 2}),
        (None, "59", None), (6, "59", None), (6, "59", {"target_id": 0, "open": 0}),
        (6, "59", {"open": 4294967295}), (6, "59", OPEN), (6, "41", OPEN),
    ]
    require(sequence == expected, f"queued reports crossed an identity or round: {sequence}")
    return sequence


async def exercise(qt, reader, writer, mode):
    batch = mode in ("full", "overflow")
    subscriptions = await hold_subscription(reader, writer, TOPIC, robot_id=6, topics=COMMANDER_TOPICS,
                                            defer_all=batch)
    result = {"subscriptions": subscriptions}
    if batch:
        await fill(qt, reader, writer, subscriptions)
        result.update(beforeFirstAck=CAPACITY, postures=CAPACITY)
    else:
        publish(writer, TOPIC, "0807")
        publish(writer, STATIC, "206a")
        publish(writer, TOPIC, "0808")
        publish(writer, STATIC, "2006")
        publish(writer, TOPIC, "0809" if mode in ("reject", "timeout", "qos2") else "08051002")
    publish(writer, "GameStatus", "08022804303b38c801", number=1)
    if mode in ("oldSample", "oldIdentity"):
        result["heldSeconds"] = 1.25 if mode == "oldSample" else 3.25
    if await release_batch(qt, reader, writer, mode, result, topic=TOPIC, label="飞镖状态", cleared=cleared):
        end = await barrier(qt, reader, writer, 2)
        if mode == "full":
            result["order"] = order(qt.samples)
            require(end["sentryStatus"] == {"posture_id": 8}, "lost independent posture")
        elif mode == "oldIdentity":
            require(STATIC in end["staleTopics"] and all(cleared(s) for s in qt.samples),
                    "expired identity admitted a held report")
        else:
            require(end["dartStatus"] == OPEN and TOPIC not in end["staleTopics"], "missing held report")
        publish(writer, STATIC, "2006")
        updated = await barrier(qt, reader, writer, 3)
        require(updated["dartAt"] == end["dartAt"] and updated["dartStatus"] == end["dartStatus"],
                "identity update revived or refreshed a report")
        if mode == "oldSample":
            result["ageAtReleaseMs"] = end["elapsedMs"] - end["dartAt"]
            require(result["ageAtReleaseMs"] >= 1200, "arrival clock started at SUBACK")
            expired = await asyncio.to_thread(qt.wait, lambda s: TOPIC in s["staleTopics"], "dart expiry", 5)
            result["ageAtExpiryMs"] = expired["elapsedMs"] - end["dartAt"]
            require(expired["dartStatus"] == OPEN and expired["dartAt"] == end["dartAt"]
                    and STATIC not in expired["staleTopics"] and 2950 <= result["ageAtExpiryMs"] <= 3500,
                    "queued report did not expire by its own arrival time")
        publish(writer, TOPIC, "1000")
        fresh = await barrier(qt, reader, writer, 4)
        require(fresh["dartStatus"] == {"open": 0} and TOPIC not in fresh["staleTopics"],
                "failed to replace held value after retry")
        for number, (name, retained, reason) in enumerate((
                (TOPIC, True, "保留报文"), ("DartCommand", False, "未经订阅"),
                (TOPIC.lower(), False, "未经订阅"), (TOPIC + "/6", False, "未经订阅")), 5):
            publish(writer, name, "08071001", retained=retained)
            rejected = await barrier(qt, reader, writer, number)
            require(rejected["dartAt"] == fresh["dartAt"] and rejected["dartStatus"] == fresh["dartStatus"]
                    and reason in rejected["error"], f"failed to reject {name}, retained={retained}")
        require(cleared(await asyncio.to_thread(qt.stop)), "dart report survived stop")
        require(all(not s["dartStatus"] or s["dartStatus"].get("target_id") not in (7, 8, 9)
                    for s in qt.samples), "unbound or rejected report became visible")
    require(await reader.read() in (b"", b"\xe0\x00"), f"unexpected client traffic in {mode}")
    return result


async def check_pending(executable, evidence):
    pairs = (("reject", "full"), ("overflow", "oldIdentity"), ("timeout", "oldSample"), ("qos2", "qos0"))
    return await check_attempts(executable, evidence, "dart", pairs, exercise, robot_id=6, seat="commander")
