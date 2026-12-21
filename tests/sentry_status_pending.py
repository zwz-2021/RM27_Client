"""AT-010/011/013/014/049. Hold the commander's SentryStatusSync SUBACK."""
import asyncio

from check_mqtt_receive import COMMANDER_TOPICS, require
from periodic_pending import CAPACITY, check_attempts, confirm, hold_subscription, publish, release_batch


TOPIC = "SentryStatusSync"
STATIC = "RobotStaticStatus"
MOVING = {"posture_id": 3, "is_weakened": False, "is_powered": True}


def cleared(row):
    return (row["sentryStatus"] is None and row["sentryAt"] is None
            and TOPIC not in row["topics"] and TOPIC not in row["staleTopics"])


def fill(writer):
    # Eight distinct, eligible reports. Both the round boundary and the
    # mismatched aerial ID must clear the preceding reading during the drain.
    for topic, wire in (
        ("GameStatus", "08012804303d38c801"), (STATIC, "20062807"),
        (TOPIC, "080110011801"), (TOPIC, "1000"), (TOPIC, ""),
        ("GameStatus", "08022804303b38c801"),
        (TOPIC, "08ffffffff0f1800"), (TOPIC, "0802"),
        (STATIC, "206a2806"), (STATIC, "2006"),
        (TOPIC, "08001000"), (TOPIC, "10011800"), (TOPIC, "080310001801"),
    ):
        publish(writer, topic, wire)
    # Rejected packets must not use a ninth slot or evict a valid report.
    publish(writer, TOPIC, "0804", retained=True)
    publish(writer, TOPIC, "080110")              # truncated flag
    publish(writer, TOPIC, "088080808010")        # posture outside uint32
    publish(writer, TOPIC, "1a001800")            # wrong type before a valid repeat
    publish(writer, TOPIC, "10021000", number=1)  # invalid bool before a valid repeat


def check_order(rows):
    states = []
    for row in rows:
        value = row["sentryStatus"]
        if value is None:
            require(cleared(row), "missing posture retained a timestamp or topic state")
        else:
            require(row["subscriptionsReady"] and row["receivedRobotId"] == 6 and row["sentryAt"] is not None
                    and TOPIC in row["topics"] and TOPIC not in row["staleTopics"], "invalid pending receipt")
            require(all(type(v) is (int if k == "posture_id" else bool) for k, v in value.items()),
                    f"wrong posture field types {value}")
        state = (row["receivedRobotId"], row["gameCountdown"], value)
        if not states or states[-1] != state:
            states.append(state)
        if row["gameCountdown"] == "41":
            break
    expected = [
        (None, None, None), (None, "61", None), (6, "61", None),
        (6, "61", {"posture_id": 1, "is_weakened": True, "is_powered": True}),
        (6, "61", {"is_weakened": False}), (6, "61", {}),
        (6, "59", None), (6, "59", {"posture_id": 4294967295, "is_powered": False}),
        (6, "59", {"posture_id": 2}), (None, "59", None), (6, "59", None),
        (6, "59", {"posture_id": 0, "is_weakened": False}),
        (6, "59", {"is_weakened": True, "is_powered": False}), (6, "59", MOVING), (6, "41", MOVING),
    ]
    require(states == expected, f"incorrect pre-ready identity, clock or posture sequence {states}")
    return states


async def barrier(qt, reader, writer, number):
    # A distinct countdown identifies the end of each batch, even at QoS 0.
    token = 39 + number
    publish(writer, "GameStatus", f"0802280430{token:02x}38c801", number=number)
    await confirm(reader, writer, number)
    row = await asyncio.to_thread(qt.wait, lambda s: s["gameCountdown"] == str(token), f"barrier {token}", 5)
    require(row["subscriptionsReady"], "clock arrived before all SUBACKs")
    return row


async def exercise(qt, reader, writer, mode):
    subscriptions = await hold_subscription(reader, writer, TOPIC, robot_id=6, topics=COMMANDER_TOPICS)
    result = {"subscriptions": subscriptions}
    if mode in ("full", "overflow"):
        fill(writer)
        result.update(held=CAPACITY, malformed=4, retained=1)
    else:
        if mode == "qos0":
            publish(writer, TOPIC, "0807")  # before identity
            publish(writer, STATIC, "206a")
            publish(writer, TOPIC, "0808")  # wrong identity
        publish(writer, STATIC, "2006")
        publish(writer, TOPIC, "0809" if mode in ("reject", "timeout", "qos2") else "080310001801")
        publish(writer, "GameStatus", "0802280438c801", number=1)
    if mode in ("oldSample", "oldIdentity"):
        result["heldSeconds"] = 1.25 if mode == "oldSample" else 3.25

    if await release_batch(qt, reader, writer, mode, result, topic=TOPIC, label="哨兵姿态", cleared=cleared):
        end = await barrier(qt, reader, writer, 2)
        if mode == "full":
            result["states"] = check_order(qt.samples)
        else:
            if mode == "oldIdentity":
                require(STATIC in end["staleTopics"] and all(cleared(s) for s in qt.samples),
                        "stale identity or an abandoned batch admitted a posture")
            else:
                require(end["sentryStatus"] == MOVING and TOPIC not in end["staleTopics"],
                        "held posture missing or incorrectly expired")
            publish(writer, STATIC, "2006")
            updated = await barrier(qt, reader, writer, 3)
            require(updated["sentryStatus"] == end["sentryStatus"] and updated["sentryAt"] == end["sentryAt"],
                    "renewing identity revived or refreshed a previous report")
            if mode == "oldSample":
                result["ageAtReleaseMs"] = end["elapsedMs"] - end["sentryAt"]
                require(result["ageAtReleaseMs"] >= 1200, "arrival clock started at SUBACK")
                expired = await asyncio.to_thread(qt.wait, lambda s: TOPIC in s["staleTopics"], "held expiry", 5)
                require(expired["sentryStatus"] == MOVING and expired["sentryAt"] == end["sentryAt"]
                        and STATIC not in expired["staleTopics"], "independent expiry failed")
                result["expiredAtMs"] = expired["elapsedMs"]
                require(2950 <= expired["elapsedMs"] - end["sentryAt"] <= 3500, "incorrect posture lifetime")
            publish(writer, TOPIC, "1800")
            fresh = await barrier(qt, reader, writer, 4)
            require(fresh["sentryStatus"] == {"is_powered": False} and TOPIC not in fresh["staleTopics"],
                    "fresh posture after retry did not replace all fields")
            result.update(heldAt=end["sentryAt"], freshAt=fresh["sentryAt"])
        require(cleared(await asyncio.to_thread(qt.stop)), "posture survived stop")
        require(all(s["sentryStatus"] not in ({"posture_id": 7}, {"posture_id": 8}, {"posture_id": 9})
                    for s in qt.samples), "unbound or abandoned posture became visible")
    require(await reader.read() in (b"", b"\xe0\x00"), f"unexpected client traffic in {mode}")
    return result


async def check_pending(executable, evidence):
    pairs = (("reject", "full"), ("overflow", "oldIdentity"), ("timeout", "oldSample"), ("qos2", "qos0"))
    return await check_attempts(executable, evidence, "sentry", pairs, exercise, robot_id=6, seat="commander")
