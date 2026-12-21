"""AT-006/051/062/063. Isolated DartCommand delivery, state and no-feedback checks."""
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


COMMAND = "DartCommand"
SYNC = "DartSelectTargetStatusSync"
OTHER = ("dartcommand", COMMAND + "/6", "DartCmd")
SENDER = "isolated_dart_fixture"
ACCEPT = "DartCommand 格式通过，"
REJECT = "MQTTPublisher: 拒绝 DartCommand，"
IGNORE = "MQTTPublisher: 忽略 DartCommand 留存报文"
REPLAY = "080510001801"

# §§2.2.29–30. Literal request bytes and present fields. None means reject the entire packet.
# The extension is valid at both lengths. Only the second packet exceeds the local 1 MiB cap.
LIMIT = bytes.fromhex("100022faff3f") + bytes((1 << 20) - 6)
OVERSIZE = bytes.fromhex("100022fbff3f") + bytes((1 << 20) - 5)
BATCHES = (
    (6, "red", 3, 2, (
        ("", {}), ("080010001800", dict(target_id=0, open=False, launch_confirm=False)),
        ("1801", dict(launch_confirm=True)), ("08011001", dict(target_id=1, open=True)),
        ("1002", None), ("10021001", None), ("1802", None), ("18021800", None),
        ("180108021000", dict(target_id=2, open=False, launch_confirm=True)),
        ("0a000801", None), ("080218", None), (LIMIT, dict(open=False)), (OVERSIZE, None),
        (REPLAY, dict(target_id=5, open=False, launch_confirm=True)),
    )),
    (106, "blue", 5, 0, (
        ("0803", dict(target_id=3)), ("1001", dict(open=True)),
        ("08041000100118011800", dict(target_id=4, open=True, launch_confirm=False)),
        ("0880808080100801", None), ("12001001", None), ("1a001801", None),
        ("08042202ffff18", None), ("0804231801", None),
        ("08ffffffff0f22021002", dict(target_id=4294967295)), ("1800", dict(launch_confirm=False)),
    )),
)


class Trace(RecoveryPacketLog):
    def _record(self, row, session, packet):
        if row["kind"] in ("client-publish", "broker-publish"):
            if row["topic"] not in (COMMAND, *OTHER, SYNC, "Event", "RobotStaticStatus"):
                return
            row.update(wire=fingerprint(packet.payload.data), qos=packet.qos, retain=bool(packet.retain_flag))
            row.pop("hex", None)
        super()._record(row, session, packet)


def confirmed(rows, source):
    own = [r for r in rows if r["clientId"] == source and r["kind"] == "subscribe"]
    found = [r for r in own if any(mqtt.topic_matches_sub(t, COMMAND) for t, _ in r["topics"])]
    if not found:
        return False
    require(len(found) == 1 and list(found[0]["topics"]) == [(COMMAND, 0)], "Wrong DartCommand subscription")
    require(not any(mqtt.topic_matches_sub(t, other) for r in own for t, _ in r["topics"]
                    for other in (*OTHER, SYNC)), "Simulator subscribed to an alias or downlink")
    request, = found
    return any(r["clientId"] == source and r["kind"] == "suback" and r["at"] >= request["at"]
               and r["id"] == request["id"] and r["codes"] == [0] for r in rows)


def snapshot(view):
    keys = ("currentRobotId", "selectedDartTeam", "dartStatus", "dartStatusByTeam", "lastEventCommand")
    return dict(round=view["gameStatus"]["current_round"], **{key: view[key] for key in keys})


def records(view):
    return [row["message"] for row in view["logs"]
            if row["source"] == "MQTT" and row["message"].startswith(ACCEPT)]


async def exercise(directory):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{__name__}.Trace": {}}})
    rows = broker.plugins_manager.get_plugin("Trace").packets
    callbacks, sent, states, accepted = [], [], [], []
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
            generation = receiver.connection_generation
            forward(client, userdata, msg)
            callbacks.append(dict(topic=msg.topic, wire=fingerprint(msg.payload), qos=msg.qos,
                                  retain=msg.retain, generation=generation))

        services.callback(setattr, receiver.client, "on_message", forward)
        receiver.client.on_message = capture
        sender = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=SENDER, reconnect_on_failure=False)
        await asyncio.to_thread(sender.connect, "127.0.0.1", port)
        services.push_async_callback(asyncio.to_thread, sender.loop_stop)
        services.push_async_callback(asyncio.to_thread, sender.disconnect)
        sender.loop_start()
        await wait_for(sender.is_connected)

        async def publish(topic, wire, qos):
            if sent:
                await asyncio.sleep(.12)  # Table 2-1 caps this independent fixture at 10 Hz.
            data = bytes.fromhex(wire) if isinstance(wire, str) else wire
            sent.append((topic, fingerprint(data), qos))
            receipt = sender.publish(topic, data, qos=qos, retain=False)
            await asyncio.to_thread(receipt.wait_for_publish, timeout=4)
            require(receipt.is_published(), f"Fixture failed to submit {topic}")
            await wait_for(lambda: sum(r["kind"] == "client-publish" and r["clientId"] == SENDER
                                       for r in rows) >= len(sent))

        async def unchanged(before, label):
            view = await state()
            after = snapshot(view)
            require(after == before, f"{label} changed the demo or event: {before} -> {after}")
            require(records(view) == accepted, f"{label} caused unexpected HTTP log entries: {records(view)}")
            return after, records(view)

        async def verify(before, wire, expected):
            generation = receiver.connection_generation
            await wait_for(lambda: len(callbacks) > len(states))
            if isinstance(expected, dict):
                accepted.append(ACCEPT + json.dumps(expected, separators=(",", ":")))
            after, entries = await unchanged(before, wire)
            states.append(dict(wire=wire, expected=expected, generation=generation, before=before, after=after,
                               httpRecords=len(entries), message=entries[-1] if isinstance(expected, dict) else None))

        start = 0
        for robot, team, target, gate, batch in BATCHES:
            if start:
                # Seed only the next subscription. A live retained publication can lose its flag.
                before = snapshot(await state())
                await broker.retain_message(None, COMMAND, bytes.fromhex(REPLAY), qos=1)
                generation = receiver.connection_generation
                await broker._sessions[source][1].writer.close()
                await wait_for(lambda: receiver.connected and receiver.connection_generation > generation)
                await wait_for(lambda: confirmed(rows[start:], source))
                await verify(before, REPLAY, IGNORE)
            await command("set_current_robot", robot_id=robot)
            await command("set_dart_gate_status", team=team, target_id=target, open_state=gate)
            before = snapshot(await state())
            require(before["currentRobotId"] == robot and before["selectedDartTeam"] == team
                    and before["dartStatus"] == before["dartStatusByTeam"][team] == dict(target_id=target, open=gate),
                    f"Wrong manual fixture: {before}")
            for topic in OTHER:
                await publish(topic, "1001", 1)
            await unchanged(before, "Alias")
            for index, (wire, expected) in enumerate(batch):
                await publish(COMMAND, wire, index % 2)
                await verify(before, sent[-1][1], expected)

            # Observe two real identity ticks after recovery to catch delayed side effects.
            offset = len(rows)
            await wait_for(lambda: sum(r["kind"] == "client-publish" and r["clientId"] == source
                                       and r["topic"] == "RobotStaticStatus"
                                       and static_fields(r["wire"]).get("robot_id") == robot
                                       for r in rows[offset:]) >= 2)
            await unchanged(before, "Periodic tick")
            require(confirmed(rows[start:], source), "Subscription changed during the batch")
            start = len(rows)
        await asyncio.to_thread(receiver.stop)
        check_stopped(receiver)
        await publish(COMMAND, "1801", 1)
        await unchanged(before, "Stopped receiver")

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
    responses = [r for r in rows if r["kind"] == "client-publish" and r["clientId"] != SENDER
                 and r["topic"] != "RobotStaticStatus"]
    require(not responses, f"Unexpected command echo, status or event: {responses}")
    rx = [r for r in rows if r["kind"] == "broker-publish" and r["clientId"] == source]
    for i, (check, packet, seen) in enumerate(zip(states, rx, callbacks, strict=True)):
        require(seen["generation"] == check["generation"], f"Wrong connection at {i}")
        for event in (packet, seen):
            require(event["topic"] == COMMAND and event["wire"] == check["wire"] and event["qos"] == 0
                    and event["retain"] == (check["expected"] == IGNORE), f"Wrong delivery at {i}: {event}")

    sys.stdout.flush()
    logs = (directory / "service.log").read_text(encoding="utf-8").splitlines()
    messages = [line for line in logs if line.startswith((REJECT, IGNORE)) or "[MQTT] [INFO] " + ACCEPT in line]
    for check, line in zip(states, messages, strict=True):
        if check["expected"] == IGNORE:
            require(line == IGNORE, f"Retained replay was not ignored: {line}")
        elif check["expected"] is None:
            require(line.startswith(REJECT) and line != REJECT, f"Missing rejection reason: {line}")
        else:
            require(line.endswith(check["message"]), f"Service log differs from HTTP: {line}")
    return dict(passed=True, deliveries=len(rx), accepted=len(accepted),
                rejected=sum(c["expected"] is None for c in states), retainedIgnored=messages.count(IGNORE),
                ignoredTopics=len(sent) - len(times), connections=len(BATCHES), minInterval=interval,
                replies=len(responses), stopped=True, closedPorts=ports)


if __name__ == "__main__":
    run_publication_check("AT-006/051/062/063", "dart-command-receive", exercise)
