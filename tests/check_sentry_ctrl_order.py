"""AT-008/011/014/050/062/063. Hold real PUBACKs while the console and MQTT stay live."""
import asyncio
from contextlib import AsyncExitStack, contextmanager
from contextvars import ContextVar
import sys
import time
from unittest.mock import patch
from urllib.parse import urlsplit

from amqtt.broker import Broker
from amqtt.mqtt.protocol.broker_handler import BrokerProtocolHandler
from amqtt.mqtt.puback import PubackPacket
import paho.mqtt.client as mqtt

from check_hevc_decode import json_file
from check_mqtt_receive import require
from check_robot_module_status import console_service
from check_sentry_ctrl_receive import ACCEPT, REJECT, check_status, confirmed, snapshot
from check_sentry_ctrl_result import ACTION, draft
from check_sentry_status_publish import BLUE, COMMAND, RED, RESULT, TOPIC as STATUS, wait_ctrl_ready
from simulator.protocol.rm27_base_pb2 import GameStatus
from simulator.tools.smoke_test import check_stopped
from simulator_publications import run_publication_check, wait_for
from static_limits import check_closed, static_fields


PEER = "sentry_order_fixture"
GAME, STATIC = "GameStatus", "RobotStaticStatus"
REASONS = {GAME: "局次", STATIC: "身份"}
OFFLINE = "未连接"


@contextmanager
def delay_receipts(acks):
    """Pair an incoming PUBLISH with its PUBACK in the same AMQTT task, before the write lock."""
    incoming = ContextVar("incoming", default=None)
    publish, send = BrokerProtocolHandler.handle_publish, BrokerProtocolHandler._send_packet
    held, pending = {STATIC}, []

    async def track(handler, packet):
        token = incoming.set(packet)
        try:
            await publish(handler, packet)
        finally:
            incoming.reset(token)

    async def intercept(handler, packet):
        request = incoming.get()
        if not (isinstance(packet, PubackPacket) and request and request.topic_name in REASONS):
            return await send(handler, packet)
        require(request.packet_id == packet.packet_id, "PUBACK mismatch")
        row = dict(at=time.monotonic(), clientId=handler.session.client_id, topic=request.topic_name,
                   wire=request.data.hex(), id=packet.packet_id, dup=request.dup_flag, held=request.topic_name in held)
        acks.append(row)
        if row["held"]:
            pending.append((handler, packet, row))
            return
        await send(handler, packet)
        row["sent"] = time.monotonic()

    async def release(topic, *, before=None):
        if before is None:
            held.remove(topic)
        released = 0
        for item in pending.copy():
            handler, packet, row = item
            if row["topic"] == topic and (before is None or row["at"] < before):
                await send(handler, packet)
                row["sent"] = time.monotonic()
                pending.remove(item)
                released += 1
        require(released, f"No delayed {topic} to release")

    with patch.object(BrokerProtocolHandler, "handle_publish", track), \
            patch.object(BrokerProtocolHandler, "_send_packet", intercept):
        yield held, release
    require(not pending and not held, "Unreleased acknowledgements")


def check_order(packets, expected):
    """Interpret each anonymous result using only the preceding wire identity and round."""
    robot = current = None
    seen = []
    for row in packets:
        if row["topic"] == GAME:
            current = GameStatus.FromString(bytes.fromhex(row["wire"])).current_round
        elif row["topic"] == STATIC:
            robot = static_fields(row["wire"]).get("robot_id")
        elif row["topic"] == RESULT:
            require(row["qos"] == 0 and not row["retain"], f"Wrong result delivery: {row}")
            seen.append((robot, current, row["wire"]))
    require(seen == expected, f"Wrong order or unexpected replay: {seen}, expected {expected}")


async def exercise(directory):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 "check_sentry_ctrl_receive.Trace": {}}})
    rows = broker.plugins_manager.get_plugin("Trace").packets
    checks, acks, observed, callbacks, expected, grants = [], [], [], [], [], []
    async with AsyncExitStack() as services:
        for name, data in (("broker", rows), ("pubacks", acks), ("subscriber", observed),
                           ("checks", checks), ("callbacks", callbacks)):
            services.callback(json_file, directory / f"{name}.json", data)
        await broker.start()
        services.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        held, release = services.enter_context(delay_receipts(acks))
        peer = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=PEER, reconnect_on_failure=False)
        peer.on_subscribe = lambda client, data, mid, codes, props: grants.extend(code.value for code in codes)
        peer.on_message = lambda client, data, msg: observed.append(
            dict(at=time.monotonic(), topic=msg.topic, wire=msg.payload.hex(), qos=msg.qos, retain=msg.retain))
        await asyncio.to_thread(peer.connect, "127.0.0.1", port)
        services.push_async_callback(asyncio.to_thread, peer.loop_stop)
        services.push_async_callback(asyncio.to_thread, peer.disconnect)
        peer.loop_start()
        await wait_for(peer.is_connected)
        require(peer.subscribe([(t, 0) for t in (GAME, STATIC, RESULT)])[0] == mqtt.MQTT_ERR_SUCCESS,
                "Observer subscription failed")
        await wait_for(lambda: grants == [0, 0, 0])
        url, command, state, app = await services.enter_async_context(console_service(port, include_app=True))
        publisher = app.fastapi_app.state.simulator.mqtt_publisher
        source = publisher.client_id
        await wait_for(lambda: confirmed(rows, source))
        forward = publisher.client.on_message

        def capture(client, data, msg):
            started = time.monotonic()
            forward(client, data, msg)
            callbacks.append(dict(at=started, elapsed=time.monotonic() - started, wire=msg.payload.hex()))

        services.callback(setattr, publisher.client, "on_message", forward)
        publisher.client.on_message = capture

        async def try_both(name, reason):
            # Use different posture-changing inputs while blocked. No effect can hide behind an old posture.
            view = await state()
            before = snapshot(view)
            require((reason in view["sentryCtrlWait"] if reason else view["sentryCtrlWait"] == ""),
                    f"{name}: wrong wait reason {view['sentryCtrlWait']!r}")
            robot, current = before["robot"], before["round"]
            number = 8 if reason else (7 if robot == 6 else 12)
            offset = len(callbacks)
            await asyncio.sleep(.12)  # This fixture also obeys the 10 Hz upper limit.
            sent = peer.publish(COMMAND, bytes((8, number)), qos=1, retain=False)
            await asyncio.to_thread(sent.wait_for_publish, timeout=4)
            require(sent.is_published(), f"{name}: command missing at broker")
            if reason != OFFLINE:
                await wait_for(lambda: len(callbacks) > offset)
                require(callbacks[offset]["wire"] == f"08{number:02x}", f"{name}: wrong callback")
            target = before.copy()
            if not reason:
                target.update(result=dict(command_id=number, result_code=0),
                              demo=dict(posture_id=1 if robot == 6 else 3, is_weakened=False, is_powered=False))
                expected.append((robot, current, f"08{number:02x}1000"))
            middle = snapshot(await state())
            require(middle == target, f"{name}: wrong automatic effect {middle}, expected {target}")
            form = draft(view, 9, 0 if reason else 4294967295)
            reply = await command(ACTION, ok=not reason, **form)
            if reason:
                require(reason in reply.get("error", ""), f"{name}: missing rejection reason {reply}")
            else:
                require(reply.get("outcome") == "submitted", f"{name}: no submission feedback {reply}")
                target["result"] = dict(command_id=9, result_code=4294967295)
                expected.append((robot, current, "080910ffffffff0f"))
                await wait_for(lambda: sum(r["topic"] == RESULT for r in observed) >= len(expected))
            after = snapshot(await state())
            checks.append(dict(name=name, at=time.monotonic(), wait=view["sentryCtrlWait"], expected=reason,
                               before=before, automatic=middle, manual=reply, after=after, results=len(expected)))
            require(after == target, f"{name}: wrong manual effect {after}, expected {target}")
            check_order(observed, expected)
            return after

        async def blocked(name, topic, start):
            # Both messages must actually have arrived with just this PUBACK still withheld.
            await wait_for(lambda: {a["topic"] for a in acks[start:] if not a["dup"]
                                    and (a["held"] or "sent" in a)} == {GAME, STATIC})
            # Allow the *other* PUBACK to reach Paho. An early ready state is always a failure.
            async with asyncio.timeout(3):
                while REASONS[topic] not in (reason := (await state())["sentryCtrlWait"]):
                    require(reason, f"{name}: ready before {topic} PUBACK")
                    await asyncio.sleep(.02)
            return await try_both(name, REASONS[topic])

        async def resume(name, topic, previous, *, submit=True):
            await release(topic)
            ready = await wait_ctrl_ready(state)
            offset = len(observed)
            await wait_for(lambda: any(r["topic"] == GAME for r in observed[offset:]))
            require(snapshot(ready) == previous == snapshot(await state()), f"{name}: queued effect after PUBACK")
            check_order(observed, expected)
            if submit:
                await try_both(name + " ready", "")

        await resume("startup", STATIC, await blocked("startup", STATIC, 0), submit=False)
        for robot, sample, topic in ((6, RED, STATIC), (106, BLUE, GAME), (6, RED, STATIC)):
            held.add(topic)
            await command("set_current_robot", robot_id=robot)
            view = await state()
            require(view["currentRobotId"] == robot, "Wrong selected robot")
            await command("set_sentry_status_sample", sample=sample[0], expected_robot_id=robot,
                          expected_round=view["gameStatus"]["current_round"],
                          expected_generation=view["sentryStatusGeneration"])
            name = f"seat {robot}"
            await resume(name, topic, await blocked(name, topic, len(acks)))
            start = len(rows)
            await wait_for(lambda: sum(r["kind"] == "client-publish" and r["topic"] == STATUS
                                       for r in rows[start:]) >= 2)

        for number, topic in ((2, STATIC), (1, GAME)):
            held.add(topic)
            await command("set_round_config", current_round=number)
            name = f"round {number}"
            previous = await blocked(name, topic, len(acks))
            require(previous["round"] == number and previous["sample"] is None, f"{name}: stale round")
            await resume(name, topic, previous)

        # Return to the same numeric seat or round. A late ACK from the intermediate state cannot unlock it.
        for topic, action, field, away, back in ((STATIC, "set_current_robot", "robot_id", 106, 6),
                                                (GAME, "set_round_config", "current_round", 2, 1)):
            held.add(topic)
            await command(action, **{field: away})
            await blocked(f"{field} away", topic, len(acks))
            boundary = time.monotonic()
            await command(action, **{field: back})
            start = len(acks)
            await release(topic, before=boundary)
            name = f"{field} return"
            await resume(name, topic, await blocked(name, topic, start))

        held.add(STATIC)
        await command("reset_all")
        await resume("reset", STATIC, await blocked("reset", STATIC, len(acks)))

        generation = publisher.connection_generation
        publisher.client.reconnect_delay_set(min_delay=2, max_delay=2)
        await broker._sessions[source][1].writer.close()
        await wait_for(lambda: not publisher.connected)
        start, first = len(rows), len(acks)
        held.add(GAME)
        await try_both("disconnected", OFFLINE)
        await wait_for(lambda: publisher.connected and publisher.connection_generation > generation
                       and confirmed(rows[start:], source))
        await resume("reconnect", GAME, await blocked("reconnect", GAME, first))
        await asyncio.to_thread(publisher.stop)
        check_stopped(publisher)
        await try_both("stopped", OFFLINE)

    ports = [port, urlsplit(url).port]
    for target in ports:
        check_closed(target)
    require(not peer.is_connected(), "Observer did not close")
    require([r["clientId"] for r in rows if r["kind"] == "connect"] == [PEER, source, source],
            "Unexpected connections")
    check_order(observed, expected)
    check_order([r for r in rows if r["kind"] == "client-publish" and r["clientId"] == source], expected)
    require(all(a["clientId"] == source and "sent" in a for a in acks), "Missing or foreign PUBACK")
    gaps = {}
    for topic, period in ((GAME, .2), (STATIC, 1.0)):
        times = [a["at"] for a in acks if a["topic"] == topic and not a["dup"]]
        gaps[topic] = min(b - a for a, b in zip(times, times[1:]))
        require(gaps[topic] >= period * .7, f"Extra {topic} tick: {gaps[topic]}")
    sys.stdout.flush()
    lines = [line for line in (directory / "service.log").read_text(encoding="utf-8").splitlines()
             if line.startswith((ACCEPT, REJECT))]
    active = [c for c in checks if c["expected"] != OFFLINE]
    for check, callback, line in zip(active, callbacks, lines, strict=True):
        reason = check["expected"]
        require((line.startswith(REJECT) and reason in line) if reason else line.startswith(ACCEPT),
                f"Wrong callback feedback for {check['name']}: {line} ({callback})")
    return dict(passed=True, checks=len(checks), results=len(expected), callbacks=len(callbacks),
                blocked=sum(bool(c["expected"]) for c in checks), delayed=sum(a["held"] for a in acks),
                periodicSamples=check_status(rows, source), minIntervals=gaps, stopped=True, closedPorts=ports)


if __name__ == "__main__":
    run_publication_check("AT-008/011/014/050/062/063", "sentry-ctrl-order", exercise)
