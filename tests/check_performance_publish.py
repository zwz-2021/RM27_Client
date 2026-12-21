"""AT-029/062/063. Observe per-seat simulator reports at broker ingress and on a separate MQTT client."""
import argparse
import asyncio
import json
import os
from pathlib import Path
import socket
import subprocess
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

import paho.mqtt.client as mqtt

from check_hevc_decode import json_file
from check_mqtt_receive import ROOT, require
from simulator.protocol.rm27_base_pb2 import GameStatus
from simulator.tools.smoke_test import check_stopped
from simulator_publications import publication_console, run_publication_check, wait_for
from static_limits import check_closed, static_fields


TOPIC = "RobotPerformanceSelectionSync"
COMMAND = "RobotPerformanceSelectionCommand"
OBSERVER = "performance_fixture"
# §2.2.24. Hand-written packets, including a real zero-byte PUBLISH. None means silence.
RED = (dict(shooter=1, chassis=2, sentry_control=0), "080110021800")
BLUE = (dict(shooter=2, chassis=1, sentry_control=1), "080210011801")
ZERO = (dict(shooter=0), "0800")
EMPTY = ({}, "")
SENTRY_ONLY = (dict(sentry_control=0), "1800")
UNKNOWN = (dict(shooter=4294967295, chassis=0, sentry_control=128), "08ffffffff0f1000188001")


def check_cpp(executable, packets, expected):
    args = [row["hex"] or "-" for row in packets]
    decoded = subprocess.check_output([str(executable), "--decode", *args], text=True, timeout=30)
    fields = ("shooter", "chassis", "sentry_control")
    for line, (sample, raw) in zip(decoded.splitlines(), expected, strict=True):
        require(line == ",".join(str(sample.get(key, "-")) for key in fields),
                f"C++ interpreted {raw!r} as {line}, expected {sample}")


async def verify(executable, directory):
    checks, expected, received = [], [], []
    concurrent = {name: [] for name in ("GameStatus", "RobotStaticStatus", "RobotModuleStatus", COMMAND)}
    async with publication_console(directory, checks, TOPIC, additional=concurrent) as session:
        services, url, command, state, app, packets = session
        publisher = app.fastapi_app.state.simulator.mqtt_publisher
        ports = [publisher.broker_port, urlsplit(url).port]
        source = publisher.client_id
        require(source.startswith("rm27_simulator_"), f"unexpected simulator source {source}")
        peer = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=OBSERVER, reconnect_on_failure=False)
        grants = []
        peer.on_subscribe = lambda client, data, mid, codes, props: grants.extend(code.value for code in codes)
        peer.on_message = lambda client, data, msg: received.append(
            dict(topic=msg.topic, hex=msg.payload.hex(), qos=msg.qos, retain=msg.retain))
        services.callback(json_file, directory / "subscriber.json", received)
        await asyncio.to_thread(peer.connect, "127.0.0.1", publisher.broker_port)
        services.push_async_callback(asyncio.to_thread, peer.loop_stop)
        services.push_async_callback(asyncio.to_thread, peer.disconnect)
        peer.loop_start()
        await wait_for(peer.is_connected)
        require(peer.subscribe(TOPIC, qos=0)[0] == mqtt.MQTT_ERR_SUCCESS, "subscription failed")
        await wait_for(lambda: grants == [0] and publisher.connected and concurrent["RobotStaticStatus"])

        async def select(robot):
            await command("set_current_robot", robot_id=robot)
            require((await state())["currentRobotId"] == robot, f"failed to select {robot}")

        async def save(sample):
            view = await state()
            await command("set_performance_sample", sample=None if sample is None else sample[0],
                          expected_robot_id=view["currentRobotId"], expected_round=view["gameStatus"]["current_round"],
                          expected_generation=view["performanceGeneration"])

        def offsets():
            return {key: len(rows) for key, rows in concurrent.items()}

        start = dict.fromkeys(concurrent, 0)

        def preceding(topic, at):
            rows = concurrent[topic][start[topic]:]
            row = next((r for r in reversed(rows) if r["at"] <= at), None)
            require(row and row["clientId"] == source, f"no {topic} in this connection before {at}")
            return row

        async def expect(label, sample, robot, round_id=1, count=1, *, static=None):
            offset = len(expected)
            expected.extend([sample] * count)
            await wait_for(lambda: len(packets) >= len(expected))
            rows = packets[offset:]
            require(len(rows) == count and all(row["hex"] == sample[1] for row in rows),
                    f"{label}: expected {count} x {sample[1]!r}, received {rows}")
            for index, row in enumerate(rows, offset):
                game = GameStatus.FromString(bytes.fromhex(preceding("GameStatus", row["at"])["hex"]))
                identity = preceding("RobotStaticStatus", row["at"])
                values = static_fields(identity["hex"])
                require((values.get("robot_id"), game.current_round) == (robot, round_id),
                        f"{label}: unexpected seat or round: {values} {game}")
                require(not index or identity["at"] > packets[index - 1]["at"], f"{label}: extra report in tick")
                if static:
                    require((values["performance_system_shooter"], values["performance_system_chassis"]) == static,
                            f"{label}: report modified static performance {values}")
            checks.append(dict(name=label, offset=offset, count=count, robot=robot, round=round_id))

        def cadence(offset):
            rows = packets[offset:]
            gaps = [round(b["at"] - a["at"], 4) for a, b in zip(rows, rows[1:])]
            require(gaps and all(.8 <= g <= 1.2 for g in gaps), f"expected 1 Hz, got {gaps}")
            checks.append(dict(name="1 Hz", offset=offset, gaps=gaps))

        async def silent(label, robot, *, game=True):
            # Observe two actual 1 Hz ticks instead of accepting a dead connection as silence.
            before = offsets()
            await wait_for(lambda: len(concurrent["RobotModuleStatus"]) >= before["RobotModuleStatus"] + 2)
            await asyncio.sleep(.12)
            require(len(packets) == len(expected), f"{label}: extra report {packets[len(expected):]}")
            identities = concurrent["RobotStaticStatus"][before["RobotStaticStatus"]:]
            if robot is None:
                require(not identities, "static status refusal did not take effect")
            else:
                require(len(identities) >= 2 and all(static_fields(r["hex"]).get("robot_id") == robot
                                                    for r in identities), f"{label}: wrong identity or stalled tick")
            if game:
                require(len(concurrent["GameStatus"]) >= before["GameStatus"] + 5, f"{label}: clock stalled")
            checks.append(dict(name=label, silent=True, robot=robot))

        async def legacy_command():
            # Use a separate test client, never an infantry terminal. Check that the real callback ran.
            before = await state()
            await command("set_robot_performance_selection_sync", shooter=1, chassis=1, sentry_control=0)
            require((await state())["robotPerformanceSelectionSync"] == dict(shooter=1, chassis=1, sentry_control=0),
                    "legacy table edit failed")
            submitted = peer.publish(COMMAND, bytes.fromhex("080210021801"), qos=1)
            await asyncio.to_thread(submitted.wait_for_publish, timeout=4)
            require(submitted.is_published(), "test command was not acknowledged")
            async with asyncio.timeout(4):
                while (after := await state())["robotPerformanceSelectionSync"] != dict(
                        shooter=2, chassis=2, sentry_control=1):
                    await asyncio.sleep(.02)
            require(all(after[key] == before[key] for key in ("performanceSample", "performanceGeneration")),
                    "legacy edit or command changed the current sample")

        refused = {name: [] for name in ("RobotStaticStatus", "GameStatus", TOPIC)}
        publish = publisher.client.publish

        def refuse(target):
            def submit(topic, payload=None, *args, **kwargs):
                if topic == target:
                    refused[topic].append(payload.hex())
                    return SimpleNamespace(rc=mqtt.MQTT_ERR_QUEUE_SIZE)
                return publish(topic, payload, *args, **kwargs)

            return patch.object(publisher.client, "publish", submit)

        await select(3)
        await legacy_command()
        await silent("no sample despite old command", 3)
        await command("send_robot_static_status", robot_id=3, performance_system_shooter=2, performance_system_chassis=1)
        await save(RED)
        await expect("red independent of static", RED, 3, count=3, static=(2, 1))
        await legacy_command()
        await expect("no echo or replacement", RED, 3, static=(2, 1))
        for sample in (ZERO, EMPTY, SENTRY_ONLY, UNKNOWN):
            await save(sample)
            await expect("whole replacement", sample, 3, static=(2, 1))
        cadence(0)
        await select(103)
        await silent("blue unconfigured", 103)
        begin = len(expected)
        await save(BLUE)
        await expect("blue", BLUE, 103, count=3)
        for robot, sample in ((4, RED), (5, ZERO), (104, EMPTY), (105, SENTRY_ONLY)):
            await select(robot)
            await save(sample)
            await expect("distinct seat", sample, robot)
        await select(3)
        await expect("red restored", UNKNOWN, 3)
        await select(103)
        await expect("blue restored", BLUE, 103)
        cadence(begin)
        await save(None)
        await silent("explicit clear", 103)
        await select(7)
        await silent("not infantry", 7)

        with refuse("RobotStaticStatus"):
            await select(3)
            await silent("identity refused", None)
        await expect("identity recovered", UNKNOWN, 3)
        with refuse("GameStatus"):
            await command("set_round_config", current_round=2)
            await save(RED)
            await silent("new round not announced", 3, game=False)
        await expect("round recovered", RED, 3, 2)
        with refuse(TOPIC):
            await save(ZERO)
            await silent("report refused", 3)
        require(len(refused["RobotStaticStatus"]) >= 2 and len(refused["GameStatus"]) >= 5
                and refused[TOPIC] == [ZERO[1]] * 2, f"wrong refusal attempts {refused}")
        checks.append(dict(name="refused submissions", attempts=refused))
        await save(UNKNOWN)
        await expect("new value after refusal", UNKNOWN, 3, 2)
        await command("reset_all")
        await silent("same-round reset", 3)
        await save(RED)
        await expect("before disconnect", RED, 3, 2)
        # Broker ingress can precede subscriber delivery. Finish checking the
        # pre-disconnect report before deliberately dropping the source socket.
        await wait_for(lambda: len(received) >= len(expected))
        require([row["hex"] for row in received] == [wire for _, wire in expected],
                "observer missed or reordered a report before disconnect")

        generation = publisher.connection_generation
        publisher.client.socket().shutdown(socket.SHUT_RDWR)
        await wait_for(lambda: not publisher.connected)
        start = offsets()
        await command("set_round_config", current_round=3)
        await select(103)
        await save(BLUE)
        require(not publisher.connected, "edits did not finish while offline")
        await wait_for(lambda: publisher.connected and publisher.connection_generation > generation)
        await expect("reconnected with new seat and round", BLUE, 103, 3, count=3)
        cadence(len(expected) - 3)
        await command("set_round_config", current_round=1)
        await silent("new round clears sample", 103)
        await save(EMPTY)
        await expect("configured empty", EMPTY, 103)
        await asyncio.to_thread(publisher.stop)
        check_stopped(publisher)
        await save(RED)
        await asyncio.sleep(1.1)
        require(len(packets) == len(expected), "publication after stop")
        await wait_for(lambda: len(received) >= len(expected))
        require(peer.is_connected(), "observer disconnected during the exercise")

    for port in ports:
        check_closed(port)
    commands = concurrent[COMMAND]
    require(len(commands) == 2 and all(r["clientId"] == OBSERVER and r["hex"] == "080210021801"
                                       for r in commands), f"unexpected selection commands {commands}")
    for index, (entry, delivered, (_, wire)) in enumerate(zip(packets, received, expected, strict=True)):
        require(entry["clientId"] == source and entry["topic"] == TOPIC and entry["qos"] == 0
                and not entry["retain"] and entry["hex"] == wire, f"wrong MQTT submission {index}: {entry}")
        require(delivered == dict(topic=TOPIC, hex=wire, qos=0, retain=False),
                f"wrong observer delivery {index}: {delivered}")
    check_cpp(executable, packets, expected)
    return dict(passed=True, published=len(packets), received=len(received), decoded=len(expected),
                qos=0, retain=False, checks=len(checks), intervals=[item["gaps"] for item in checks if "gaps" in item],
                fixtureCommands=len(commands), autoReconnect=True, stopped=True, closedPorts=ports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    preset = "local-" + parser.parse_args().configuration.lower()
    executable = (ROOT / "build" / preset / "bin/RM27_PerformanceSyncCheck.exe").resolve(strict=True)
    presets = json.loads((ROOT / "CMakeUserPresets.json").read_text(encoding="utf-8-sig"))
    paths = next(item["environment"] for item in presets["configurePresets"] if item["name"] == preset)
    os.environ["PATH"] = os.pathsep.join((str(Path(paths["RM27_QT_ROOT"]) / "bin"),
                                         str(Path(paths["RM27_MINGW_ROOT"]) / "bin"), os.environ["PATH"]))
    run_publication_check("AT-029/062/063", "performance-publish", lambda folder: verify(executable, folder))
