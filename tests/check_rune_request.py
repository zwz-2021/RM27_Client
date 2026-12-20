"""AT-048/062/063. Send hand-written requests only to a disposable local referee."""
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
import socket
import threading
from time import monotonic
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

from amqtt.broker import Broker
from amqtt.mqtt.packet import PUBACK
import paho.mqtt.client as mqtt

from check_hevc_decode import json_file
from check_mqtt_receive import RecoveryPacketLog, require
from check_robot_module_status import console_service
from check_rune_publish import FINISHED, IDLE, LARGE, PENDING, SCORE, STARTED, TOPIC
from simulator.protocol.rm27_base_pb2 import GameStatus, RobotStaticStatus
from simulator.tools.smoke_test import check_stopped
from simulator_publications import run_publication_check, wait_for
from static_limits import check_closed


REQUEST = "RuneActivateCommand"
SENDER = "rune_request_fixture"
# §2.2.26. Only the exact start sample belongs to the old manual tool.
START = "0801"
IGNORED = ("", "0800", "0802", "08ffffffff0f", "08", "0880", "0a0101", "088180808010",
           "0881808080808080808002", "08000801", "08010801", "08011001", "088100", "880001")


class RequestTrace(RecoveryPacketLog):
    """Record both MQTT hops and the source's transport acknowledgements."""

    def _record(self, row, session, packet):
        if row["kind"] in ("client-publish", "broker-publish"):
            if row["topic"] not in (REQUEST, TOPIC, "RobotStaticStatus", "GameStatus", "Event"):
                return
            row.update(hex=packet.payload.data.hex(), qos=packet.qos, retain=bool(packet.retain_flag),
                       id=packet.variable_header.packet_id)
        super()._record(row, session, packet)

    async def on_mqtt_packet_sent(self, *, packet, session=None):
        if packet.fixed_header.packet_type == PUBACK:
            self.packets.append(dict(kind="puback", at=monotonic(), clientId=session.client_id,
                                     id=packet.variable_header.packet_id))
        else:
            await super().on_mqtt_packet_sent(packet=packet, session=session)


class HoldCallback:
    """Pause just the Paho thread as it reaches the publication lock for one request."""

    def __init__(self, lock):
        self.lock = lock
        self.receiver = None
        self.waiting = threading.Event()
        self.resume = threading.Event()
        self.resumed = threading.Event()

    def __enter__(self):
        if threading.current_thread() is self.receiver:
            self.waiting.set()
            if not self.resume.wait(6):
                raise TimeoutError("round change stalled while the request waited")
            self.resumed.set()
        return self.lock.__enter__()

    def __exit__(self, *args):
        return self.lock.__exit__(*args)


async def exercise(directory):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{__name__}.RequestTrace": {}}})
    trace = broker.plugins_manager.get_plugin("RequestTrace").packets
    sent, callbacks, checks, received = [], [], [], []

    def rows(kind, topic=None):
        return [r for r in trace if r["kind"] == kind and (not topic or r["topic"] == topic)]

    async with AsyncExitStack() as services:
        for name, data in (("broker", trace), ("sent", sent), ("callbacks", callbacks),
                           ("checks", checks), ("received", received)):
            services.callback(json_file, directory / (name + ".json"), data)
        await broker.start()
        services.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        url, command, state, app = await services.enter_async_context(console_service(port, include_app=True))
        pub = app.fastapi_app.state.simulator.mqtt_publisher
        source = pub.client_id
        forward = pub.client.on_message
        gate = None

        def capture(client, userdata, msg):
            if msg.topic == REQUEST:
                if gate is not None:
                    gate.receiver = threading.current_thread()
                forward(client, userdata, msg)
                callbacks.append(dict(at=monotonic(), hex=msg.payload.hex(), qos=msg.qos, retain=msg.retain,
                                      connection=pub.connection_generation))
            else:
                forward(client, userdata, msg)

        # Paho exposes a property with a setter and no deleter.
        services.callback(setattr, pub.client, "on_message", forward)
        pub.client.on_message = capture
        fixture = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=SENDER, reconnect_on_failure=False)
        fixture.on_message = lambda client, data, msg: received.append(
            dict(topic=msg.topic, hex=msg.payload.hex(), qos=msg.qos, retain=msg.retain))
        await asyncio.to_thread(fixture.connect, "127.0.0.1", port)
        services.push_async_callback(asyncio.to_thread, fixture.loop_stop)
        services.push_async_callback(asyncio.to_thread, fixture.disconnect)
        fixture.loop_start()
        await wait_for(fixture.is_connected)
        rc, mid = fixture.subscribe([(TOPIC, 1), ("Event", 1)])
        require(rc == 0, "observer subscription failed")
        await wait_for(lambda: any(r["clientId"] == SENDER and r["id"] == mid and r["codes"] == [1, 1]
                                   for r in rows("suback")))

        def subscriptions():
            return [s for s in rows("subscribe") if s["clientId"] == source
                    and any(t == REQUEST and q == 0 for t, q in s["topics"])]

        async def ready(connection):
            await wait_for(lambda: pub.connected and pub.connection_generation == connection
                           and len(subscriptions()) == connection)
            sub = subscriptions()[-1]
            await wait_for(lambda: any(r["clientId"] == source and r["id"] == sub["id"]
                                       and r["at"] >= sub["at"] and r["codes"] == [0] for r in rows("suback")))

        async def send(raw=START, qos=1, retain=False, *, delivered=True):
            if sent:
                await asyncio.sleep(max(0, sent[-1]["done"] + .12 - monotonic()))
            before = len(callbacks)
            result = fixture.publish(REQUEST, bytes.fromhex(raw), qos=qos, retain=retain)
            await asyncio.to_thread(result.wait_for_publish, timeout=4)
            require(result.is_published(), "fixture failed to submit")
            sent.append(dict(hex=raw, qos=qos, retain=retain, id=result.mid, done=monotonic()))
            await wait_for(lambda: len(rows("client-publish", REQUEST)) == len(sent))
            if delivered:
                await wait_for(lambda: len(callbacks) > before)
                row = callbacks[before]
                require(row["hex"] == raw and not row["retain"] and row["connection"] == pub.connection_generation,
                        f"unexpected callback: {row}")

        @asynccontextmanager
        async def queued_request():
            nonlocal gate
            count = len(callbacks)
            gate = HoldCallback(pub._status_publish_lock)
            with patch.object(pub, "_status_publish_lock", gate):
                try:
                    await send(delivered=False)
                    await wait_for(gate.waiting.is_set)
                    yield
                finally:
                    gate.resume.set()
                await wait_for(lambda: len(callbacks) > count)
                require(gate.resumed.is_set(), "request timed out waiting for the console")
            gate = None

        async def snapshot():
            view = await state()
            return {key: view[key] for key in ("refereeInfoByTeam", "selectedRuneTeam", "runeScenario")}

        async def expect(label, sample, robot, round_id=1):
            after = monotonic()
            await wait_for(lambda: any(row["at"] >= after for row in rows("client-publish", TOPIC)))
            tick = rows("client-publish", TOPIC)[-1]
            require(tick["hex"] == sample[0], f"{label}: unexpected report {tick}")
            prior = [row for row in trace if row["kind"] == "client-publish" and row["at"] <= tick["at"]]
            identity = next(row for row in reversed(prior) if row["topic"] == "RobotStaticStatus")
            game = next(row for row in reversed(prior) if row["topic"] == "GameStatus")
            require(RobotStaticStatus.FromString(bytes.fromhex(identity["hex"])).robot_id == robot
                    and GameStatus.FromString(bytes.fromhex(game["hex"])).current_round == round_id,
                    f"{label}: stale identity or round")
            checks.append(dict(label=label, at=tick["at"], robot=robot, round=round_id, sample=sample[0],
                               snapshot=await snapshot()))

        await ready(1)
        await command("set_current_robot", robot_id=3)
        await expect("initial", IDLE, 3)
        original = await snapshot()
        for i, raw in enumerate(IGNORED):
            await send(raw, i % 2)
            require(await snapshot() == original, f"noncanonical request changed state: {raw}")
        await expect("ignored requests", IDLE, 3)
        await send(qos=0)
        await expect("red request", STARTED, 3)
        red = (await snapshot())["refereeInfoByTeam"]
        require(red["red"]["last_rune_activation"] == "小能量机关"
                and red["blue"] == original["refereeInfoByTeam"]["blue"], "incorrect red sample")
        await command("set_current_robot", robot_id=103)
        await expect("blue while red selected", IDLE, 103)
        await send()
        await expect("blue request", STARTED, 103)
        blue = (await snapshot())["refereeInfoByTeam"]
        require(blue["blue"] == red["red"] == blue["red"] and not rows("client-publish", "Event"),
                "request changed the other team or generated an event")

        # Only a deliberate console finish may emit events. Refuse the second
        # submission once so an incoming request could destroy a real retry.
        retry = dict(team="blue", rune_type=2, activated_arms=10, average_rings="9.6", expected_round=1)
        await command("activate_rune", team="blue", rune_type=2, expected_round=1)
        publish = pub.client.publish

        def refuse(topic, payload=None, *args, **kwargs):
            if topic == "Event" and payload == bytes.fromhex(LARGE[0]):
                return SimpleNamespace(rc=mqtt.MQTT_ERR_QUEUE_SIZE)
            return publish(topic, payload, *args, **kwargs)

        with patch.object(pub.client, "publish", refuse):
            result = await command("finish_activate_rune", ok=False, **retry)
        pending = await snapshot()
        require("10,9.6" in result["error"] and pending["refereeInfoByTeam"]["blue"]["result_pending"],
                "fixture did not enter retry")
        await send()
        await expect("retry protected", PENDING, 103)
        require(await snapshot() == pending and [e["hex"] for e in rows("client-publish", "Event")] == [SCORE[0]],
                "pending score changed or duplicated")
        async with queued_request():
            reply = await command("finish_activate_rune", **retry)
        require(reply["submitted_events"] == [4], "retry sent more than activation")
        await expect("retry won over queued request", FINISHED, 103)

        async def scenario(action):
            token = (await snapshot())["runeScenario"]["generation"]
            await command("rune_scenario", action=action, expected_round=1, expected_generation=token)

        manual = await snapshot()
        await scenario("begin")
        await command("set_base_game_status", stage_elapsed_sec=2, is_paused=True)
        active = await snapshot()
        await send()
        await expect("scenario protected", IDLE, 103)
        require(active["runeScenario"]["active"] and await snapshot() == active, "request spent an opportunity")
        await scenario("end")
        require((await snapshot())["refereeInfoByTeam"] == manual["refereeInfoByTeam"], "hidden manual edit")
        await expect("manual restored", FINISHED, 103)

        # The real callback has read the old context. Switch rounds while it waits.
        async with queued_request():
            await command("set_round_config", current_round=2)
        await expect("request from prior round", IDLE, 103, 2)
        require((await snapshot())["refereeInfoByTeam"] == original["refereeInfoByTeam"], "old request applied")

        pub.client.socket().shutdown(socket.SHUT_RDWR)
        await wait_for(lambda: not pub.connected)
        await ready(2)
        await expect("reconnected", IDLE, 103, 2)
        await send()
        await expect("fresh after reconnect", STARTED, 103, 2)

        # A stored PUBLISH is marked retained on replay. A live subscriber
        # cannot infer the sender's retain flag from its forwarded message.
        await asyncio.to_thread(pub.stop)
        check_stopped(pub)
        await command("set_round_config", current_round=3)
        await command("set_current_robot", robot_id=3)
        count = len(callbacks)
        await send(retain=True, delivered=False)
        require(await asyncio.to_thread(pub.start), "restart failed")
        await ready(3)
        await wait_for(lambda: len(callbacks) > count)
        require(callbacks[-1]["retain"] and callbacks[-1]["hex"] == START, "no retained replay")
        await expect("retained replay", IDLE, 3, 3)
        await send(qos=0)
        await expect("new request after replay", STARTED, 3, 3)
        await asyncio.to_thread(pub.stop)
        check_stopped(pub)
        await wait_for(lambda: len(received) == len(rows("client-publish", TOPIC)) + 2)

    for target in (port, urlsplit(url).port):
        check_closed(target)
    require(not fixture.is_connected(), "fixture still connected")
    uplink = rows("client-publish", REQUEST)
    require(len(sent) == len(uplink) == len(callbacks), "missing or duplicated request")
    for request, packet in zip(sent, uplink, strict=True):
        require(packet["clientId"] == SENDER and all(packet[k] == request[k] for k in ("hex", "qos", "retain")),
                f"wrong source request: {packet}")
        if request["qos"]:
            require(request["id"] == packet["id"], "wrong packet ID")
    require([r["id"] for r in rows("puback") if r["clientId"] == SENDER] ==
            [r["id"] for r in sent if r["qos"]], "missing or duplicate PUBACK")
    gaps = [b["at"] - a["at"] for a, b in zip(uplink, uplink[1:])]
    require(min(gaps) >= .1, "test fixture exceeded 10 Hz")
    for packet, callback in zip(rows("broker-publish", REQUEST), callbacks, strict=True):
        require(packet["clientId"] == source and all(packet[k] == callback[k] for k in ("hex", "qos", "retain")),
                f"broker and callback disagree: {packet}, {callback}")
    events = rows("client-publish", "Event")
    require([e["hex"] for e in events] == [SCORE[0], LARGE[0]], "unexpected event")
    outputs = [r for r in rows("client-publish") if r["topic"] in (TOPIC, "Event")]
    forwarded = [r for r in rows("broker-publish") if r["topic"] in (TOPIC, "Event")]
    for packet, delivery, message in zip(outputs, forwarded, received, strict=True):
        # AMQTT may use the requested subscription QoS on the second hop.
        require(packet["clientId"] == source and packet["qos"] == 0 and not packet["retain"]
                and all(packet[k] == message[k] for k in ("topic", "hex", "retain")), "wrong publication")
        require(delivery["clientId"] == SENDER and message["qos"] in (0, 1)
                and all(delivery[k] == message[k] for k in message), "observer disagrees with broker")
    # One report at most per 1 Hz identity tick, including transitions.
    fresh = False
    for row in trace:
        if row["clientId"] != source:
            continue
        if row["kind"] == "connect":
            fresh = False
        if row["kind"] == "client-publish":
            if row["topic"] == "RobotStaticStatus":
                fresh = True
            elif row["topic"] == TOPIC:
                require(fresh, "out-of-cycle report")
                fresh = False
    return dict(passed=True, requests=len(sent), ignored=len(IGNORED), callbacks=len(callbacks),
                qos1Acks=sum(r["qos"] for r in sent), callbackQoS=sorted({r["qos"] for r in callbacks}),
                replay=sum(r["retain"] for r in callbacks), minInterval=round(min(gaps), 4),
                observerQoS=sorted({r["qos"] for r in received}),
                reports=len(outputs) - len(events), manualEvents=len(events), checkpoints=len(checks),
                connections=len(subscriptions()), closedPorts=[port, urlsplit(url).port])


if __name__ == "__main__":
    run_publication_check("AT-048", "rune-request", exercise)
