"""AT-006/029/049/062/063. Real selection requests on an isolated simulator and AMQTT broker."""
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
from check_sentry_ctrl_receive import fingerprint
from simulator.tools.smoke_test import check_stopped
from simulator_publications import run_publication_check, wait_for
from static_limits import check_closed, static_fields


COMMAND = "RobotPerformanceSelectionCommand"
SYNC = "RobotPerformanceSelectionSync"
STATUS = "SentryStatusSync"
RESULT = "SentryCtrlResult"
TABLE = "robotPerformanceSelectionSync"
OTHER = ("robotperformanceselectioncommand", COMMAND + "/3", "RobotPerformanceSelectionCmd")
SENDER = "isolated_selection_fixture"
ACCEPT = f"MQTTPublisher: {COMMAND} 格式通过，"
REJECT = f"MQTTPublisher: 拒绝 {COMMAND}，"
IGNORE = f"MQTTPublisher: 忽略 {COMMAND} 留存报文"
REPLAY = "1801"

# §2.2.23. Hand-written wire and expected present fields. None rejects the entire request.
# Field 4 is an opaque extension, making the last invalid frame exactly 1 MiB + 1.
OVERSIZE = bytes.fromhex("180022fbff3f") + bytes((1 << 20) - 5)
BATCHES = (
    (3, SYNC, (
        ("080210031801", dict(shooter=2, chassis=3, sentry_control=1)),
        ("", {}), ("1800", dict(sentry_control=0)), ("1801", dict(sentry_control=1)),
        ("080010001800", dict(shooter=0, chassis=0, sentry_control=0)),
        ("0801100218", None), ("0a000801", None), ("1881808080101800", None),
        ("18ffffffff0f10ffffffff0f08ffffffff0f", dict(shooter=4294967295, chassis=4294967295,
                                                      sentry_control=4294967295)),
    )),
    (106, STATUS, (
        ("18010801220210021800", dict(shooter=1, sentry_control=0)),
        ("1002", dict(chassis=2)), ("18002202ff", None), ("0801231801", None),
        ("1080808080101001", None), ("18001880", None), (OVERSIZE, None),
        ("080110021800", dict(shooter=1, chassis=2, sentry_control=0)),
    )),
)
# Distinguish the two independently configured periodic reports from every uplink fixture.
SAMPLES = {SYNC: (3, dict(shooter=2), "0802"),
           STATUS: (106, dict(posture_id=3, is_weakened=False, is_powered=True), "080310001801")}


class Trace(RecoveryPacketLog):
    def _record(self, row, session, packet):
        if row["kind"] in ("client-publish", "broker-publish"):
            if row["topic"] not in (COMMAND, *OTHER, SYNC, STATUS, RESULT, "RobotStaticStatus"):
                return
            row.update(wire=fingerprint(packet.payload.data), qos=packet.qos, retain=bool(packet.retain_flag))
            row.pop("hex", None)
        super()._record(row, session, packet)


def confirmed(rows, source):
    own = [r for r in rows if r["clientId"] == source and r["kind"] == "subscribe"]
    found = [r for r in own if any(mqtt.topic_matches_sub(t, COMMAND) for t, _ in r["topics"])]
    if not found:
        return False
    require(len(found) == 1 and list(found[0]["topics"]) == [(COMMAND, 0)], "Wrong selection subscription")
    require(not any(mqtt.topic_matches_sub(t, wrong) for r in own for t, _ in r["topics"]
                    for wrong in (*OTHER, SYNC)), "Subscribed to an alias or the downlink")
    request, = found
    return any(r["clientId"] == source and r["kind"] == "suback" and r["at"] >= request["at"]
               and r["id"] == request["id"] and r["codes"] == [0] for r in rows)


def snapshot(view):
    fields = view[TABLE]
    require(type(fields) is dict and all(type(v) is int for v in fields.values()), "Non-integer selection")
    keys = (TABLE, "currentRobotId", "robotStaticStatus", "performanceSample", "performanceGeneration",
            "sentryStatusSample", "sentryStatusGeneration", "sentryStatusSync", "sentryCtrlGeneration",
            "lastSentryCtrlResult")
    return dict(round=view["gameStatus"]["current_round"], **{key: view[key] for key in keys})


def check_reports(rows, source):
    counts = {SYNC: 0, STATUS: 0}
    identity = None
    for row in rows:
        if row["kind"] == "connect" and row["clientId"] == source:
            identity = None
        if row["kind"] != "client-publish" or row["clientId"] == SENDER:
            continue
        topic = row["topic"]
        require(row["clientId"] == source and topic in (*SAMPLES, "RobotStaticStatus"),
                f"Unexpected response to selection: {row}")
        if topic == "RobotStaticStatus":
            identity = static_fields(row["wire"]).get("robot_id")
        else:
            robot, _, wire = SAMPLES[topic]
            require(identity == robot and row["wire"] == wire and row["qos"] == 0 and not row["retain"],
                    f"Missing fresh identity, wrong sample or immediate echo: {row}")
            counts[topic] += 1
            identity = None
    require(min(counts.values()) >= 2, f"Missing independent reports: {counts}")
    return counts


async def exercise(directory):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{__name__}.Trace": {}}})
    rows = broker.plugins_manager.get_plugin("Trace").packets
    callbacks, states, sent, deliveries = [], [], [], []
    async with AsyncExitStack() as services:
        for name, data in (("broker", rows), ("callbacks", callbacks), ("states", states)):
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
        sender = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=SENDER, reconnect_on_failure=False)
        await asyncio.to_thread(sender.connect, "127.0.0.1", port)
        services.push_async_callback(asyncio.to_thread, sender.loop_stop)
        services.push_async_callback(asyncio.to_thread, sender.disconnect)
        sender.loop_start()
        await wait_for(sender.is_connected)

        async def publish(topic, raw, qos):
            if sent:
                await asyncio.sleep(.12)  # Table 2-1 caps the fixture at 10 Hz.
            data = bytes.fromhex(raw) if isinstance(raw, str) else raw
            sent.append((topic, fingerprint(data), qos))
            receipt = sender.publish(topic, data, qos=qos, retain=False)
            await asyncio.to_thread(receipt.wait_for_publish, timeout=4)
            require(receipt.is_published(), f"Fixture failed to submit {topic}")
            await wait_for(lambda: sum(r["kind"] == "client-publish" and r["clientId"] == SENDER
                                       for r in rows) >= len(sent))

        async def verify(wire, expected, before):
            deliveries.append((wire, expected, receiver.connection_generation))
            await wait_for(lambda: len(callbacks) >= len(deliveries))
            after = snapshot(await state())
            target = before.copy()
            if isinstance(expected, dict):
                target[TABLE] = expected
            states.append(dict(wire=wire, expected=expected, before=before, after=after))
            require(after == target, f"Wrong state after {wire}: {after}, expected {target}")
            return after

        start = 0
        for robot, topic, batch in BATCHES:
            if start:
                # Seed only the next subscription. Live retained publishes can lose their RETAIN flag.
                before = snapshot(await state())
                await broker.retain_message(None, COMMAND, bytes.fromhex(REPLAY), qos=1)
                generation = receiver.connection_generation
                await broker._sessions[source][1].writer.close()
                await wait_for(lambda: receiver.connected and receiver.connection_generation > generation)
                await wait_for(lambda: confirmed(rows[start:], source))
                await verify(REPLAY, IGNORE, before)
            await command("set_current_robot", robot_id=robot)
            view = await state()
            name, key = ("set_performance_sample", "performance") if topic == SYNC else (
                "set_sentry_status_sample", "sentryStatus")
            sample = SAMPLES[topic][1]
            await command(name, sample=sample, expected_robot_id=robot,
                          expected_round=view["gameStatus"]["current_round"],
                          expected_generation=view[key + "Generation"])
            before = snapshot(await state())
            require(before["currentRobotId"] == robot and before[key + "Sample"] == sample, "Wrong sample")
            for other in OTHER:
                await publish(other, "0802", 1)
            require(snapshot(await state()) == before, "Wrong topic changed state")
            for index, (wire, expected) in enumerate(batch):
                await publish(COMMAND, wire, index % 2)
                before = await verify(sent[-1][1], expected, before)
            # Check two real ticks after the recovery packet, not merely an instant of silence.
            offset = len(rows)
            await wait_for(lambda: sum(r["kind"] == "client-publish" and r["topic"] == topic
                                       for r in rows[offset:]) >= 2)
            require(snapshot(await state()) == before, "Delayed change after selection")
            require(confirmed(rows[start:], source), "Subscription changed during the batch")
            start = len(rows)
        await asyncio.to_thread(receiver.stop)
        check_stopped(receiver)
        await publish(COMMAND, "1800", 1)
        require(sender.is_connected() and snapshot(await state()) == before, "Selection changed after stop")

    ports = [port, urlsplit(url).port]
    for target in ports:
        check_closed(target)
    require(not sender.is_connected(), "Fixture still connected")
    connects = [r["clientId"] for r in rows if r["kind"] == "connect"]
    require(connects == [source, SENDER, source], f"Unexpected connections: {connects}")
    tx = [r for r in rows if r["kind"] == "client-publish" and r["clientId"] == SENDER]
    require([(r["topic"], r["wire"], r["qos"]) for r in tx] == sent and not any(r["retain"] for r in tx),
            "Unexpected request bytes, topic, QoS or RETAIN")
    times = [r["at"] for r in tx if r["topic"] == COMMAND]
    interval = min(b - a for a, b in zip(times, times[1:]))
    require(interval >= .1, f"Test source sent too quickly: {interval}")
    rx = [r for r in rows if r["kind"] == "broker-publish" and r["clientId"] == source]
    sys.stdout.flush()
    logs = (directory / "service.log").read_text(encoding="utf-8").splitlines()
    messages = [line for line in logs if line.startswith((ACCEPT, REJECT, IGNORE))]
    for i, ((wire, expected, generation), packet, seen, line) in enumerate(
            zip(deliveries, rx, callbacks, messages, strict=True)):
        require(seen["generation"] == generation, f"Wrong connection at {i}")
        for event in (packet, seen):
            require(event["topic"] == COMMAND and event["wire"] == wire and event["qos"] == 0
                    and event["retain"] == (expected == IGNORE), f"Wrong delivery at {i}: {event}")
        if expected == IGNORE:
            require(line == IGNORE, "Retained request treated as a selection")
        elif expected is None:
            require(line.startswith(REJECT) and line != REJECT, f"No rejection reason at {i}: {line}")
        else:
            require(line == ACCEPT + json.dumps(expected, separators=(",", ":")), f"Wrong fields at {i}: {line}")
    return dict(passed=True, deliveries=len(deliveries), accepted=sum(isinstance(e, dict) for _, e, _ in deliveries),
                rejected=sum(e is None for _, e, _ in deliveries), retainedIgnored=messages.count(IGNORE),
                ignoredTopics=len(sent) - len(times), connections=len(BATCHES), minInterval=interval,
                periodicSamples=check_reports(rows, source), stopped=True, closedPorts=ports)


if __name__ == "__main__":
    run_publication_check("AT-006/029/049/062/063", "performance-command-receive", exercise)
