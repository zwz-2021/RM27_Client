"""AT-029/048/049/050/051. A local MQTT 3.1.1 peer that can delay subscription acknowledgements."""
import asyncio
from contextlib import suppress

from check_mqtt_receive import INFANTRY_TOPICS, QtProbe, mqtt_packet, require


CAPACITY = 8  # Default for ordered periodic reports. Triggered results have their own limit.


async def hold_subscription(reader, writer, pending, *, robot_id=3, topics=INFANTRY_TOPICS, defer_all=False):
    """Check exact QoS 1 subscriptions and withhold one SUBACK or the entire batch."""
    header, body = await mqtt_packet(reader)
    client_id = str(robot_id).encode("ascii")
    require(header == 0x10 and body[:7] == b"\x00\x04MQTT\x04" and body[7] & 2
            and body[10:] == len(client_id).to_bytes(2, "big") + client_id,
            f"expected clean MQTT 3.1.1 connection for {robot_id}")
    writer.write(b"\x20\x02\x00\x00")
    await writer.drain()
    subscriptions = {}
    for _ in topics:
        header, body = await mqtt_packet(reader)
        require(header == 0x82 and len(body) == 5 + int.from_bytes(body[2:4], "big") and body[-1] == 1,
                "expected a single QoS 1 subscription")
        topic = body[4:-1].decode("ascii")
        number = int.from_bytes(body[:2], "big")
        outstanding = subscriptions.values() if defer_all else (subscriptions.get(pending),)
        require(topic in topics and topic not in subscriptions and number > 0
                and number not in outstanding, f"unexpected SUBSCRIBE {topic} #{number}")
        subscriptions[topic] = number
        if topic != pending and not defer_all:
            writer.write(b"\x90\x03" + body[:2] + b"\x01")
            await writer.drain()
    require(pending in subscriptions, f"missing subscription for {pending}")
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


async def release_batch(qt, reader, writer, mode, result, *, topic, label, cleared, capacity=CAPACITY):
    """Use PUBACK #1 to prove the pending batch has reached Paho before the last SUBACK."""
    await confirm(reader, writer, 1)
    if "heldSeconds" in result:
        await asyncio.sleep(result["heldSeconds"])
    held = await asyncio.to_thread(qt.perform, "none", lambda s: True, f"held {topic} subscription")
    require(held["connected"] and all(not s["subscriptionsReady"] and not s["topics"]
            and cleared(s) for s in qt.samples), f"escaped pending batch or lost connection in {mode}")

    ack = b"\x90\x03" + result["subscriptions"][topic].to_bytes(2, "big")
    if mode == "reject":
        writer.write(ack + b"\x80")
        await writer.drain()
        ready = await asyncio.to_thread(qt.wait, lambda s: s["subscriptionsReady"] and "GameStatus" in s["topics"],
                                        f"{topic} 被拒后继续接收比赛状态", 6)
        detail = ready["connectionDetail"]
        require(all(word in detail for word in ("拒绝订阅", topic, "SUBACK", "0x80")), detail)
        require(all(not s["retryWaiting"] and cleared(s) for s in qt.samples), f"{topic} 拒订未隔离")
        result["denied"] = detail
        return False
    elif mode == "qos2":
        writer.write(ack + b"\x02")
        reason = ("QoS 超过 1", topic, "返回 2")
    elif mode == "overflow":
        publish(writer, topic, "0803")
        result["overflowAt"] = capacity + 1
        reason = (label, "积压")
    elif mode == "timeout":
        reason = ("订阅确认超时",)
    else:
        result["grantedQos"] = 0 if mode == "qos0" else 1
        writer.write(ack + bytes([result["grantedQos"]]))
        return True

    await writer.drain()
    failed = await asyncio.to_thread(qt.wait, lambda s: s["retryWaiting"], mode, 6)
    require(all(word in failed["error"] for word in reason), f"{mode} produced {failed['error']}")
    require(all(not s["subscriptionsReady"] and not s["topics"] and cleared(s) for s in qt.samples),
            f"failed {mode} attempt leaked data")
    result["error"] = failed["error"]
    return False


async def check_attempts(executable, evidence, name, pairs, exercise, *, robot_id=3, seat="infantry"):
    """拒订保留原连接。对端主动断开后，才在同一个 Qt 进程核对下一次订阅。"""
    results = {}
    for failure, recovery in pairs:
        connections = asyncio.Queue()

        def accept(reader, writer):
            connections.put_nowait((reader, writer))

        async with asyncio.timeout(35), await asyncio.start_server(accept, "127.0.0.1", 0) as server:
            port = server.sockets[0].getsockname()[1]
            try:
                with QtProbe(executable, evidence, f"qt-{name}-{failure}", port, robot_id=robot_id, seat=seat,
                             timeout_ms=3000 if failure == "timeout" else 8000) as qt:
                    for mode in (failure, recovery):
                        reader, writer = await connections.get()
                        try:
                            results[mode] = await exercise(qt, reader, writer, mode)
                        finally:
                            writer.close()
                            with suppress(ConnectionError):
                                await writer.wait_closed()
                        if mode == "reject":
                            await asyncio.to_thread(qt.wait, lambda s: s["retryWaiting"] and not s["topics"],
                                                    "对端关闭后清空本次连接读数")
                            qt.samples.clear()
                require(connections.empty(), f"unexpected third connection after {failure}")
            finally:
                server.close()
                while not connections.empty():
                    _, writer = connections.get_nowait()
                    writer.close()
    return {"passed": True, "clientBusinessPublishes": 0, "cases": results}
