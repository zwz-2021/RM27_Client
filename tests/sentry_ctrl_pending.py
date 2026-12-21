"""AT-008/010/011/013/014/050. Delay the commander's SentryCtrlResult subscription."""
import asyncio

from check_mqtt_receive import TOPICS, require
from periodic_pending import check_attempts, hold_subscription, publish, release_batch
from sentry_status_pending import barrier


TOPIC = "SentryCtrlResult"
STATIC = "RobotStaticStatus"
COMMANDER_TOPICS = TOPICS | {"SentryStatusSync", TOPIC}
CAPACITY = 32  # Local trigger queue. The session keeps only the last five results.
SUCCESS = {"command_id": 7, "result_code": 0}
FIRST = (("08071000", SUCCESS), ("08071000", SUCCESS), ("", {}), ("1000", {"result_code": 0}))
SECOND = (("0800", {"command_id": 0}), ("08ffffffff0f", {"command_id": 4294967295}),
          ("080910ffffffff0f", {"command_id": 9, "result_code": 4294967295}), ("0807", {"command_id": 7}))
LAST = tuple((f"080c10{i:02x}", {"command_id": 12, "result_code": i}) for i in range(24))


def cleared(row):
    return (row["sentryResult"] is None and row["sentryResultAt"] is None
            and row["sentryResultCount"] == 0 and row["sentryResultHistory"] == []
            and TOPIC not in row["topics"] and TOPIC not in row["staleTopics"])


def fill(writer):
    require(len(FIRST + SECOND + LAST) == CAPACITY, "incorrect fixture size")
    publish(writer, "GameStatus", "08012804303d38c801")
    publish(writer, STATIC, "20062807")  # The explicit ID wins over the wrong type.
    for wire, _ in FIRST:
        publish(writer, TOPIC, wire)
    publish(writer, "GameStatus", "08022804303b38c801")
    for wire, _ in SECOND:
        publish(writer, TOPIC, wire)
    publish(writer, STATIC, "206a")
    publish(writer, STATIC, "2006")
    for wire, _ in LAST:
        publish(writer, TOPIC, wire)
    # These must neither occupy a 33rd slot nor replace any pending result.
    publish(writer, TOPIC, "080a", retained=True)
    publish(writer, TOPIC, "080710")
    publish(writer, TOPIC, "0880808080100807")
    publish(writer, TOPIC, "12001000")
    publish(writer, TOPIC, "1080808080101000", number=1)


def batch_states(clock, batch):
    reports = [value for _, value in batch]
    for count, value in enumerate(reports, 1):
        yield 6, clock, count, value, reports[max(0, count - 5):count]


def check_order(rows):
    # Keep counts in the comparison even if adjacent packets and times are identical.
    states = []
    for row in rows:
        value = row["sentryResult"]
        if value is None:
            require(cleared(row), "incomplete result reset")
        else:
            require(row["subscriptionsReady"] and row["receivedRobotId"] == 6 and row["sentryResultAt"] is not None
                    and TOPIC in row["topics"] and TOPIC not in row["staleTopics"], "invalid pending result")
            require(all(type(x) is int for x in value.values()), f"unexpected result field types {value}")
        state = (row["receivedRobotId"], row["gameCountdown"], row["sentryResultCount"],
                 value, row["sentryResultHistory"])
        if not states or states[-1] != state:
            states.append(state)
        if row["gameCountdown"] == "41":
            break
    expected = [
        (None, None, 0, None, []), (None, "61", 0, None, []), (6, "61", 0, None, []),
        *batch_states("61", FIRST), (6, "59", 0, None, []), *batch_states("59", SECOND),
        (None, "59", 0, None, []), (6, "59", 0, None, []), *batch_states("59", LAST),
        (6, "41", len(LAST), LAST[-1][1], [v for _, v in LAST[-5:]]),
    ]
    require(states == expected, f"incorrect pending results across round or identity changes {states}")
    return states


async def exercise(qt, reader, writer, mode):
    subscriptions = await hold_subscription(reader, writer, TOPIC, robot_id=6, topics=COMMANDER_TOPICS)
    result = {"subscriptions": subscriptions}
    if mode in ("full", "overflow"):
        fill(writer)
        result.update(held=CAPACITY, malformed=4, retained=1)
    else:
        if mode == "qos0":
            publish(writer, TOPIC, "08011000")
            publish(writer, STATIC, "206a")
            publish(writer, TOPIC, "08031000")
        publish(writer, STATIC, "2006")
        publish(writer, TOPIC, "080b10ff01" if mode in ("reject", "timeout", "qos2") else "08071000")
        publish(writer, "GameStatus", "0802280438c801", number=1)
    if mode in ("oldIdentity", "silence"):
        result["heldSeconds"] = 3.25 if mode == "oldIdentity" else 1.25

    if await release_batch(qt, reader, writer, mode, result, topic=TOPIC, label="哨兵干预结果",
                           cleared=cleared, capacity=CAPACITY):
        end = await barrier(qt, reader, writer, 2)
        if mode == "full":
            result["states"] = check_order(qt.samples)
        else:
            if mode == "oldIdentity":
                require(STATIC in end["staleTopics"] and all(cleared(s) for s in qt.samples),
                        "stale identity or failed connection admitted a result")
            else:
                require(end["sentryResult"] == SUCCESS and end["sentryResultCount"] == 1
                        and end["sentryResultHistory"] == [SUCCESS] and end["sentryResultAt"] is not None
                        and all(cleared(s) or s["sentryResult"] == SUCCESS for s in qt.samples),
                        "lost or replayed result before the first fresh report")
            publish(writer, STATIC, "2006")
            renewed = await barrier(qt, reader, writer, 3)
            require(renewed["sentryResultAt"] == end["sentryResultAt"]
                    and renewed["sentryResult"] == end["sentryResult"]
                    and renewed["sentryResultCount"] == end["sentryResultCount"],
                    "identity renewal changed or revived the result")
            if mode == "silence":
                result["ageAtReleaseMs"] = end["elapsedMs"] - end["sentryResultAt"]
                require(result["ageAtReleaseMs"] >= 1200, "result clock started at SUBACK")
                # Renew the identity only. A trigger remains valid past a periodic sample's lifetime.
                for number in (4, 5):
                    await asyncio.sleep(1)
                    publish(writer, STATIC, "2006")
                    quiet = await barrier(qt, reader, writer, number)
                    require(quiet["sentryResultAt"] == end["sentryResultAt"] and quiet["sentryResultCount"] == 1
                            and quiet["sentryResult"] == SUCCESS and TOPIC not in quiet["staleTopics"],
                            "silence expired or refreshed a trigger")
                result["quietMs"] = quiet["elapsedMs"] - end["sentryResultAt"]
                require(result["quietMs"] >= 3000, "insufficient trigger silence")
            publish(writer, TOPIC, "1000")
            fresh = await barrier(qt, reader, writer, 6)
            history = ([] if mode == "oldIdentity" else [SUCCESS]) + [{"result_code": 0}]
            require(fresh["sentryResultHistory"] == history and fresh["sentryResult"] == history[-1]
                    and fresh["sentryResultCount"] == len(history) and fresh["sentryResultAt"] is not None
                    and TOPIC in fresh["topics"] and TOPIC not in fresh["staleTopics"],
                    "new report after retry did not retain its own fields")
            result.update(heldAt=end["sentryResultAt"], freshAt=fresh["sentryResultAt"])
        require(cleared(await asyncio.to_thread(qt.stop)), "result survived stop")
    require(await reader.read() in (b"", b"\xe0\x00"), f"unexpected client traffic in {mode}")
    return result


async def check_pending(executable, evidence):
    pairs = (("reject", "full"), ("overflow", "oldIdentity"), ("timeout", "silence"), ("qos2", "qos0"))
    return await check_attempts(executable, evidence, "sentry-ctrl", pairs, exercise, robot_id=6, seat="commander")
