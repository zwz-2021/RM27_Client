"""AT-048. Observe team-specific periodic readings and distinct Event 3/4 submissions."""
import argparse
import asyncio
import json
import os
import socket
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.parse import urlsplit

from paho.mqtt.client import MQTT_ERR_QUEUE_SIZE
from paho.mqtt.publish import single

from check_basic_data import inspect as decode
from check_mqtt_receive import ROOT, require
from simulator.protocol.rm27_base_pb2 import GameStatus
from simulator.tools.smoke_test import check_stopped
from simulator_publications import publication_console, run_publication_check, wait_for
from static_limits import check_closed, static_fields


TOPIC = "RuneStatusSync"
# §2.2.27. All three values are present in a normal simulator reading, including zeros.
IDLE = ("080110001d00000000", dict(rune_status=1, activated_arms=0, average_rings=0))
STARTED = ("080210001d00000000", dict(rune_status=2, activated_arms=0, average_rings=0))
PROGRESS = ("080210041d0000e840", dict(rune_status=2, activated_arms=4, average_rings=7.25))
CHANGED = ("080210021d00000841", dict(rune_status=2, activated_arms=2, average_rings=8.5))
PENDING = ("0802", dict(rune_status=2))
FINISHED = ("080310001d00000000", dict(rune_status=3, activated_arms=0, average_rings=0))
# §2.2.7. The completed score is sent as text, independently of the periodic float.
SCORE = ("0803120631302c392e36", dict(event_id=3, param="10,9.6"))
LARGE = ("0804120132", dict(event_id=4, param="2"))
SMALL = ("0804120131", dict(event_id=4, param="1"))


async def verify(executable, directory):
    checks, expected = [], []
    concurrent = {key: [] for key in ("GameStatus", "RobotStaticStatus", "RobotModuleStatus", "Event")}
    events = concurrent["Event"]
    async with publication_console(directory, checks, TOPIC, additional=concurrent) as session:
        _, url, command, state, app, packets = session
        publisher = app.fastapi_app.state.simulator.mqtt_publisher
        await wait_for(lambda: publisher.connected and concurrent["RobotStaticStatus"])
        ports = [publisher.broker_port, urlsplit(url).port]
        source = publisher.client_id
        require(source.startswith("rm27_simulator_") and not packets, "wrong source or unexpected startup report")
        start = {key: 0 for key in concurrent}

        def previous(topic, at):
            rows = concurrent[topic][start[topic]:]
            row = next((r for r in reversed(rows) if r["at"] <= at), None)
            require(row and row["clientId"] == source, f"no preceding {topic} in this connection")
            return row["hex"]

        async def expect(label, sample, robot, round_id=1, count=1):
            offset = len(expected)
            expected.extend([sample] * count)
            await wait_for(lambda: len(packets) >= len(expected))
            rows = packets[offset:]
            require(len(rows) == count and all(row["hex"] == sample[0] for row in rows),
                    f"{label}: missing, stale or extra publication {rows}, wanted {sample[0]}")
            for row in rows:
                owner = static_fields(previous("RobotStaticStatus", row["at"])).get("robot_id")
                game = GameStatus.FromString(bytes.fromhex(previous("GameStatus", row["at"])))
                require((owner, game.current_round) == (robot, round_id),
                        f"{label}: preceding identity {owner}, round {game.current_round}")
            checks.append(dict(name=label, offset=offset, count=count, robot=robot, round=round_id))

        def cadence(label, offset):
            rows = packets[offset:]
            gaps = [round(b["at"] - a["at"], 4) for a, b in zip(rows, rows[1:])]
            require(gaps and all(.8 <= gap <= 1.2 for gap in gaps), f"{label}: expected 1 Hz, got {gaps}")
            checks.append(dict(name=label, gaps=gaps))

        async def silent(label, robot):
            before = {k: len(v) for k, v in concurrent.items()}
            await wait_for(lambda: len(concurrent["RobotModuleStatus"]) >= before["RobotModuleStatus"] + 2)
            await asyncio.sleep(.12)
            require(len(packets) == len(expected), f"{label}: unexpected rune report")
            identities = concurrent["RobotStaticStatus"][before["RobotStaticStatus"]:]
            if robot is None:
                require(not identities, "static refusal did not reach the real loop")
            else:
                require(len(identities) >= 2
                        and all(static_fields(r["hex"]).get("robot_id") == robot for r in identities),
                        f"{label}: incorrect seat or stalled static reports")
            require(len(concurrent["GameStatus"]) >= before["GameStatus"] + 5, f"{label}: match reports stalled")
            checks.append(dict(name=label, silent=True, robot=robot))

        async def large_progress(team, round_id, sample):
            await command("activate_rune", team=team, rune_type=2, expected_round=round_id)
            await command("set_rune_metrics", team=team, expected_round=round_id,
                          activated_arms=sample[1]["activated_arms"], average_rings=sample[1]["average_rings"])

        publish = publisher.client.publish
        refused = {"Event": [], "RobotStaticStatus": [], TOPIC: []}

        def refuse(target, wire=None):
            def submit(topic, payload=None, *args, **kwargs):
                if topic == target and (wire is None or payload == bytes.fromhex(wire)):
                    refused[topic].append(payload.hex())
                    return SimpleNamespace(rc=MQTT_ERR_QUEUE_SIZE)
                return publish(topic, payload, *args, **kwargs)

            return patch.object(publisher.client, "publish", submit)

        before = (await state())["refereeInfoByTeam"]
        denied = 0
        for action in ("activate_rune", "reset_activate_rune"):
            for bad in ({"expected_round": True}, {"expected_round": 2}, {"rune_type": False},
                        {"rune_type": 3}, {"team": None}, {"team": "unknown"}):
                fields = {"team": "red", "rune_type": 2, "expected_round": 1, **bad}
                rejected = await command(action, ok=False, **fields)
                require(rejected.get("error"), f"missing refusal reason: {action}, {fields}")
                denied += 1
            await command(action, ok=False, rune_type=1, expected_round=1)
            denied += 1
        require((await state())["refereeInfoByTeam"] == before, "invalid input changed a team's reading")
        checks.append(dict(name="invalid console input", rejected=denied))
        await command("set_current_robot", robot_id=3)
        await expect("red opening", IDLE, 3, count=4)
        await large_progress("blue", 1, PROGRESS)
        require((await state())["selectedRuneTeam"] == "blue", "fixture did not switch the console selection")
        await expect("editing blue leaves red unchanged", IDLE, 3)
        await command("activate_rune", team="red", rune_type=1, expected_round=1)
        await command("set_rune_metrics", team="red", expected_round=1, activated_arms=2, average_rings=9, ok=False)
        await expect("red small", STARTED, 3)
        await command("set_current_robot", robot_id=103)
        await expect("blue large despite selected red", PROGRESS, 103, count=4)
        await command("set_rune_metrics", team="blue", expected_round=2, activated_arms=2, average_rings=9, ok=False)
        await command("set_rune_metrics", team="blue", expected_round=1, activated_arms=1,
                      average_rings="NaN", ok=False)
        await expect("rejected edits preserve blue progress", PROGRESS, 103)
        require(not events, "periodic readings generated events")

        # The first Event is accepted. The second is refused, leaving a retryable final
        # score in the console that must not be copied into a periodic progress report.
        result = dict(team="blue", rune_type=2, activated_arms=10, average_rings="9.6", expected_round=1)
        with refuse("Event", LARGE[0]):
            reply = await command("finish_activate_rune", ok=False, **result)
        require(refused["Event"] == [LARGE[0]], "activation was not refused once")
        require("10,9.6" in reply["error"], "missing original score on failed activation")
        rejected = await command("activate_rune", team="blue", rune_type=1, expected_round=1, ok=False)
        require("补发" in rejected["error"], "another activation could erase the pending score")
        await expect("score submitted, activation pending", PENDING, 103, count=2)
        require([row["hex"] for row in events] == [SCORE[0]], "score not submitted exactly once")
        reply = await command("finish_activate_rune", **result)
        require(reply["submitted_events"] == [4], "retry must only send the activation")
        await expect("large finished", FINISHED, 103)
        await command("set_current_robot", robot_id=3)
        await expect("red still activating", STARTED, 3)
        await command("finish_activate_rune", team="red", rune_type=1, expected_round=1)
        await expect("small finished", FINISHED, 3)
        await command("set_round_config", total_rounds=4)
        await expect("same round", FINISHED, 3)
        cadence("continuous during edits, events and team changes", 0)
        await command("set_round_config", current_round=2)
        await expect("red reset on new round", IDLE, 3, 2)
        await command("set_current_robot", robot_id=103)
        await expect("blue reset on new round", IDLE, 103, 2)

        await command("set_current_robot", robot_id=7)
        await silent("excluded sentry", 7)
        with refuse("RobotStaticStatus"):
            await command("set_current_robot", robot_id=3)
            await silent("no identity", None)
        require(len(refused["RobotStaticStatus"]) >= 2, "static submissions were not refused")
        await expect("identity recovered", IDLE, 3, 2)
        with refuse(TOPIC):
            await large_progress("red", 2, CHANGED)
            await silent("periodic submission refused", 3)
        require(refused[TOPIC] == [CHANGED[0]] * 2, f"unexpected refused submissions {refused[TOPIC]}")
        checks.append(dict(name="refused submissions", attempts=refused))
        await command("set_rune_metrics", team="red", expected_round=2, activated_arms=4, average_rings=7.25)
        await expect("periodic submission recovered", PROGRESS, 3, 2)

        # On the same connection compare the scenario with the manual sample it masks.
        async def scenario(action, **fields):
            snapshot = await state()
            await command("rune_scenario", action=action, expected_round=2,
                          expected_generation=snapshot["runeScenario"]["generation"], **fields)

        async def seek(second):
            await command("set_base_game_status", stage_elapsed_sec=second, is_paused=True)

        await scenario("begin")
        await seek(160)
        await expect("small opening masks manual progress", IDLE, 3, 2)
        await scenario("start", team="red", rune_type=1)
        await expect("red small in progress", STARTED, 3, 2, count=2)
        await seek(180)
        await silent("unresolved small on red", 3)
        await command("set_current_robot", robot_id=103)
        await expect("large opening on unaffected team", IDLE, 103, 2)
        await scenario("start", team="blue", rune_type=2)
        await expect("blue large start", STARTED, 103, 2)
        await seek(199)
        await expect("blue large at 19 seconds", STARTED, 103, 2)
        cadence("scenario before disconnect", len(expected) - 3)
        generation = publisher.connection_generation
        publisher.client.socket().shutdown(socket.SHUT_RDWR)
        await wait_for(lambda: not publisher.connected)
        start = {key: len(rows) for key, rows in concurrent.items()}
        await seek(200)
        require(not publisher.connected, "reconnected before the 20-second deadline")
        await wait_for(lambda: publisher.connected and publisher.connection_generation > generation)
        await expect("deadline passed while disconnected", IDLE, 103, 2, count=3)
        cadence("scenario reconnected", len(expected) - 3)
        await seek(199)
        await silent("invalidated clock", 103)
        await scenario("end")
        await command("set_current_robot", robot_id=3)
        await expect("manual progress restored", PROGRESS, 3, 2)
        require([row["hex"] for row in events] == [SCORE[0], LARGE[0], SMALL[0]],
                "scenario triggered an extra score or activation")

        generation = publisher.connection_generation
        publisher.client.socket().shutdown(socket.SHUT_RDWR)
        await wait_for(lambda: not publisher.connected)
        start = {key: len(rows) for key, rows in concurrent.items()}
        await command("set_round_config", current_round=3)
        await command("set_current_robot", robot_id=103)
        await large_progress("blue", 3, CHANGED)
        require(not publisher.connected, "reconnected before offline edits completed")
        await wait_for(lambda: publisher.connected and publisher.connection_generation > generation)
        await expect("reconnect with new team and round", CHANGED, 103, 3, count=3)
        cadence("reconnected", len(expected) - 3)
        generation = publisher.connection_generation
        await asyncio.to_thread(publisher.stop)
        check_stopped(publisher)
        start = {key: len(rows) for key, rows in concurrent.items()}
        await command("reset_activate_rune", team="blue", rune_type=2, expected_round=3)
        await asyncio.sleep(1.1)
        require(len(packets) == len(expected), "publication after stop")
        # An old, retained command can arrive again as soon as the worker resubscribes.
        await asyncio.to_thread(single, "RuneActivateCommand", b"\x08\x01", qos=1, retain=True,
                                hostname="127.0.0.1", port=publisher.broker_port, client_id="rune_retained_fixture")
        observed = []
        forward = publisher.client.on_message

        def capture(client, userdata, message):
            forward(client, userdata, message)
            if message.topic == "RuneActivateCommand" and message.retain:
                observed.append(message.payload.hex())

        publisher.client.on_message = capture
        try:
            require(await asyncio.to_thread(publisher.start), "restart refused")
            await wait_for(lambda: publisher.connected and publisher.connection_generation > generation)
            await expect("restart after reset", IDLE, 103, 3, count=3)
        finally:
            publisher.client.on_message = forward
        require(observed and set(observed) == {"0801"}, f"retained command did not reach callback: {observed}")
        checks.append(dict(name="retained activation ignored", packets=observed))
        cadence("restarted", len(expected) - 3)
        await asyncio.to_thread(publisher.stop)
        check_stopped(publisher)

    for port in ports:
        check_closed(port)
    # P-009 allows 0 or 1. These periodic reports use 0, like the triggered events,
    # to keep a pending publication from following the simulator into another round.
    for topic, rows, samples in ((TOPIC, packets, expected), ("Event", events, [SCORE, LARGE, SMALL])):
        require(len(rows) == len(samples), f"{topic}: expected {len(samples)} packets, got {len(rows)}")
        for index, (row, (wire, fields)) in enumerate(zip(rows, samples, strict=True)):
            require(row["clientId"] == source and row["topic"] == topic and row["qos"] == 0
                    and not row["retain"] and row["hex"] == wire, f"wrong {topic} transport or bytes at {index}: {row}")
            path = directory / f"{topic}-{index:02}.bin"
            path.write_bytes(bytes.fromhex(row["hex"]))
            require(decode(executable, topic, path) == fields, f"C++ fields differ for {topic} at {index}")
    return dict(passed=True, published=len(packets), events=len(events), decoded=len(packets) + len(events),
                qos=0, retain=False, checks=len(checks), intervals=[item["gaps"] for item in checks if "gaps" in item],
                autoReconnect=True, restart=True, stopped=True, closedPorts=ports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    preset = "local-" + parser.parse_args().configuration.lower()
    executable = (ROOT / "build" / preset / "bin/RM27_ProtocolCheck.exe").resolve(strict=True)
    presets = json.loads((ROOT / "CMakeUserPresets.json").read_text(encoding="utf-8-sig"))
    paths = next(item["environment"] for item in presets["configurePresets"] if item["name"] == preset)
    os.environ["PATH"] = os.pathsep.join((str(Path(paths["RM27_QT_ROOT"]) / "bin"),
                                         str(Path(paths["RM27_MINGW_ROOT"]) / "bin"), os.environ["PATH"]))
    run_publication_check("AT-048", "rune-publish", lambda folder: verify(executable, folder))
