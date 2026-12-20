"""AT-012/037/038/062/063. A Qt receiver submits isolated samples on its own MQTT connection."""
import argparse
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from functools import partial
import json
import os
from pathlib import Path
import subprocess
import sys
import time
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

from amqtt.broker import Broker
from amqtt.mqtt.protocol.broker_handler import BrokerProtocolHandler
from amqtt.mqtt.suback import SubackPacket

from check_custom_control_receive import FULL, TOPIC
from check_heavy_control_state import GAME, PLAYING
from check_heavy_seat import IDENTITY
from check_hevc_decode import json_file
from check_mqtt_receive import ROOT, RecoveryPacketLog, receive_topics, require
from check_robot_injury import until_packets
from check_robot_module_status import console_service
from simulator_publications import run_publication_check, wait_for
from static_limits import STATIC, check_closed


SEATS = ((1, "heavy"), (101, "heavy"), (3, "infantry"), (1, "unspecified"))
# Communication §2.2.2. Present bytes field 1 including an explicit empty value.
SAMPLES = {"empty": "0a00", "zero": "0a0100", "full": FULL}


class FixtureBroker(Broker):
    async def _broadcast_message(self, session, topic, data, force_qos=None):
        # The console normally publishes one selected seat periodically. Supply
        # independent identity and phase packets without overlapping those ticks.
        if session is None or topic not in (GAME, STATIC):
            await super()._broadcast_message(session, topic, data, force_qos)


class Trace(RecoveryPacketLog):
    def __init__(self, context):
        super().__init__(context)
        self.sessions = []

    def _record(self, row, session, packet):
        if session is not None:
            # AMQTT compares sessions by client ID. Keep actual connection objects.
            if not any(s is session for s in self.sessions):
                self.sessions.append(session)
            row["connection"] = next(i for i, s in enumerate(self.sessions, 1) if s is session)
        if row.get("topic") in (TOPIC, GAME, STATIC):
            row.update(hex=packet.payload.data.hex(), qos=packet.qos, retain=bool(packet.retain_flag))
        super()._record(row, session, packet)


def qt_probe(configuration, executable):
    preset = "local-" + configuration.lower()
    binary = (ROOT / "build" / preset / "bin" / executable).resolve(strict=True)
    presets = json.loads((ROOT / "CMakeUserPresets.json").read_text(encoding="utf-8-sig"))
    paths = next(p["environment"] for p in presets["configurePresets"] if p["name"] == preset)
    env = os.environ.copy()
    env["PATH"] = os.pathsep.join((str(Path(paths["RM27_QT_ROOT"]) / "bin"),
                                   str(Path(paths["RM27_MINGW_ROOT"]) / "bin"), env["PATH"]))
    return binary, env


@asynccontextmanager
async def probe(directory, configuration, port, robot, seat, observations):
    binary, env = qt_probe(configuration, "RM27_HeavyControlMqttCheck.exe")
    commands = directory / f"{seat}-{robot}.commands"
    commands.touch(exist_ok=False)
    with commands.with_suffix(".log").open("wb") as errors:
        process = await asyncio.create_subprocess_exec(
            str(binary), "--port", str(port), "--robot-id", str(robot), "--seat", seat,
            "--commands", str(commands), cwd=ROOT, stdout=asyncio.subprocess.PIPE, stderr=errors,
            env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))

        async def command(name, result="ok"):
            with commands.open("a", encoding="ascii", newline="\n") as stream:
                stream.write(name + "\n")
            line = await asyncio.wait_for(process.stdout.readline(), 8)
            require(line, f"{seat} {robot} exited during {name}, see {errors.name}")
            row = json.loads(line)
            observations.append(dict(robot=robot, seat=seat, reply=row))
            require(row["command"] == name and row["result"] == result, f"{seat} {robot} {name}: {row}")
            return row

        try:
            yield command
            await command("quit")
            require(await asyncio.wait_for(process.wait(), 8) == 0, f"{seat} {robot} did not exit cleanly")
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()


async def exercise_seat(directory, configuration, broker, port, rows, callbacks, observations, robot, seat):
    client = str(robot)
    start = len(rows)
    heavy = seat == "heavy"
    blocked, release = asyncio.Event(), asyncio.Event()
    send_packet = BrokerProtocolHandler._send_packet

    async def hold_ack(handler, packet):
        if isinstance(packet, SubackPacket) and handler.session.client_id == client:
            blocked.set()
            await release.wait()
        await send_packet(handler, packet)

    async def inject(topic, wire):
        offset = len(rows)
        await broker.internal_message_broadcast(topic, bytes.fromhex(wire), qos=0)
        await until_packets(rows, offset, topic, lambda raw: raw == wire, client_id=client)

    async with probe(directory, configuration, port, robot, seat, observations) as command:
        async def observe(state):
            async with asyncio.timeout(5):
                while True:
                    reply = await command("status")
                    if reply["connected"] and reply["state"] == state:
                        return reply
                    await asyncio.sleep(.02)

        async def sample(name, phase, *, allowed=False, connected=True):
            count = len(callbacks)
            reply = await command(name, "submitted" if allowed else "denied")
            require(reply["state"] == phase and reply["connected"] == connected, f"{name}: {reply}")
            if allowed:
                await wait_for(lambda: len(callbacks) > count)
                require(callbacks[count]["hex"] == SAMPLES[name], f"{name} changed in transit")
            await asyncio.sleep(.035)
            require(len(callbacks) == count + int(allowed), f"unexpected callback after {name}: {reply}")

        stopped = "Stopped" if heavy else "SeatDenied"
        await sample("empty", stopped, connected=False)
        with patch.object(BrokerProtocolHandler, "_send_packet", hold_ack):
            try:
                await command("start")
                await wait_for(blocked.is_set)
                await sample("zero", "WaitingForConnection" if heavy else "SeatDenied", connected=False)
            finally:
                release.set()
        await observe("MissingIdentity" if heavy else "SeatDenied")
        if heavy:
            await sample("full", "MissingIdentity")
            await command("arm-status")
        await inject(GAME, PLAYING)
        await inject(STATIC, IDENTITY.get(robot, "20032803"))
        if heavy:
            state_change = await observe("MatchInProgress")
            require("等待本次身份或比赛状态" in state_change.get("duringStateChange", ""),
                    f"expected transport refusal in state observer: {state_change}")
            await sample("empty", "MatchInProgress", allowed=True)
            await inject(STATIC, IDENTITY[102 - robot])
            await observe("MissingIdentity")
            await sample("zero", "MissingIdentity")
            await inject(STATIC, IDENTITY[robot])
            await inject(GAME, "080128034000")
            await observe("Countdown")
            await sample("zero", "Countdown")
            await inject(GAME, PLAYING)
            await observe("MatchInProgress")
            await command("blur")
            await sample("full", "MatchInProgress")
            await command("focus")
            await sample("zero", "MatchInProgress", allowed=True)
            await sample("oversize", "MatchInProgress")
            await sample("full", "MatchInProgress", allowed=True)
        else:
            await sample("full", "SeatDenied")
        await command("stop")
        await sample("full", stopped, connected=False)

    own = [r for r in rows[start:] if r["clientId"] == client]
    require(own and own[0]["kind"] == "connect" and own[0]["cleanSession"], f"{client} missing clean connection")
    require(len({r["connection"] for r in own if r["kind"] != "connect"}) == 1,
            f"{seat} {client} sent and received on different connections")
    requests = [r for r in own if r["kind"] == "subscribe"]
    topics = sorted(tuple(pair) for r in requests for pair in r["topics"])
    require(topics == sorted((t, 1) for t in receive_topics(robot, seat)), f"{seat} subscriptions {topics}")
    acks = sorted((r["id"], r["codes"]) for r in own if r["kind"] == "suback")
    require(acks == sorted((r["id"], [1] * len(r["topics"])) for r in requests), "missing SUBACK")
    sent = [r for r in own if r["kind"] == "client-publish"]
    require([r.get("hex") for r in sent] == (list(SAMPLES.values()) if heavy else []), f"unexpected uplink {sent}")


@asynccontextmanager
async def control_service(directory, broker_type=Broker):
    broker = broker_type({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                            "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                        f"{Trace.__module__}.Trace": {}}})
    rows = broker.plugins_manager.get_plugin("Trace").packets
    callbacks = []
    async with AsyncExitStack() as services:
        for name, data in (("broker", rows), ("callbacks", callbacks)):
            services.callback(json_file, directory / f"{name}.json", data)
        await broker.start()
        services.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        url, command, state, app = await services.enter_async_context(console_service(port, include_app=True))
        receiver = app.fastapi_app.state.simulator.mqtt_publisher
        source = receiver.client_id
        await wait_for(lambda: any(r["kind"] == "subscribe" and r["clientId"] == source
                                   and (TOPIC, 0) in r["topics"] for r in rows))
        sub = next(r for r in rows if r["kind"] == "subscribe" and r["clientId"] == source
                   and (TOPIC, 0) in r["topics"])
        await wait_for(lambda: any(r["kind"] == "suback" and r["clientId"] == source and r["id"] == sub["id"]
                                   and r["codes"] == [0] for r in rows))
        forward = receiver.client.on_message

        def capture(client, userdata, msg):
            at = time.monotonic_ns()
            forward(client, userdata, msg)
            if msg.topic == TOPIC:
                callbacks.append(dict(atNs=at, hex=msg.payload.hex(), qos=msg.qos, retain=msg.retain))

        services.callback(setattr, receiver.client, "on_message", forward)
        receiver.client.on_message = capture
        ports = [port, urlsplit(url).port]
        yield SimpleNamespace(broker=broker, port=port, ports=ports, rows=rows, callbacks=callbacks,
                              source=source, state=state, command=command)
    for target in ports:
        check_closed(target)


async def exercise(directory, *, configuration):
    observations = []
    try:
        async with control_service(directory, FixtureBroker) as link:
            before = await link.state()
            for robot, seat in SEATS:
                await exercise_seat(directory, configuration, link.broker, link.port, link.rows,
                                    link.callbacks, observations, robot, seat)
            after = await link.state()
            for key in ("currentRobotId", "robotStaticStatus", "robotDynamicStatus"):
                require(before[key] == after[key], f"uplink changed {key}")
    finally:
        json_file(directory / "observations.json", observations)

    rows, callbacks, source = link.rows, link.callbacks, link.source
    connects = [r["clientId"] for r in rows if r["kind"] == "connect"]
    require(connects == [source, *(str(r) for r, _ in SEATS)], f"unexpected connection: {connects}")
    sent = [r for r in rows if r["kind"] == "client-publish" and r["clientId"] != source]
    delivered = [r for r in rows if r["kind"] == "broker-publish" and r["topic"] == TOPIC]
    sys.stdout.flush()
    messages = [s for s in (directory / "service.log").read_text(encoding="utf-8").splitlines()
                if s.startswith(("MQTTPublisher: CustomControl ", "MQTTPublisher: 拒绝 CustomControl"))]
    expected = [(str(robot), wire) for robot in IDENTITY for wire in SAMPLES.values()]
    for (client, wire), tx, rx, seen, text in zip(expected, sent, delivered, callbacks, messages, strict=True):
        require(tx["clientId"] == client and tx["topic"] == TOPIC and rx["clientId"] == source, "wrong direction")
        require(all(r["qos"] == 0 and not r["retain"] and r["hex"] == wire for r in (tx, rx, seen)),
                f"invalid QoS, retain or bytes: {tx} {rx} {seen}")
        require(f"格式通过，data 为 {len(bytes.fromhex(wire)) - 2} 字节" in text, f"unexpected receiver: {text}")
    return dict(passed=True, configuration=configuration, qtConnections=len(SEATS), samples=len(sent),
                denied=sum(o["reply"]["result"] == "denied" for o in observations),
                transportRejected=sum("duringStateChange" in o["reply"] for o in observations), closedPorts=link.ports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    run_publication_check("AT-012/037/038/062/063", "heavy-control-mqtt",
                          partial(exercise, **vars(parser.parse_args())))
