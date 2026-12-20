"""AT-048. Hold the rune SUBACK and inspect the Qt session across attempts."""
import asyncio
from contextlib import suppress

from check_mqtt_receive import INFANTRY_TOPICS, QtProbe, mqtt_packet, require


TOPIC = "RuneStatusSync"
CAPACITY = 8  # Local ordered mailbox, independent of the 1 Hz publication rate.
PROGRESS = "080210041d0000e840"
RAW = {"rune_status": 2, "activated_arms": 4, "average_rings": 7.25}
ZERO = {"rune_status": 1, "activated_arms": 0, "average_rings": 0}


async def hold_rune(reader, writer):
    """Confirm all exact, single-topic QoS 1 subscriptions except the rune."""
    header, body = await mqtt_packet(reader)
    require(header == 0x10 and body[:7] == b"\x00\x04MQTT\x04" and body[7] & 2
            and body[10:] == b"\x00\x013", "expected clean MQTT 3.1.1 connection for red 3")
    writer.write(b"\x20\x02\x00\x00")
    await writer.drain()
    subscriptions = {}
    for _ in INFANTRY_TOPICS:
        header, body = await mqtt_packet(reader)
        require(header == 0x82 and len(body) == 5 + int.from_bytes(body[2:4], "big") and body[-1] == 1,
                "expected a single QoS 1 subscription")
        topic = body[4:-1].decode("ascii")
        number = int.from_bytes(body[:2], "big")
        require(topic in INFANTRY_TOPICS and topic not in subscriptions and number > 0
                and number != subscriptions.get(TOPIC), f"unexpected SUBSCRIBE {topic} #{number}")
        subscriptions[topic] = number
        if topic != TOPIC:
            writer.write(b"\x90\x03" + body[:2] + b"\x01")
            await writer.drain()
    require(TOPIC in subscriptions, "missing rune subscription")
    return subscriptions


def publish(writer, topic, hex_data, *, number=None, retained=False):
    name = topic.encode("ascii")
    identifier = b"" if number is None else number.to_bytes(2, "big")
    body = len(name).to_bytes(2, "big") + name + identifier + bytes.fromhex(hex_data)
    require(len(body) < 128, "fixture needs a longer MQTT length encoding")
    flags = 0x30 | (2 if number else 0) | int(retained)
    writer.write(bytes([flags, len(body)]) + body)


async def confirm(reader, writer, number):
    await writer.drain()
    require(await mqtt_packet(reader) == (0x40, number.to_bytes(2, "big")), f"expected PUBACK #{number}")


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
    subscriptions = await hold_rune(reader, writer)
    ack = b"\x90\x03" + subscriptions[TOPIC].to_bytes(2, "big")
    result = {"subscriptions": subscriptions}
    if mode in ("full", "overflow"):
        fill(writer)
        result.update(held=CAPACITY, malformed=4, retained=1)
    else:
        publish(writer, "GameStatus", "0802280438c801")  # 200 s
        publish(writer, "RobotStaticStatus", "2003")
        publish(writer, TOPIC, PROGRESS, number=1)
    await confirm(reader, writer, 1)
    if mode in ("oldClock", "oldIdentity"):
        result["heldSeconds"] = 1.25 if mode == "oldClock" else 3.25
        await asyncio.sleep(result["heldSeconds"])
    held = await asyncio.to_thread(qt.perform, "none", lambda s: True, "held rune subscription")
    require(held["connected"] and all(not s["subscriptionsReady"] and not s["topics"]
            and cleared(s) for s in qt.samples), f"escaped pending batch or lost connection in {mode}")

    if mode in ("reject", "overflow", "timeout"):
        if mode == "reject":
            writer.write(ack + b"\x80")
            reason = ("拒绝订阅", TOPIC, "SUBACK", "0x80")
        elif mode == "overflow":
            publish(writer, TOPIC, "0803")
            result["overflowAt"] = CAPACITY + 1
            reason = ("机关", "积压")
        else:
            reason = ("订阅确认超时",)
        await writer.drain()
        failed = await asyncio.to_thread(qt.wait, lambda s: s["retryWaiting"], mode, 6)
        require(all(word in failed["error"] for word in reason), f"{mode} produced {failed['error']}")
        require(all(not s["subscriptionsReady"] and not s["topics"] and cleared(s) for s in qt.samples),
                f"failed {mode} attempt leaked data")
        result["error"] = failed["error"]
    else:
        writer.write(ack + b"\x01")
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
    """Each failed subscription is followed by a new attempt in the same Qt process."""
    results = {}
    for failure, recovery in (("reject", "full"), ("overflow", "oldIdentity"), ("timeout", "oldClock")):
        connections = asyncio.Queue()

        def accept(reader, writer):
            connections.put_nowait((reader, writer))

        async with asyncio.timeout(35), await asyncio.start_server(accept, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            try:
                with QtProbe(executable, evidence, f"qt-rune-{failure}", port, seat="infantry",
                             timeout_ms=3000 if failure == "timeout" else 8000) as qt:
                    for mode in (failure, recovery):
                        reader, writer = await connections.get()
                        try:
                            results[mode] = await exercise(qt, reader, writer, mode)
                        finally:
                            writer.close()
                            with suppress(ConnectionError):
                                await writer.wait_closed()
                require(connections.empty(), f"unexpected third connection after {failure}")
            finally:
                server.close()
                while not connections.empty():
                    _, writer = connections.get_nowait()
                    writer.close()
    return {"passed": True, "clientBusinessPublishes": 0, "cases": results}
