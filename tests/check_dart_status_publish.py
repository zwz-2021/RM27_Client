"""AT-051/062/063. Observe the 1 Hz dart status at MQTT ingress and on an independent client."""
import argparse
import asyncio
from pathlib import Path
import socket
import subprocess
import time
from urllib.parse import urlsplit

import paho.mqtt.client as mqtt

from check_dart_command_receive import COMMAND, SYNC, records
from check_hevc_decode import json_file
from check_mqtt_receive import require
from check_sentry_ctrl_order import GAME, STATIC, delay_receipts
from check_sentry_status_publish import RED as MOVEMENT, TOPIC as POSTURE
from simulator.protocol.rm27_base_pb2 import GameStatus
from simulator.tools.check_dart_status_sample import PACKETS, context
from simulator.tools.smoke_test import check_stopped
from simulator_publications import publication_console, run_publication_check, wait_for
from static_limits import check_closed, static_fields


OBSERVER = "dart_status_fixture"
REQUEST = "080510001801"  # §2.2.29. A request is not an instruction to echo a status.
RED, BLUE, CLOSED, UNKNOWN, EMPTY = PACKETS[0], PACKETS[4], PACKETS[6], PACKETS[-2], PACKETS[-1]


def check_cpp(executable, delivered):
    fixtures = {raw: sample for sample, raw in PACKETS}
    args = [item["hex"] or "-" for item in delivered]
    parsed = [",".join(str(fixtures[r["hex"]].get(k, "-")) for k in ("target_id", "open")) for r in delivered]
    for option, expected in (("--decode-status", parsed), ("--roundtrip-status", args)):
        actual = subprocess.check_output([str(executable), option, *args], text=True, timeout=30).splitlines()
        require(actual == expected, f"{option}: got {actual}, expected {expected}")


async def verify(directory, executable):
    checks, expected, deliveries, acks = [], [], [], []
    other = {name: [] for name in (GAME, STATIC, COMMAND, POSTURE, "Event")}
    async with publication_console(directory, checks, SYNC, additional=other) as session:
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
        services.callback(json_file, directory / "pubacks.json", acks)
        await asyncio.to_thread(peer.connect, "127.0.0.1", publisher.broker_port)
        services.push_async_callback(asyncio.to_thread, peer.loop_stop)
        services.push_async_callback(asyncio.to_thread, peer.disconnect)
        peer.loop_start()
        await wait_for(peer.is_connected)
        require(peer.subscribe(SYNC, qos=0)[0] == mqtt.MQTT_ERR_SUCCESS, "subscription failed")
        await wait_for(lambda: grants == [0] and publisher.connected and other[STATIC])

        async def select(robot):
            await command("set_current_robot", robot_id=robot)
            require((await state())["currentRobotId"] == robot, f"failed to select {robot}")

        async def save(sample):
            await command("set_dart_status_sample", sample=None if sample is None else sample[0],
                          **context(await state()))

        async def request():
            before = await state()
            result = peer.publish(COMMAND, bytes.fromhex(REQUEST), qos=1)
            await asyncio.to_thread(result.wait_for_publish, timeout=4)
            require(result.is_published(), "test command not acknowledged")
            async with asyncio.timeout(4):
                while records(after := await state()) == records(before):
                    await asyncio.sleep(.02)
            for key in ("dartStatusGeneration", "dartStatusSample", "dartStatusByTeam", "lastEventCommand"):
                require(before[key] == after[key], f"request changed {key}")

        async def silent(name, robot, *, blocked=None):
            # Observe two live ticks. A stopped service or a missing identity must not count as silence.
            start, first = len(other[STATIC]), len(acks)
            await wait_for(lambda: len(other[STATIC]) >= start + 2)
            await asyncio.sleep(.15)
            require(all(r["clientId"] == source and static_fields(r["hex"]).get("robot_id") == robot
                        for r in other[STATIC][start:]), f"{name}: wrong identity")
            require(len(packets) == len(expected), f"{name}: extra status {packets[len(expected):]}")
            if blocked:
                require(any(a["topic"] == blocked and a["held"] and "sent" not in a for a in acks[first:]),
                        f"{name}: did not hold {blocked}")
            checks.append(dict(name=name, robot=robot, silent=True, blocked=blocked))

        def preceding(topic, at):
            row = next((r for r in reversed(other[topic]) if r["at"] <= at), None)
            require(row and row["clientId"] == source, f"no preceding {topic} from simulator")
            return row

        async def expect(name, sample, robot, *, count=1, round_id=1, posture=False):
            offset = len(expected)
            expected.extend([sample[1]] * count)
            await wait_for(lambda: len(packets) >= len(expected) and len(deliveries) >= len(expected))
            rows = packets[offset:]
            require([r["hex"] for r in rows] == expected[offset:], f"{name}: unexpected reports {rows}")
            for index, row in enumerate(rows, offset):
                identity = preceding(STATIC, row["at"])
                game = GameStatus.FromString(bytes.fromhex(preceding(GAME, row["at"])["hex"]))
                require((static_fields(identity["hex"]).get("robot_id"), game.current_round) == (robot, round_id),
                        f"{name}: wrong seat or round")
                require(index == 0 or identity["at"] > packets[index - 1]["at"], f"{name}: extra report in tick")
                if posture:
                    require(any(abs(r["at"] - row["at"]) < .3 and r["hex"] == MOVEMENT[1] for r in other[POSTURE]),
                            f"{name}: no independent posture this tick")
            gaps = [round(b["at"] - a["at"], 4) for a, b in zip(rows, rows[1:])]
            require(all(.8 <= gap <= 1.2 for gap in gaps), f"{name}: expected 1 Hz, got {gaps}")
            checks.append(dict(name=name, robot=robot, round=round_id, offset=offset, count=count,
                               posture=posture, gaps=gaps))

        held, release = services.enter_context(delay_receipts(acks))
        await select(6)
        await command("set_dart_gate_status", team="red", target_id=2, open_state=1)
        await request()
        await silent("manual demo and request without a fixture", 6)
        await save(BLUE)
        await silent("identity still pending", 6, blocked=STATIC)
        await save(RED)
        await release(STATIC)
        await expect("first red report, no stale replay", RED, 6, count=3)
        await command("set_sentry_status_sample", sample=MOVEMENT[0],
                      **context(await state(), "sentryStatusGeneration"))
        await request()
        await expect("no request echo, posture in parallel", RED, 6, count=2, posture=True)
        for sample in PACKETS[1:]:
            await save(sample)
            await expect("sparse report " + (sample[1] or "empty"), sample, 6, posture=True)
        await save(None)
        previous = len(other[POSTURE])
        await silent("clearing dart keeps posture", 6)
        require(len(other[POSTURE]) >= previous + 2, "clearing dart stopped posture")
        await save(CLOSED)
        await expect("red closed", CLOSED, 6, posture=True)
        await select(106)
        await silent("blue unconfigured", 106)
        await save(BLUE)
        await expect("blue cadence", BLUE, 106, count=3)
        await select(7)
        await silent("sentry robot is not a commander", 7)
        await select(6)
        await expect("red restored", CLOSED, 6, posture=True)

        for topic in (GAME, STATIC):
            held.add(topic)
            await command("reset_all")
            await save(UNKNOWN)
            await silent(f"same round number, pending {topic}", 6, blocked=topic)
            # Keep the old tickets pending while acknowledging the next epoch's reports.
            held.remove(topic)
            await command("reset_all")
            await save(EMPTY)
            await expect(f"new epoch before stale {topic} ACK", EMPTY, 6)
            await release(topic, before=time.monotonic())
        await select(106)
        await silent("reset also cleared blue", 106)
        await save(RED)
        await expect("reconfigured blue", RED, 106)
        await command("set_round_config", total_rounds=3, current_round=2)
        await silent("round change clears blue", 106)
        await save(EMPTY)
        await expect("empty packet in new round", EMPTY, 106, round_id=2)

        generation = publisher.connection_generation
        publisher.client.reconnect_delay_set(min_delay=2, max_delay=2)
        publisher.client.socket().shutdown(socket.SHUT_RDWR)
        await wait_for(lambda: not publisher.connected)
        await command("set_round_config", total_rounds=3, current_round=3)
        await select(6)
        await save(UNKNOWN)
        require(not publisher.connected, "offline edits did not finish in time")
        await wait_for(lambda: publisher.connected and publisher.connection_generation > generation)
        recovered = await state()
        require(recovered["mqttConnected"] and recovered["currentRobotId"] == 6
                and recovered["gameStatus"]["current_round"] == 3 and recovered["dartStatusSample"] == UNKNOWN[0],
                "offline changes did not survive reconnect")
        await expect("new seat and round after reconnect", UNKNOWN, 6, count=3, round_id=3)
        require(peer.is_connected(), "observer disconnected during test")
        await asyncio.to_thread(publisher.stop)
        check_stopped(publisher)
        await save(RED)
        await asyncio.sleep(1.1)
        require(len(packets) == len(expected), "publication after stop")

    for port in ports:
        check_closed(port)
    require(not other["Event"], "unexpected event")
    require(len(other[COMMAND]) == 2 and all(r["clientId"] == OBSERVER and r["hex"] == REQUEST
                                             and r["qos"] == 1 and not r["retain"] for r in other[COMMAND]),
            f"unexpected dart request: {other[COMMAND]}")
    require(all(r["clientId"] == source and r["hex"] == MOVEMENT[1] and r["qos"] == 0 and not r["retain"]
                for r in other[POSTURE]), "unexpected posture report")
    for index, (row, received, raw) in enumerate(zip(packets, deliveries, expected, strict=True)):
        require(row["clientId"] == source and row["topic"] == SYNC and row["qos"] == 0
                and not row["retain"] and row["hex"] == raw, f"wrong MQTT submission {index}: {row}")
        require(received == dict(topic=SYNC, hex=raw, qos=0, retain=False), f"wrong delivery {index}: {received}")
    check_cpp(executable, deliveries)
    return dict(passed=True, published=len(packets), received=len(deliveries), decoded=len(deliveries),
                qos=0, retain=False, checks=len(checks), intervals=[c["gaps"] for c in checks if c.get("gaps")],
                held=sum(a["held"] for a in acks), posture=len(other[POSTURE]), fixtureCommands=len(other[COMMAND]),
                autoReconnect=True, stopped=True, closedPorts=ports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-check", type=Path, required=True)
    executable = parser.parse_args().client_check.resolve(strict=True)
    run_publication_check("AT-051/062/063", "dart-status-publish", lambda folder: verify(folder, executable))
