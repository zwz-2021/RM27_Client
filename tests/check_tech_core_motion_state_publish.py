"""AT-046/047/061/062/063. Heavy robot reports on an isolated broker and a separate MQTT subscriber."""
import argparse
import asyncio
from pathlib import Path
import socket
import subprocess
import time
from urllib.parse import urlsplit

import paho.mqtt.client as mqtt

from check_hevc_decode import json_file
from check_mqtt_receive import require
from check_sentry_ctrl_order import GAME, STATIC, delay_receipts
from simulator.protocol.rm27_base_pb2 import GameStatus
from simulator.tools.check_tech_core_motion_state_sample import FIELDS, SAMPLE, VERSION, context
from simulator.tools.smoke_test import check_stopped
from simulator_publications import publication_console, run_publication_check, wait_for
from static_limits import check_closed, static_fields


TOPIC = "TechCoreMotionStateSync"
OBSERVER = "tech_core_observer"
COMMAND = "AssemblyCommand"
# §2.2.21 raw fields. Neither request establishes an action, outcome or new report.
REQUESTS = {101: ("0802", '{"operation":2}'), 1: ("08001004", '{"operation":0,"difficulty":4}')}
EDIT = "set_tech_core_motion_state_sample"
# §2.2.22. Handwritten wire values, including the two independent seconds fields.
RED = (dict(maximum_difficulty_level=4, basic_state=3, putin_state=1, move_state=0, rotate_state=1,
            enemy_core_status=2, remain_time_all=38, remain_time_step=0), "08041003180120002801300238264000")
BLUE = (dict(basic_state=4294967295, enemy_core_status=9, remain_time_step=2147483648),
        "10ffffffff0f3009408080808008")
ZERO = ({key: 0 for key, _, _ in FIELDS}, "08001000180020002800300038004000")
EMPTY = ({}, "")


def check_cpp(executable, deliveries, expected):
    raw = [row["hex"] or "-" for row in deliveries]
    parsed = [",".join(str(sample.get(key, "-")) for key, _, _ in FIELDS) for sample, _ in expected]
    for option, wanted in (("--decode", parsed), ("--roundtrip", raw)):
        actual = subprocess.check_output([str(executable), option], input="\n".join(raw) + "\n",
                                         text=True, timeout=30).splitlines()
        require(actual == wanted, f"{option}: got {actual}, expected {wanted}")


async def verify(directory, executable):
    checks, acks, expected, deliveries, grants = [], [], [], [], []
    other = {name: [] for name in (GAME, STATIC, "Event", COMMAND)}
    async with publication_console(directory, checks, TOPIC, additional=other) as session:
        services, url, command, state, app, packets = session
        publisher = app.fastapi_app.state.simulator.mqtt_publisher
        source = publisher.client_id
        ports = [publisher.broker_port, urlsplit(url).port]
        peer = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=OBSERVER, reconnect_on_failure=False)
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
        require(peer.subscribe(TOPIC, qos=0)[0] == mqtt.MQTT_ERR_SUCCESS, "observer subscription failed")
        await wait_for(lambda: grants == [0] and publisher.connected and other[STATIC])

        async def select(robot):
            await command("set_current_robot", robot_id=robot)
            require((await state())["currentRobotId"] == robot, f"failed to select {robot}")

        async def save(fixture):
            sample = fixture[0] if fixture is not None else None
            view = await state()
            result = await command(EDIT, sample=sample, **context(view))
            after = await state()
            require(after[SAMPLE] == sample and after[VERSION] == result[VERSION] != view[VERSION],
                    f"wrong edit result for {sample}")

        async def silent(name, robot, *, blocked=None):
            # A stopped service cannot prove silence. Require two live identity ticks for this seat.
            offset, first = len(other[STATIC]), len(acks)
            await wait_for(lambda: len(other[STATIC]) >= offset + 2)
            await asyncio.sleep(.15)
            require(all(r["clientId"] == source and static_fields(r["hex"]).get("robot_id") == robot
                        for r in other[STATIC][offset:]), f"{name}: wrong identity")
            require(len(packets) == len(deliveries) == len(expected), f"{name}: extra reports {packets[len(expected):]}")
            if blocked:
                require(any(a["topic"] == blocked and a["held"] and "sent" not in a for a in acks[first:]),
                        f"{name}: no pending {blocked} acknowledgement")
            checks.append(dict(name=name, robot=robot, silent=True, blocked=blocked))

        def preceding(topic, at):
            row = next((r for r in reversed(other[topic]) if r["at"] <= at), None)
            require(row and row["clientId"] == source, f"missing {topic} before {TOPIC}")
            return row

        async def expect(name, fixture, robot, *, count=1, round_id=1):
            offset = len(expected)
            expected.extend([fixture] * count)
            await wait_for(lambda: len(packets) >= len(expected) and len(deliveries) >= len(expected))
            rows = packets[offset:]
            require([row["hex"] for row in rows] == [fixture[1]] * count, f"{name}: unexpected reports {rows}")
            for index, row in enumerate(rows, offset):
                identity = preceding(STATIC, row["at"])
                game = GameStatus.FromString(bytes.fromhex(preceding(GAME, row["at"])["hex"]))
                require((static_fields(identity["hex"]).get("robot_id"), game.current_round) == (robot, round_id),
                        f"{name}: wrong seat or round")
                require(index == 0 or identity["at"] > packets[index - 1]["at"], f"{name}: extra report in tick")
            gaps = [round(b["at"] - a["at"], 4) for a, b in zip(rows, rows[1:])]
            require(all(.8 <= gap <= 1.2 for gap in gaps), f"{name}: expected 1 Hz, got {gaps}")
            checks.append(dict(name=name, robot=robot, round=round_id, offset=offset, count=count, gaps=gaps))

        async def request_during_reports(robot, fixture):
            before = await state()
            prior = len(packets) - 1
            previous = packets[prior]["at"]
            # Offset the request so resetting the 1 Hz timer would miss the next tick.
            await asyncio.sleep(max(0, previous + .4 - time.monotonic()))
            raw, fields = REQUESTS[robot]
            receipt = peer.publish(COMMAND, bytes.fromhex(raw), qos=1, retain=False)
            await asyncio.to_thread(receipt.wait_for_publish, timeout=4)
            require(receipt.is_published(), "fixture request not acknowledged")
            async with asyncio.timeout(4):
                while True:
                    after = await state()
                    if any(row["source"] == "MQTT" and row["message"] == f"{COMMAND} 格式通过，{fields}"
                           for row in after["logs"]):
                        break
                    await asyncio.sleep(.02)
            for key in (SAMPLE, VERSION, "techCoreMotionState", "lastEventCommand", "globalLogisticsStatus"):
                require(before[key] == after[key], f"request changed {key}")
            await expect("assembly request leaves periodic sample unchanged", fixture, robot, count=2)
            first = packets[prior + 1]["at"]
            sent = other[COMMAND][-1]["at"]
            require(previous + .3 <= sent < first, "request not sufficiently offset between ticks")
            require(.8 <= first - previous <= 1.2, "request disturbed the next tick")
            checks[-1].update(requestOffset=sent - previous, tickInterval=first - previous)

        await command("set_tech_core_motion_state", status=2, remain_time_all=45)
        await silent("legacy tool without sample", 1)
        held, release = services.enter_context(delay_receipts(acks))
        await select(101)
        await save(ZERO)
        await silent("blue identity pending", 101, blocked=STATIC)
        await save(BLUE)
        await release(STATIC)
        await expect("latest blue sample only", BLUE, 101, count=3)
        await request_during_reports(101, BLUE)
        await select(1)
        await silent("red still unconfigured", 1)
        await save(RED)
        await command("set_tech_core_motion_state", status=1, remain_time_step=17)
        await command(EDIT, ok=False, sample={"status": 3}, **context(await state()))
        await expect("legacy edits and rejected alias leave red unchanged", RED, 1, count=3)
        await request_during_reports(1, RED)
        for fixture in (ZERO, ({"remain_time_all": 0}, "3800"), ({"remain_time_step": 0}, "4000"), EMPTY):
            await save(fixture)
            await expect("presence " + (fixture[1] or "empty"), fixture, 1)
        for key, value, raw in FIELDS:
            fixture = ({key: value}, raw)
            await save(fixture)
            await expect(key, fixture, 1)
        await save(None)
        await silent("red cleared", 1)
        await select(101)
        await expect("blue preserved", BLUE, 101)
        for robot in (3, 106):
            await select(robot)
            await command(EDIT, ok=False, sample=RED[0], **context(await state()))
            await silent("wrong seat rejected", robot)
        await select(1)
        await save(RED)
        await expect("red restored", RED, 1)

        # Reset to the same numeric seat and round. Deliver the obsolete receipts while
        # the new ones are still pending, then verify only the new sample is eligible.
        for topic in (GAME, STATIC):
            held.add(topic)
            await command("reset_all")
            await save(BLUE)
            await silent(f"reset pending {topic}", 1, blocked=topic)
            cutoff = time.monotonic()
            await command("reset_all")
            await save(EMPTY)
            await wait_for(lambda: any(a["topic"] == topic and a["held"] and a["at"] >= cutoff for a in acks))
            await release(topic, before=cutoff)
            await silent(f"obsolete {topic} acknowledged", 1, blocked=topic)
            await release(topic)
            await expect(f"current {topic} acknowledged", EMPTY, 1)
        await select(101)
        await silent("reset also cleared blue", 101)
        await save(BLUE)
        await expect("blue reconfigured", BLUE, 101)
        await command("set_round_config", total_rounds=3, current_round=2)
        await silent("round change clears blue", 101)
        await save(ZERO)
        await expect("explicit zeros in round two", ZERO, 101, round_id=2)

        generation = publisher.connection_generation
        publisher.client.reconnect_delay_set(min_delay=2, max_delay=2)
        publisher.client.socket().shutdown(socket.SHUT_RDWR)
        await wait_for(lambda: not publisher.connected)
        await command("set_round_config", total_rounds=3, current_round=3)
        await select(1)
        await save(RED)
        require(not publisher.connected, "offline edits did not finish in time")
        await wait_for(lambda: publisher.connected and publisher.connection_generation > generation)
        await expect("new seat and round after reconnect", RED, 1, count=3, round_id=3)
        await asyncio.to_thread(publisher.stop)
        check_stopped(publisher)
        await save(BLUE)
        await asyncio.sleep(1.1)
        require(peer.is_connected(), "observer disconnected during test")
        require(len(packets) == len(expected), "publication after stop")

    for port in ports:
        check_closed(port)
    require(not other["Event"], "sample or request triggered an event")
    require([(r["clientId"], r["hex"], r["qos"], r["retain"]) for r in other[COMMAND]]
            == [(OBSERVER, raw, 1, False) for raw, _ in REQUESTS.values()], "unexpected assembly request")
    for index, (row, received, (_, raw)) in enumerate(zip(packets, deliveries, expected, strict=True)):
        require(row["clientId"] == source and row["topic"] == TOPIC and row["qos"] == 0
                and not row["retain"] and row["hex"] == raw, f"wrong MQTT submission {index}: {row}")
        require(received == dict(topic=TOPIC, hex=raw, qos=0, retain=False), f"wrong delivery {index}: {received}")
    check_cpp(executable, deliveries, expected)
    return dict(passed=True, published=len(packets), received=len(deliveries), decoded=len(deliveries),
                qos=0, retain=False, checks=len(checks), intervals=[c["gaps"] for c in checks if c.get("gaps")],
                held=sum(a["held"] for a in acks), fixtureCommands=len(other[COMMAND]),
                autoReconnect=True, stopped=True, closedPorts=ports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-check", type=Path, required=True)
    executable = parser.parse_args().client_check.resolve(strict=True)
    run_publication_check("AT-046/047/061/062/063", "tech-core-motion-state-publish", lambda folder: verify(folder, executable))
