"""AT-043/062/063. Trace MapClickCmd through the real simulator and a broker reconnect."""
import asyncio
from contextlib import AsyncExitStack
import json
import sys
from urllib.parse import urlsplit

from amqtt.broker import Broker
import paho.mqtt.client as mqtt

from check_hevc_decode import json_file
from check_mqtt_receive import RecoveryPacketLog, require
from check_robot_module_status import console_service
from simulator_publications import run_publication_check, wait_for
from static_limits import check_closed


TOPIC = "MapClickCmd"
OTHER = ("MapClickInfoNotify", "mapclickcmd", "MapClickInfo")
SENDER = "isolated_map_click_fixture"
ACCEPT = "MQTTPublisher: MapClickCmd 格式通过，"
REJECT = "MQTTPublisher: 拒绝 MapClickCmd，"
IGNORE = "MQTTPublisher: 忽略 MapClickCmd 留存报文"
REPLAY = "0801180330022003"

# §2.2.18, PDF 67–68. Hand-written requests, independent of the generated classes.
RED = ("08001207010700000000001804284330013d0000a03f4500004841",
       dict(is_send_all=0, robot_id=[1, 7, 0, 0, 0, 0, 0], mode=4, ascii=67, type=1, map_x=1.25, map_y=12.5))
BLUE = ("08001207656b0000000000180220033002",
        dict(is_send_all=0, robot_id=[101, 107, 0, 0, 0, 0, 0], mode=2, enemy_id=3, type=2))
ZERO = ("080012070000000000000018002000280030003d000000004500000080",
        dict(is_send_all=0, robot_id=[0] * 7, mode=0, enemy_id=0, ascii=0, type=0, map_x=0.0, map_y=-0.0))
# None means reject the entire payload, even if a later occurrence is valid.
BATCHES = (
    (RED, ("", {}), ZERO, ("1200" + RED[0], None), ("0880808080100801", None), BLUE),
    (BLUE, ("3d0000c07f3d0000803f", None), ("38003d00000000", None), ("12070107", None),
     ("300208014a02120018010802", dict(is_send_all=2, mode=1, type=2)), RED),
)


class Trace(RecoveryPacketLog):
    def _record(self, row, session, packet):
        if row["kind"] in ("client-publish", "broker-publish"):
            if row["topic"] not in (TOPIC, *OTHER):
                return
            row.update(hex=packet.payload.data.hex(), qos=packet.qos, retain=bool(packet.retain_flag))
        super()._record(row, session, packet)


def confirmed(rows, source):
    """Match the subscription and its own grant within one connection."""
    own = [r for r in rows if r["clientId"] == source]
    subscriptions = [r for r in own if r["kind"] == "subscribe"
                     and any(t == TOPIC for t, _ in r["topics"])]
    if not subscriptions:
        return False
    require(len(subscriptions) == 1, "Duplicate MapClickCmd subscription")
    request, = subscriptions
    require([tuple(item) for item in request["topics"]] == [(TOPIC, 0)], "Wrong subscription or QoS")
    require(not any(mqtt.topic_matches_sub(t, other)
                    for r in own if r["kind"] == "subscribe" for t, _ in r["topics"] for other in OTHER),
            "Simulator subscribed to a legacy, wrong-case or downlink topic")
    return any(r["kind"] == "suback" and r["id"] == request["id"]
               and r["at"] >= request["at"] and r["codes"] == [0] for r in own)


def snapshot(state):
    result = dict(robot=state["currentRobotId"], round=state["gameStatus"]["current_round"])
    result.update({key: state[key] for key in ("mapClickInfo", "mapClickGeneration") if key in state})
    return result


async def exercise(directory):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{__name__}.Trace": {}}})
    rows = broker.plugins_manager.get_plugin("Trace").packets
    callbacks, sent, deliveries = [], [], []
    async with AsyncExitStack() as services:
        services.callback(json_file, directory / "broker.json", rows)
        services.callback(json_file, directory / "callbacks.json", callbacks)
        await broker.start()
        services.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        url, _, state, app = await services.enter_async_context(console_service(port, include_app=True))
        receiver = app.fastapi_app.state.simulator.mqtt_publisher
        source = receiver.client_id
        await wait_for(lambda: confirmed(rows, source))
        before = snapshot(await state())
        forward = receiver.client.on_message

        def capture(client, userdata, msg):
            forward(client, userdata, msg)
            callbacks.append(dict(topic=msg.topic, hex=msg.payload.hex(), qos=msg.qos, retain=msg.retain,
                                  generation=receiver.connection_generation))

        services.callback(setattr, receiver.client, "on_message", forward)
        receiver.client.on_message = capture
        sender = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=SENDER, reconnect_on_failure=False)
        await asyncio.to_thread(sender.connect, "127.0.0.1", port)
        services.push_async_callback(asyncio.to_thread, sender.loop_stop)
        services.push_async_callback(asyncio.to_thread, sender.disconnect)
        sender.loop_start()
        await wait_for(sender.is_connected)

        async def publish(topic, wire, qos):
            sent.append((topic, wire, qos))
            result = sender.publish(topic, bytes.fromhex(wire), qos=qos, retain=False)
            await asyncio.to_thread(result.wait_for_publish, timeout=4)
            require(result.is_published(), f"Fixture failed to submit {topic}")
            await wait_for(lambda: sum(r["kind"] == "client-publish" for r in rows) >= len(sent))

        start = 0
        for batch in BATCHES:
            if start:
                # Seed the broker directly so only the next subscription gets
                # this older request with RETAIN set, never as a live publish.
                await broker.retain_message(None, TOPIC, bytes.fromhex(REPLAY), qos=1)
                generation = receiver.connection_generation
                await broker._sessions[source][1].writer.close()
                await wait_for(lambda: receiver.connected and receiver.connection_generation > generation)
                await wait_for(lambda: confirmed(rows[start:], source))
                deliveries.append((REPLAY, IGNORE, receiver.connection_generation))
                await wait_for(lambda: len(callbacks) >= len(deliveries))
                require(snapshot(await state()) == before, "Retained request changed simulator state")
            generation = receiver.connection_generation
            for topic in OTHER:
                await publish(topic, batch[0][0], 1)
            for index, (wire, expected) in enumerate(batch):
                await publish(TOPIC, wire, index % 2)
                deliveries.append((wire, expected, generation))
                await wait_for(lambda: len(callbacks) >= len(deliveries))
                # Leave margin over the 0.5 s interval for this isolated fixture (§1.3.1).
                await asyncio.sleep(.55)
                require(snapshot(await state()) == before, "Request changed the seat, round or marker receipt")
            require(confirmed(rows[start:], source), "Subscription changed during the batch")
            start = len(rows)

    ports = [port, urlsplit(url).port]
    for target in ports:
        check_closed(target)
    require(not sender.is_connected(), "Fixture still connected")
    connects = [r["clientId"] for r in rows if r["kind"] == "connect"]
    require(connects == [source, SENDER, source], f"Unexpected connections: {connects}")
    tx = [r for r in rows if r["kind"] == "client-publish"]
    require(all(r["clientId"] == SENDER and not r["retain"] for r in tx), "Echo or extra marker publication")
    require([(r["topic"], r["hex"], r["qos"]) for r in tx] == sent, "Unexpected upstream bytes or QoS")
    times = [r["at"] for r in tx if r["topic"] == TOPIC]
    interval = min(b - a for a, b in zip(times, times[1:]))
    require(interval >= .5, f"Test source sent too quickly: {interval}")

    rx = [r for r in rows if r["kind"] == "broker-publish"]
    sys.stdout.flush()
    messages = [line for line in (directory / "service.log").read_text(encoding="utf-8").splitlines()
                if line.startswith((ACCEPT, REJECT, IGNORE))]
    for i, ((wire, expected, generation), packet, seen, line) in enumerate(
            zip(deliveries, rx, callbacks, messages, strict=True)):
        require(packet["clientId"] == source and seen["generation"] == generation, f"Wrong receiver at {i}")
        for event in (packet, seen):
            require(event["topic"] == TOPIC and event["hex"] == wire and event["qos"] == 0
                    and event["retain"] == (expected == IGNORE), f"Wrong delivery at {i}: {event}")
        if expected == IGNORE:
            require(line == IGNORE, "Retained request treated as a new click")
        elif expected is None:
            require(line.startswith(REJECT) and line != REJECT, f"No rejection reason at {i}: {line}")
        else:
            require(line == ACCEPT + json.dumps(expected, separators=(",", ":")), f"Wrong fields at {i}: {line}")
    return dict(passed=True, samples=len(times), rejected=sum(line.startswith(REJECT) for line in messages),
                ignoredTopics=len(sent) - len(times), retainedIgnored=messages.count(IGNORE),
                connections=len(BATCHES), minInterval=interval, closedPorts=ports)


if __name__ == "__main__":
    run_publication_check("AT-043/062/063", "map-click-cmd-receive", exercise)
