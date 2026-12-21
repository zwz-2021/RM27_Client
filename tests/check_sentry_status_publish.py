"""AT-049/062/063. Real control console, isolated broker ingress and independent subscriber."""
import argparse
import asyncio
from pathlib import Path
import socket
import subprocess
from urllib.parse import urlsplit

import paho.mqtt.client as mqtt

from check_hevc_decode import json_file
from check_mqtt_receive import require
from simulator.protocol.rm27_base_pb2 import GameStatus
from simulator.tools.smoke_test import check_stopped
from simulator_publications import publication_console, run_publication_check, wait_for
from static_limits import check_closed, static_fields


TOPIC = "SentryStatusSync"
COMMAND = "SentryCtrlCommand"
RESULT = "SentryCtrlResult"
OBSERVER = "sentry_status_fixture"
# §2.2.28. Hand-written status bytes, independent of the simulator's encoder.
RED = (dict(posture_id=3, is_weakened=False, is_powered=True), "080310001801")
BLUE = (dict(posture_id=4294967295, is_weakened=True, is_powered=True), "08ffffffff0f10011801")
ZERO = (dict(posture_id=0, is_weakened=False), "08001000")
EMPTY = ({}, "")


async def wait_ctrl_ready(state):
    """Wait for the console's current round and identity receipts before a valid demo."""
    async with asyncio.timeout(8):
        while True:
            view = await state()
            reason = view["sentryCtrlWait"]
            require(isinstance(reason, str), f"Invalid sentry wait reason: {reason!r}")
            if reason == "":
                require(view["mqttConnected"], "Console allowed a demo while disconnected")
                return view
            await asyncio.sleep(.05)


def check_cpp(executable, packets):
    values = {RED[1]: "3,0,1", BLUE[1]: "4294967295,1,1", ZERO[1]: "0,0,-", EMPTY[1]: "-,-,-"}
    args = [row["hex"] or "-" for row in packets]
    for option in ("--decode", "--roundtrip"):
        decoded = subprocess.check_output([str(executable), option, *args], text=True, timeout=30).splitlines()
        expected = args if option == "--roundtrip" else [values[row["hex"]] for row in packets]
        require(decoded == expected, f"{option} mismatch: {decoded}")


async def verify(directory, executable):
    checks, expected, deliveries = [], [], []
    other = {topic: [] for topic in ("GameStatus", "RobotStaticStatus", COMMAND, RESULT)}
    async with publication_console(directory, checks, TOPIC, additional=other) as session:
        services, url, command, state, app, packets = session
        publisher = app.fastapi_app.state.simulator.mqtt_publisher
        source = publisher.client_id
        ports = [publisher.broker_port, urlsplit(url).port]
        peer = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=OBSERVER, reconnect_on_failure=False)
        grants = []
        peer.on_subscribe = lambda client, data, mid, codes, props: grants.extend(code.value for code in codes)
        peer.on_message = lambda client, data, msg: deliveries.append(
            dict(topic=msg.topic, hex=msg.payload.hex(), qos=msg.qos, retain=msg.retain))
        services.callback(json_file, directory / "subscriber.json", deliveries)
        await asyncio.to_thread(peer.connect, "127.0.0.1", publisher.broker_port)
        services.push_async_callback(asyncio.to_thread, peer.loop_stop)
        services.push_async_callback(asyncio.to_thread, peer.disconnect)
        peer.loop_start()
        await wait_for(peer.is_connected)
        require(peer.subscribe(TOPIC, qos=0)[0] == mqtt.MQTT_ERR_SUCCESS, "subscription failed")
        await wait_for(lambda: grants == [0] and publisher.connected and other["RobotStaticStatus"])

        async def select(robot):
            await command("set_current_robot", robot_id=robot)
            require((await state())["currentRobotId"] == robot, f"failed to select {robot}")

        async def save(sample):
            view = await state()
            await command("set_sentry_status_sample", sample=None if sample is None else sample[0],
                          expected_robot_id=view["currentRobotId"], expected_round=view["gameStatus"]["current_round"],
                          expected_generation=view["sentryStatusGeneration"])

        def preceding(topic, at):
            row = next((r for r in reversed(other[topic]) if r["at"] <= at), None)
            require(row and row["clientId"] == source, f"no preceding {topic} from simulator")
            return row

        async def expect(name, sample, robot, *, count=1, round_id=1):
            offset = len(expected)
            expected.extend([sample[1]] * count)
            await wait_for(lambda: len(packets) >= len(expected))
            rows = packets[offset:]
            require([r["hex"] for r in rows] == expected[offset:], f"{name}: unexpected reports {rows}")
            for index, row in enumerate(rows, offset):
                identity = preceding("RobotStaticStatus", row["at"])
                game = GameStatus.FromString(bytes.fromhex(preceding("GameStatus", row["at"])["hex"]))
                require((static_fields(identity["hex"]).get("robot_id"), game.current_round) == (robot, round_id),
                        f"{name}: wrong seat or round")
                require(index == 0 or identity["at"] > packets[index - 1]["at"], f"{name}: extra report in tick")
            gaps = [round(b["at"] - a["at"], 4) for a, b in zip(rows, rows[1:])]
            require(all(.8 <= gap <= 1.2 for gap in gaps), f"{name}: expected 1 Hz, got {gaps}")
            checks.append(dict(name=name, offset=offset, count=count, robot=robot, round=round_id, gaps=gaps))

        async def silent(name, robot):
            # Prove the simulator stayed live for two ticks before accepting the absence of a report.
            static = other["RobotStaticStatus"]
            start = len(static)
            await wait_for(lambda: len(static) >= start + 2)
            await asyncio.sleep(.15)
            require(all(r["clientId"] == source and static_fields(r["hex"]).get("robot_id") == robot
                        for r in static[start:]), f"{name}: wrong identity during silence")
            require(len(packets) == len(expected), f"{name}: unexpected status {packets[len(expected):]}")
            checks.append(dict(name=name, robot=robot, silent=True))

        async def legacy_command():
            # Trigger the old demo on the isolated broker. It must still reply, without a status echo.
            await command("set_sentry_status_sync", posture_id=2, is_powered=True, is_weakened=False)
            before = await wait_ctrl_ready(state)
            offset = len(other[RESULT])
            sent = peer.publish(COMMAND, bytes.fromhex("0807"), qos=1)
            await asyncio.to_thread(sent.wait_for_publish, timeout=4)
            require(sent.is_published(), "test command not acknowledged")
            await wait_for(lambda: len(other[RESULT]) > offset)
            after = await state()
            require(after["sentryStatusSync"] == dict(posture_id=1, is_powered=False, is_weakened=False),
                    "legacy command did not change its own status")
            require(all(before[k] == after[k] for k in ("sentryStatusSample", "sentryStatusGeneration")),
                    "legacy command changed the independent sample")

        await select(6)
        await legacy_command()
        await silent("unconfigured despite legacy command", 6)
        await save(RED)
        await expect("red cadence", RED, 6, count=3)
        await legacy_command()
        await expect("no command echo", RED, 6)
        await save(ZERO)
        await expect("replacement with explicit zero and omitted field", ZERO, 6)
        await select(106)
        await silent("blue unconfigured", 106)
        await save(BLUE)
        await expect("blue cadence", BLUE, 106, count=3)
        await select(7)
        await silent("sentry robot is not a commander seat", 7)
        await select(6)
        await expect("red restored", ZERO, 6)
        await save(EMPTY)
        await expect("configured empty packet", EMPTY, 6)
        await save(None)
        await silent("explicit clear", 6)
        await select(106)
        await expect("blue unaffected by red clear", BLUE, 106)
        await save(EMPTY)
        await expect("blue empty packet", EMPTY, 106)
        await command("set_round_config", total_rounds=3, current_round=2)
        await silent("new round clears configured empty packet", 106)
        await save(RED)
        await expect("new round fresh report", RED, 106, round_id=2)
        # Complete the pre-disconnect observation before interrupting the source.
        await wait_for(lambda: len(deliveries) >= len(expected))
        require([row["hex"] for row in deliveries] == expected, "missing delivery before disconnect")
        generation = publisher.connection_generation
        publisher.client.socket().shutdown(socket.SHUT_RDWR)
        await wait_for(lambda: not publisher.connected)
        await command("set_round_config", total_rounds=3, current_round=3)
        await select(6)
        await save(BLUE)
        require(not publisher.connected, "edits did not finish while offline")
        await wait_for(lambda: publisher.connected and publisher.connection_generation > generation)
        await expect("new seat and round after reconnect", BLUE, 6, count=3, round_id=3)
        await wait_for(lambda: len(deliveries) >= len(expected))
        require(peer.is_connected(), "observer disconnected during test")
        await asyncio.to_thread(publisher.stop)
        check_stopped(publisher)
        await save(ZERO)
        await asyncio.sleep(1.1)
        require(len(packets) == len(expected), "status publication after stop")

    for port in ports:
        check_closed(port)
    for topic, sender, wire, qos in ((COMMAND, OBSERVER, "0807", 1), (RESULT, source, "08071000", 0)):
        rows = other[topic]
        require(len(rows) == 2 and all(r["clientId"] == sender and r["hex"] == wire
                                       and r["qos"] == qos and not r["retain"] for r in rows),
                f"unexpected legacy {topic}: {rows}")
    for index, (entry, delivered, raw) in enumerate(zip(packets, deliveries, expected, strict=True)):
        require(entry["clientId"] == source and entry["topic"] == TOPIC and entry["qos"] == 0
                and not entry["retain"] and entry["hex"] == raw, f"unexpected submission {index}: {entry}")
        require(delivered == dict(topic=TOPIC, hex=raw, qos=0, retain=False),
                f"unexpected observer delivery {index}: {delivered}")
    if executable is not None:
        check_cpp(executable, packets)
    return dict(passed=True, published=len(packets), received=len(deliveries), qos=0, retain=False,
                decoded=len(packets) if executable is not None else 0, autoReconnect=True, stopped=True,
                checks=len(checks), intervals=[c["gaps"] for c in checks if c.get("gaps")],
                fixtureCommands=len(other[COMMAND]), legacyResults=len(other[RESULT]), closedPorts=ports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-check", type=Path, help="Also decode each source packet with the C++ check")
    executable = parser.parse_args().client_check
    if executable is not None:
        executable = executable.resolve(strict=True)
    run_publication_check("AT-049/062/063", "sentry-status-publish", lambda folder: verify(folder, executable))
