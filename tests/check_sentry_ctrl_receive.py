"""AT-006/050/062/063. Real simulator ingress, isolated MQTT sender and result observer."""
import asyncio
from contextlib import AsyncExitStack
import hashlib
import sys
from urllib.parse import urlsplit

from amqtt.broker import Broker
import paho.mqtt.client as mqtt

from check_hevc_decode import json_file
from check_mqtt_receive import RecoveryPacketLog, require
from check_robot_module_status import console_service
from check_sentry_status_publish import BLUE, COMMAND, RED, RESULT, TOPIC as STATUS, wait_ctrl_ready
from simulator.protocol.rm27_base_pb2 import GameStatus
from simulator.tools.smoke_test import check_stopped
from simulator_publications import run_publication_check, wait_for
from static_limits import check_closed, static_fields


SENDER = "isolated_sentry_ctrl_fixture"
OTHER = ("sentryctrlcommand", "SentryCtrlCommand/6", "SentryCtrlCmd")
ACCEPT = "MQTTPublisher: SentryCtrlCommand command_id="
REJECT = "MQTTPublisher: 拒绝 SentryCtrlCommand，"
IGNORE = "MQTTPublisher: 忽略 SentryCtrlCommand 留存报文"
REPLAY = "080a"

# §2.2.31. Hand-written requests. None means no demo effect and no result.
# A well-formed unknown length-delimited extension puts this packet 1 byte over 1 MiB.
OVERSIZE = bytes.fromhex("08071afbff3f") + bytes((1 << 20) - 5)
BATCHES = (
    (6, RED, (("0801", 1), ("0803", 3), ("0804", 4), ("0805", 5), ("0806", 6),
              ("0807", 7), ("0808", 8), ("", None), ("1007", None), ("0800", None),
              ("0802", None), ("080d", None), ("08ffffffff0f", None), ("08070800", None),
              ("08070809", 9))),
    (106, BLUE, (("080a", 10), ("080b", 11), ("080c", 12), ("0a000807", None),
                 ("088780808010", None), ("0887808080100807", None), ("08070880", None),
                 ("0807120200", None), (OVERSIZE, None), ("0800120208000807", 7))),
)


def fingerprint(payload):
    if len(payload) > 1024:
        return f"{len(payload)}:{hashlib.sha256(payload).hexdigest()}"
    return payload.hex()


class Trace(RecoveryPacketLog):
    def _record(self, row, session, packet):
        if row["kind"] in ("client-publish", "broker-publish"):
            if row["topic"] not in (COMMAND, RESULT, STATUS, "GameStatus", "RobotStaticStatus", *OTHER):
                return
            row.update(wire=fingerprint(packet.payload.data), qos=packet.qos, retain=bool(packet.retain_flag))
            row.pop("hex", None)
        super()._record(row, session, packet)


def confirmed(rows, source):
    own = [r for r in rows if r["clientId"] == source]
    subscriptions = [r for r in own if r["kind"] == "subscribe"
                     and any(mqtt.topic_matches_sub(t, COMMAND) for t, _ in r["topics"])]
    if not subscriptions:
        return False
    require(len(subscriptions) == 1 and list(subscriptions[0]["topics"]) == [(COMMAND, 0)],
            "Expected one exact SentryCtrlCommand subscription with QoS 0")
    require(not any(mqtt.topic_matches_sub(t, other)
                    for r in own if r["kind"] == "subscribe" for t, _ in r["topics"] for other in OTHER),
            "Unexpected subscription to a wrong topic")
    request, = subscriptions
    return any(r["kind"] == "suback" and r["id"] == request["id"]
               and r["at"] >= request["at"] and r["codes"] == [0] for r in own)


def snapshot(view):
    return dict(robot=view["currentRobotId"], round=view["gameStatus"]["current_round"],
                sample=view["sentryStatusSample"], generation=view["sentryStatusGeneration"],
                demo=view["sentryStatusSync"], result=view["lastSentryCtrlResult"])


def check_result_order(rows, source, inputs):
    """Compare each result's preceding wire context to the seat that submitted it."""
    identity = round_id = None
    actual = []
    for row in rows:
        if row["clientId"] != source:
            continue
        if row["kind"] == "connect":
            identity = round_id = None
        elif row["kind"] == "client-publish":
            if row["topic"] == "RobotStaticStatus":
                identity = static_fields(row["wire"]).get("robot_id")
            elif row["topic"] == "GameStatus":
                game = GameStatus.FromString(bytes.fromhex(row["wire"]))
                round_id = game.current_round if game.HasField("current_round") else None
            elif row["topic"] == RESULT:
                actual.append((identity, round_id))
    expected = [(view["robot"], view["round"]) for view in inputs]
    require(actual == expected, f"Wrong context before results: {actual}, expected {expected}")


def check_status(rows, source):
    samples = {6: RED[1], 106: BLUE[1]}
    identity = None
    counts = {6: 0, 106: 0}
    for row in rows:
        if row["kind"] != "client-publish":
            continue
        if row["topic"] == "RobotStaticStatus":
            require(row["clientId"] == source, "Foreign identity")
            identity = static_fields(row["wire"]).get("robot_id")
        elif row["topic"] == STATUS:
            require(row["clientId"] == source and row["qos"] == 0 and not row["retain"]
                    and row["wire"] == samples.get(identity), f"Unexpected status or extra echo: {row}")
            counts[identity] += 1
            identity = None  # Each status needs a fresh periodic identity.
    require(min(counts.values()) >= 2, f"Missing periodic sample: {counts}")
    return counts


async def exercise(directory):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{__name__}.Trace": {}}})
    rows = broker.plugins_manager.get_plugin("Trace").packets
    callbacks, sent, deliveries, observed, replies, grants, states = [], [], [], [], [], [], []
    async with AsyncExitStack() as services:
        for name, data in (("broker", rows), ("callbacks", callbacks), ("subscriber", observed), ("states", states)):
            services.callback(json_file, directory / f"{name}.json", data)
        await broker.start()
        services.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        url, command, state, app = await services.enter_async_context(console_service(port, include_app=True))
        receiver = app.fastapi_app.state.simulator.mqtt_publisher
        source = receiver.client_id
        await wait_for(lambda: confirmed(rows, source))
        forward = receiver.client.on_message

        def capture(client, userdata, msg):
            forward(client, userdata, msg)
            callbacks.append(dict(topic=msg.topic, wire=fingerprint(msg.payload), qos=msg.qos,
                                  retain=msg.retain, generation=receiver.connection_generation))

        services.callback(setattr, receiver.client, "on_message", forward)
        receiver.client.on_message = capture
        peer = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=SENDER, reconnect_on_failure=False)
        peer.on_subscribe = lambda client, data, mid, codes, props: grants.extend(code.value for code in codes)
        peer.on_message = lambda client, data, msg: observed.append(
            dict(topic=msg.topic, wire=msg.payload.hex(), qos=msg.qos, retain=msg.retain))
        await asyncio.to_thread(peer.connect, "127.0.0.1", port)
        services.push_async_callback(asyncio.to_thread, peer.loop_stop)
        services.push_async_callback(asyncio.to_thread, peer.disconnect)
        peer.loop_start()
        await wait_for(peer.is_connected)
        require(peer.subscribe(RESULT, qos=0)[0] == mqtt.MQTT_ERR_SUCCESS, "Result subscription failed")
        await wait_for(lambda: grants == [0])

        def submitted():
            return [r for r in rows if r["kind"] == "client-publish" and r["clientId"] == SENDER]

        async def publish(topic, wire, qos=1):
            if sent:
                await asyncio.sleep(.12)  # Keep the fixture below 10 Hz, including malformed requests.
            payload = bytes.fromhex(wire) if isinstance(wire, str) else wire
            sent.append((topic, fingerprint(payload), qos))
            receipt = peer.publish(topic, payload, qos=qos, retain=False)
            await asyncio.to_thread(receipt.wait_for_publish, timeout=4)
            require(receipt.is_published(), f"Fixture failed to submit {topic}")
            await wait_for(lambda: len(submitted()) >= len(sent))

        async def verify(wire, expected, before):
            deliveries.append((wire, expected, receiver.connection_generation))
            await wait_for(lambda: len(callbacks) >= len(deliveries))
            target = before.copy()
            if isinstance(expected, int):
                target["result"] = dict(command_id=expected, result_code=0)
                if expected >= 7:
                    target["demo"] = dict(posture_id=1 + (expected - 7) % 3, is_weakened=False, is_powered=False)
                # §2.2.32 requires an explicit field 2 to express a successful demo.
                replies.append(f"08{expected:02x}1000")
                await wait_for(lambda: len(observed) >= len(replies))
            after = snapshot(await state())
            states.append(dict(wire=wire, expected=expected, before=before, after=after, received=len(observed)))
            require(after == target, f"Unexpected state for {wire}: {after}, expected {target}")
            require([r["wire"] for r in observed] == replies, f"Unexpected results after {wire}: {observed}")

        start = 0
        for robot, sample, batch in BATCHES:
            if start:
                # Seed directly so RETAIN is set only on the next subscription, never a live publish.
                before = snapshot(await state())
                await broker.retain_message(None, COMMAND, bytes.fromhex(REPLAY), qos=1)
                generation = receiver.connection_generation
                await broker._sessions[source][1].writer.close()
                await wait_for(lambda: receiver.connected and receiver.connection_generation > generation)
                await wait_for(lambda: confirmed(rows[start:], source))
                await verify(REPLAY, IGNORE, before)
            await command("set_current_robot", robot_id=robot)
            view = await state()
            await command("set_sentry_status_sample", sample=sample[0], expected_robot_id=robot,
                          expected_round=view["gameStatus"]["current_round"],
                          expected_generation=view["sentryStatusGeneration"])
            before = snapshot(await wait_ctrl_ready(state))
            require(before["robot"] == robot and before["sample"] == sample[0], "Wrong fixture seat or sample")
            for topic in OTHER:
                await publish(topic, "0808")
            require(snapshot(await state()) == before, "Wrong topic changed state")
            for index, (wire, expected) in enumerate(batch):
                before = snapshot(await state())
                await publish(COMMAND, wire, index % 2)
                await verify(sent[-1][1], expected, before)
            # A valid command at the end of each batch fences the result stream.
            # Wait for actual periodic traffic as a further check against late replies.
            offset = len(rows)
            await wait_for(lambda: sum(r["kind"] == "client-publish" and r["topic"] == STATUS
                                       for r in rows[offset:]) >= 2)
            require(confirmed(rows[start:], source), "Subscription changed during batch")
            start = len(rows)
        before = snapshot(await state())
        await asyncio.to_thread(receiver.stop)
        check_stopped(receiver)
        await publish(COMMAND, "0809")
        require(snapshot(await state()) == before and peer.is_connected(), "Unexpected state after stop")

    ports = [port, urlsplit(url).port]
    for target in ports:
        check_closed(target)
    require(not peer.is_connected(), "Fixture still connected")
    connects = [r["clientId"] for r in rows if r["kind"] == "connect"]
    require(connects == [source, SENDER, source], f"Unexpected connections: {connects}")
    tx = [r for r in rows if r["kind"] == "client-publish" and r["topic"] in (COMMAND, *OTHER)]
    require(all(r["clientId"] == SENDER and not r["retain"] for r in tx), "Unexpected command source or RETAIN")
    require([(r["topic"], r["wire"], r["qos"]) for r in tx] == sent, "Unexpected upstream bytes or QoS")
    times = [r["at"] for r in tx if r["topic"] == COMMAND]
    interval = min(b - a for a, b in zip(times, times[1:]))
    require(interval >= .1, f"Test source sent too quickly: {interval}")
    results = [r for r in rows if r["kind"] == "client-publish" and r["topic"] == RESULT]
    require(all(r["clientId"] == source and not r["retain"] and r["qos"] == 0 for r in results)
            and [r["wire"] for r in results] == replies, f"Wrong simulator results: {results}")
    require(observed == [dict(topic=RESULT, wire=w, qos=0, retain=False) for w in replies],
            f"Wrong result deliveries: {observed}")
    check_result_order(rows, source, (s["before"] for s in states if isinstance(s["expected"], int)))
    rx = [r for r in rows if r["kind"] == "broker-publish" and r["clientId"] == source]
    sys.stdout.flush()
    messages = [line for line in (directory / "service.log").read_text(encoding="utf-8").splitlines()
                if line.startswith((ACCEPT, REJECT, IGNORE))]
    for i, ((wire, expected, generation), packet, seen, line) in enumerate(
            zip(deliveries, rx, callbacks, messages, strict=True)):
        require(seen["generation"] == generation, f"Wrong connection at {i}")
        for event in (packet, seen):
            require(event["topic"] == COMMAND and event["wire"] == wire and event["qos"] == 0
                    and event["retain"] == (expected == IGNORE), f"Wrong delivery at {i}: {event}")
        if expected == IGNORE:
            require(line == IGNORE, "Retained request executed")
        elif expected is None:
            require(line.startswith(REJECT) and line != REJECT, f"No rejection reason at {i}: {line}")
        else:
            require(line.startswith(f"{ACCEPT}{expected} name="), f"Wrong command at {i}: {line}")
    return dict(passed=True, deliveries=len(deliveries), legacyResults=len(replies),
                rejected=sum(line.startswith(REJECT) for line in messages), retainedIgnored=messages.count(IGNORE),
                ignoredTopics=len(sent) - len(times), minInterval=interval, connections=len(BATCHES),
                periodicSamples=check_status(rows, source), stopped=True, closedPorts=ports)


if __name__ == "__main__":
    run_publication_check("AT-006/050/062/063", "sentry-ctrl-receive", exercise)
