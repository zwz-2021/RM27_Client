"""AT-048. Hold the rune SUBACK and inspect the Qt session across attempts."""
import asyncio

from check_mqtt_receive import require
from periodic_pending import CAPACITY, check_attempts, confirm, hold_subscription, publish, release_batch


TOPIC = "RuneStatusSync"
PROGRESS = "080210041d0000e840"
RAW = {"rune_status": 2, "activated_arms": 4, "average_rings": 7.25}
ZERO = {"rune_status": 1, "activated_arms": 0, "average_rings": 0}


async def hold_rune(reader, writer):
    return await hold_subscription(reader, writer, TOPIC)


def fill(writer):
    # At 180 s an idle sample confirms the next activation is large. A round
    # or identity change must revoke that evidence even within a single drain.
    for topic, wire in (
        ("GameStatus", "0801280438b401"), (TOPIC, "08031007"),  # no identity
        ("RobotStaticStatus", "2003"), (TOPIC, "0801"), (TOPIC, PROGRESS), (TOPIC, ""),
        ("GameStatus", "0802280438b401"), (TOPIC, PROGRESS),
        ("RobotStaticStatus", "2067"), (TOPIC, "08031009"),  # mismatched identity
        ("RobotStaticStatus", "2003"), (TOPIC, "080110001d00000000"), (TOPIC, PROGRESS),
    ):
        publish(writer, topic, wire)
    # All eight slots are full. Rejected samples must neither overflow the
    # mailbox nor displace any of the earlier valid messages.
    publish(writer, TOPIC, "0803", retained=True)
    publish(writer, TOPIC, "08021d0000")        # truncated float
    publish(writer, TOPIC, "088080808010")      # uint32 overflow
    publish(writer, TOPIC, "08021d0000807f")    # positive infinity
    publish(writer, TOPIC, "0a0102", number=1)  # wrong wire type


def check_order(rows):
    states = []
    for row in rows:
        present = row["rune"] is not None
        require(present == (TOPIC in row["topics"]) == (row["runeAt"] is not None),
                "presence, arrival and topic status disagree")
        if present:
            require(row["subscriptionsReady"] and row["receivedRobotId"] == 3
                    and TOPIC not in row["staleTopics"], "rune accepted with wrong identity or age")
        state = (row["rune"], row["runeValidAverage"])
        if not states or states[-1] != state:
            states.append(state)
        if row["gameCountdown"] == "41":
            break
    empty = (None, None)
    expected = [empty, ({"rune_status": 1}, None), (RAW, 7.25), ({}, None),
                empty, (RAW, None), empty, (ZERO, None), (RAW, 7.25)]
    require(states == expected, f"incorrect pre-ready rune sequence {states}")
    return states


def cleared(row):
    return (row["rune"] is None and row["runeAt"] is None and row["runeValidAverage"] is None
            and TOPIC not in row["topics"] and TOPIC not in row["staleTopics"])


async def exercise(qt, reader, writer, mode):
    result = {"subscriptions": await hold_rune(reader, writer)}
    if mode in ("full", "overflow"):
        fill(writer)
        result.update(held=CAPACITY, malformed=4, retained=1)
    else:
        publish(writer, "GameStatus", "0802280438c801")  # 200 s
        publish(writer, "RobotStaticStatus", "2003")
        publish(writer, TOPIC, PROGRESS, number=1)
    if mode in ("oldClock", "oldIdentity"):
        result["heldSeconds"] = 1.25 if mode == "oldClock" else 3.25
    if await release_batch(qt, reader, writer, mode, result, topic=TOPIC, label="机关", cleared=cleared):
        # A fresh clock with a unique countdown forms a barrier behind the
        # batch. It must not make an earlier score valid retroactively.
        publish(writer, "GameStatus", "08022804302938b401" if mode == "full" else "08022804302938c801",
                number=2)
        await confirm(reader, writer, 2)
        end = await asyncio.to_thread(qt.wait, lambda s: s["gameCountdown"] == "41", "drained rune batch", 5)
        require(end["subscriptionsReady"], "clock arrived before all SUBACKs")
        if mode == "full":
            result["states"] = check_order(qt.samples)
        else:
            if mode == "oldIdentity":
                require("RobotStaticStatus" in end["staleTopics"] and all(cleared(s) for s in qt.samples),
                        "expired identity admitted a held rune")
            else:
                require(end["rune"] == RAW and TOPIC not in end["staleTopics"]
                        and all(s["runeValidAverage"] is None for s in qt.samples)
                        and any(s["rune"] == RAW and "GameStatus" in s["staleTopics"] for s in qt.samples),
                        "expired clock granted a score or erased the report")
            publish(writer, "RobotStaticStatus", "2003")
            publish(writer, "GameStatus", "08022804302a38c801", number=3)
            await confirm(reader, writer, 3)
            new = await asyncio.to_thread(qt.wait, lambda s: s["gameCountdown"] == "42", "renewed clock", 4)
            require(new["rune"] == end["rune"] and new["runeAt"] == end["runeAt"]
                    and new["runeValidAverage"] is None, "context renewal revived a held sample")
            publish(writer, TOPIC, PROGRESS, number=4)
            await confirm(reader, writer, 4)
            fresh = await asyncio.to_thread(qt.wait, lambda s: s["runeValidAverage"] == 7.25, "new rune", 4)
            require(fresh["rune"] == RAW and TOPIC not in fresh["staleTopics"], "rune recovery failed")
            if mode == "oldClock":
                require(fresh["runeAt"] - end["runeAt"] >= 1000, "queue time missing from rune arrival")
            result.update(heldAt=end["runeAt"], freshAt=fresh["runeAt"])
        require(cleared(await asyncio.to_thread(qt.stop)), "rune survived stop")
    require(await reader.read() in (b"", b"\xe0\x00"), f"unexpected client traffic in {mode}")
    return result


async def check_pending(executable, evidence):
    pairs = (("reject", "full"), ("overflow", "oldIdentity"), ("timeout", "oldClock"))
    return await check_attempts(executable, evidence, "rune", pairs, exercise)
