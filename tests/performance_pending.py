"""AT-029. Queue performance reports while their final SUBACK is held."""
import asyncio

from check_mqtt_receive import require
from periodic_pending import CAPACITY, check_attempts, confirm, hold_subscription, publish, release_batch


TOPIC = "RobotPerformanceSelectionSync"
RUNE = "RuneStatusSync"
CHOICE = {"shooter": 1, "chassis": 2, "sentry_control": 0}


def cleared(row):
    return (row["performanceSelection"] is None and row["performanceAt"] is None
            and TOPIC not in row["topics"] and TOPIC not in row["staleTopics"])


def fill(writer):
    # Eight valid reports in each independent queue, interleaved with changes
    # of round and static identity. Ownership is checked at ordered delivery.
    for topic, wire in (
        ("GameStatus", "0801280438c801"), (TOPIC, "0807"),  # before identity
        ("RobotStaticStatus", "2003"), (TOPIC, "1002"), (RUNE, "08021001"),
        (TOPIC, "0800"), (RUNE, "08021002"), (TOPIC, "1800"), (RUNE, "08021003"),
        (TOPIC, ""), (RUNE, "08021004"),
        ("GameStatus", "0802280438c801"), (RUNE, "08021005"), (TOPIC, "08ffffffff0f1801"),
        ("RobotStaticStatus", "2067"), (TOPIC, "1008"),  # wrong identity
        ("RobotStaticStatus", "2003"), (RUNE, "08021006"), (RUNE, "08021007"),
        (TOPIC, "080110021800"), (RUNE, "08021008"),
    ):
        publish(writer, topic, wire)
    # Rejected inputs must not evict a report or consume pending capacity.
    publish(writer, TOPIC, "0802", retained=True)
    publish(writer, TOPIC, "080110")                   # truncated
    publish(writer, TOPIC, "1081808080101000")         # overflow before a valid repeat
    publish(writer, TOPIC, "18012202ff")               # truncated extension
    publish(writer, TOPIC, "1a001800", number=1)       # wrong wire type before a valid repeat


def check_order(rows):
    states = []
    for row in rows:
        value = row["performanceSelection"]
        if value is not None:
            require(row["subscriptionsReady"] and row["receivedRobotId"] == 3 and row["performanceAt"] is not None
                    and TOPIC in row["topics"] and TOPIC not in row["staleTopics"], "invalid pending receipt")
        else:
            require(cleared(row), "missing selection left an arrival time or topic status")
        rune = row["rune"]
        state = (value, rune["activated_arms"] if rune is not None else None)
        if not states or states[-1] != state:
            states.append(state)
        if row["gameCountdown"] == "41":
            break
    empty = (None, None)
    a, b, c = {"chassis": 2}, {"shooter": 0}, {"sentry_control": 0}
    expected = [empty, (a, None), (a, 1), (b, 1), (b, 2), (c, 2), (c, 3), ({}, 3), ({}, 4),
                empty, (None, 5), ({"shooter": 4294967295, "sentry_control": 1}, 5),
                empty, (None, 6), (None, 7), (CHOICE, 7), (CHOICE, 8)]
    require(states == expected, f"incorrect pre-ready selections or rune order {states}")
    return states


async def barrier(qt, reader, writer, number):
    # A unique countdown follows every batch, including QoS 0 samples.
    token = 39 + number
    publish(writer, "GameStatus", f"0802280430{token:02x}38c801", number=number)
    await confirm(reader, writer, number)
    row = await asyncio.to_thread(qt.wait, lambda s: s["gameCountdown"] == str(token), f"barrier {token}", 5)
    require(row["subscriptionsReady"], "clock arrived before all SUBACKs")
    return row


async def exercise(qt, reader, writer, mode):
    result = {"subscriptions": await hold_subscription(reader, writer, TOPIC)}
    if mode in ("full", "overflow"):
        fill(writer)
        result.update(held=CAPACITY, runes=CAPACITY, malformed=4, retained=1)
    else:
        publish(writer, "RobotStaticStatus", "2003")
        wire = "080910091809" if mode in ("reject", "timeout", "qos2") else "080110021800"
        publish(writer, TOPIC, wire)
        publish(writer, "GameStatus", "0802280438c801", number=1)
    if mode in ("oldSample", "oldIdentity"):
        result["heldSeconds"] = 1.25 if mode == "oldSample" else 3.25

    if await release_batch(qt, reader, writer, mode, result, topic=TOPIC, label="性能选择", cleared=cleared):
        end = await barrier(qt, reader, writer, 2)
        if mode == "full":
            result["states"] = check_order(qt.samples)
        else:
            if mode == "oldIdentity":
                require("RobotStaticStatus" in end["staleTopics"] and all(cleared(s) for s in qt.samples),
                        "expired identity admitted a pending selection")
            else:
                require(end["performanceSelection"] == CHOICE and TOPIC not in end["staleTopics"],
                        "held report was dropped or incorrectly marked stale")
            publish(writer, "RobotStaticStatus", "2003")
            updated = await barrier(qt, reader, writer, 3)
            require(updated["performanceSelection"] == end["performanceSelection"]
                    and updated["performanceAt"] == end["performanceAt"], "identity refreshed a previous report")
            if mode == "oldSample":
                # The identity has just been renewed. Only the selection should
                # expire, counting the time spent in the pre-SUBACK mailbox.
                result["ageAtReleaseMs"] = end["elapsedMs"] - end["performanceAt"]
                require(result["ageAtReleaseMs"] >= 1200, "selection arrival clock started at SUBACK")
                expired = await asyncio.to_thread(qt.wait, lambda s: TOPIC in s["staleTopics"], "held expiry", 5)
                require(expired["performanceSelection"] == CHOICE and expired["performanceAt"] == end["performanceAt"]
                        and "RobotStaticStatus" not in expired["staleTopics"], "independent expiry failed")
                result["expiredAtMs"] = expired["elapsedMs"]
            publish(writer, TOPIC, "0802")
            fresh = await barrier(qt, reader, writer, 4)
            require(fresh["performanceSelection"] == {"shooter": 2} and TOPIC not in fresh["staleTopics"],
                    "new report after reconnect was not independently accepted")
            if mode == "oldSample":
                require(fresh["performanceAt"] - end["performanceAt"] >= 3000, "queue time missing from arrival")
            result.update(heldAt=end["performanceAt"], freshAt=fresh["performanceAt"])
        require(cleared(await asyncio.to_thread(qt.stop)), "selection survived stop")
        require(all(s["performanceSelection"] != {"shooter": 9, "chassis": 9, "sentry_control": 9}
                    for s in qt.samples), "abandoned selection crossed to the next attempt")
    require(await reader.read() in (b"", b"\xe0\x00"), f"unexpected client traffic in {mode}")
    return result


async def check_pending(executable, evidence):
    pairs = (("reject", "full"), ("overflow", "oldIdentity"), ("timeout", "oldSample"), ("qos2", "qos0"))
    return await check_attempts(executable, evidence, "performance", pairs, exercise)
