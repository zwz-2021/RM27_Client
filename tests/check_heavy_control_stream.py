"""AT-012/037/038/062/063. Follow fixed Qt streams to the real loopback simulator."""
import argparse
import asyncio
from collections import Counter
from functools import partial
import json
import subprocess
import sys

from check_custom_control_receive import TOPIC
from check_heavy_control_mqtt import control_service, qt_probe
from check_heavy_control_state import GAME
from check_heavy_seat import IDENTITY, check_connection
from check_mqtt_receive import ROOT, require
from simulator.protocol.rm27_base_pb2 import GameStatus, RobotStaticStatus
from simulator_publications import run_publication_check, wait_for
from static_limits import STATIC


SECOND = 1_000_000_000
MIN_GAP = (SECOND + 74) // 75
REFUSALS = ("等待本次身份或比赛状态", "仍在传输中", "距离上次写出")


def timing(ns):
    """Peak over all half-open one-second windows, including across phase changes."""
    gaps = [b - a for a, b in zip(ns, ns[1:])]
    require(gaps and min(gaps) >= 0 and ns[-1] > ns[0], "missing or unordered timestamps")
    left = peak = 0
    for right, stamp in enumerate(ns):
        while stamp - ns[left] >= SECOND:
            left += 1
        peak = max(peak, right - left + 1)
    return dict(count=len(ns), hz=round(len(gaps) * SECOND / (ns[-1] - ns[0]), 3),
                minGapNs=min(gaps), maxGapNs=max(gaps), peakIn1s=peak)


def validate_stream(report, tx, rx, callbacks):
    robot = report["robot"]
    phases, attempts, writes = report["phases"], report["attempts"], report["writesNs"]
    require([p["name"] for p in phases] == ["normal", "limit", "overload"], "missing input phase")
    require(all(a["seq"] == a["latest"] for a in attempts), f"{robot}: sent an obsolete sample")
    require(all(a["seq"] < b["seq"] and a["atNs"] < b["atNs"] for a, b in zip(attempts, attempts[1:])),
            f"{robot}: out-of-order attempts")
    accepted = [a for a in attempts if not a["error"]]
    for a in attempts:
        require(not a["error"] or any(reason in a["error"] for reason in REFUSALS), f"{robot}: {a}")
    counts = [len(rows) for rows in (accepted, writes, tx, rx, callbacks)]
    require(len(set(counts)) == 1, f"{robot}: accepted/write/broker in/out/received counts {counts}")
    for a, sent, delivered, seen in zip(accepted, tx, rx, callbacks, strict=True):
        # §2.2.2, field 1 with 60 bytes. The prefix identifies a test sample only.
        wire = "0a3c" + a["seq"].to_bytes(4, "big").hex() + "00ff807f" * 14
        require(sent["topic"] == TOPIC and sent["clientId"] == str(robot) and
                all(r["hex"] == wire and r["qos"] == 0 and not r["retain"] for r in (sent, delivered, seen)),
                f"{robot}: altered or misrouted sample {a['seq']}")
    completed = timing(writes)
    require(completed["minGapNs"] >= MIN_GAP and completed["peakIn1s"] <= 75,
            f"{robot}: write rate exceeded, {completed}")
    # A queue could space out writes even after accepting a later sample
    # too early. Compare each submission report with the preceding write.
    min_after_write = min(a["atNs"] - prior for a, prior in zip(accepted[1:], writes[:-1], strict=True))
    require(min_after_write >= MIN_GAP, f"{robot}: next submission too early ({min_after_write} ns)")
    start, end = report["stall"]
    require(phases[-1]["startNs"] < start <= end - 100_000_000 < end < phases[-1]["endNs"] and
            not any(start < a["atNs"] < end for a in attempts) and
            any(a["seq"] >= phases[-1]["first"] and a["atNs"] <= start for a in accepted) and
            any(a["atNs"] >= end for a in accepted), f"{robot}: missing stall or recovery")

    # Only Paho completions are the sender clock. Receive loops can batch observations.
    clocks = {"writes": writes, "brokerIn": [round(r["at"] * SECOND) for r in tx],
              "brokerOut": [round(r["at"] * SECOND) for r in rx],
              "simulator": [r["atNs"] for r in callbacks]}
    stats = {}
    last = offset = 0
    for phase in phases:
        name, first, stop = phase["name"], phase["first"], phase["last"]
        size = stop - first + 1
        duration = phase["endNs"] - phase["startNs"]
        require(first == last + 1 and duration >= 2 * SECOND, f"{robot}: incomplete phase {phase}")
        group = [a for a in attempts if first <= a["seq"] <= stop]
        rejected = Counter(a["error"] for a in group if a["error"])
        count = len(group) - sum(rejected.values())
        hz = round(size * SECOND / duration, 3)
        if name == "overload":
            require(size > 4 * len(group), f"{robot}: missing overload or coalescing")
        else:
            target = 25 if name == "normal" else 75
            require(abs(hz - target) < target * .2, f"{robot}: unexpected input rate {hz} for {name}")
        require(count >= (30 if name == "normal" else 100), f"{robot}: too few writes in {name}")
        section = slice(offset, offset + count)
        stats[name] = dict(inputs=size, inputHz=hz, coalesced=size - len(group), rejected=rejected,
                           **{key: timing(clock[section]) for key, clock in clocks.items()})
        offset += count
        last = stop
    require(1 <= attempts[0]["seq"] and attempts[-1]["seq"] == last and offset == len(writes),
            f"{robot}: unexpected sample or final input was never handled")
    return dict(robot=robot, phases=stats, completed=completed, minReportAfterWriteNs=min_after_write,
                received=len(callbacks),
                rejected=len(attempts) - len(accepted), undelivered=len(accepted) - len(callbacks))


def playing(wire):
    game = GameStatus.FromString(bytes.fromhex(wire))
    return (game.current_round == 1 and game.current_stage == 4 and game.HasField("is_paused")
            and not game.is_paused)


def matching(wire, robot):
    return RobotStaticStatus.FromString(bytes.fromhex(wire)).robot_id == robot


async def run_seat(directory, configuration, robot, link):
    binary, env = qt_probe(configuration, "RM27_HeavyControlStreamCheck.exe")
    client = str(robot)
    output = directory / f"sender-{robot}.json"
    with output.open("wb") as sender, output.with_suffix(".log").open("wb") as errors:
        process = await asyncio.create_subprocess_exec(
            str(binary), "--port", str(link.port), "--robot-id", client, stdout=sender, stderr=errors, cwd=ROOT,
            env=env, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        try:
            require(await asyncio.wait_for(process.wait(), 30) == 0, f"{client}: check {errors.name}")
        finally:
            if process.returncode is None:
                process.kill()
                await process.wait()
    report = json.loads(output.read_bytes())
    require(report["robot"] == robot, f"wrong report for {client}")
    own = [r for r in link.rows if r["clientId"] == client]
    check_connection(own, client)
    require(len({r["connection"] for r in own if r["kind"] != "connect"}) == 1,
            f"{client}: different status and control connections")
    for topic, minimum in ((GAME, 40), (STATIC, 8)):
        packets = [r["hex"] for r in own if r["kind"] == "broker-publish" and r["topic"] == topic]
        require(len(packets) >= minimum, f"{client}: too few {topic} updates")
        require(all(playing(w) if topic == GAME else matching(w, robot) for w in packets),
                f"{client}: unexpected {topic}")
    return report


async def exercise(directory, *, configuration):
    stats = []
    async with control_service(directory) as link:
        rows, callbacks, source = link.rows, link.callbacks, link.source
        await link.command("set_match_stage", stage=4, expected_round=1)
        for robot in IDENTITY:
            # Let the simulator drive both the selected identity and the game.
            mark = len(rows)
            await link.command("set_current_robot", robot_id=robot)
            before = await link.state()
            require(before["currentRobotId"] == robot, "console did not select the requested robot")
            for topic in (GAME, STATIC):
                await wait_for(lambda: any(
                    r["kind"] == "client-publish" and r["clientId"] == source and r["topic"] == topic
                    and (playing(r["hex"]) if topic == GAME else matching(r["hex"], robot))
                    for r in rows[mark:]))
            start, offset = len(rows), len(callbacks)
            report = await run_seat(directory, configuration, robot, link)
            await wait_for(lambda: len(callbacks) - offset >= len(report["writesNs"]))
            tx = [r for r in rows[start:] if r["kind"] == "client-publish" and r["clientId"] != source]
            rx = [r for r in rows[start:] if r["kind"] == "broker-publish" and r["topic"] == TOPIC]
            require(all(r["clientId"] == source for r in rx), "unexpected CustomControl recipient")
            stats.append(validate_stream(report, tx, rx, callbacks[offset:]))
            after = await link.state()
            for key in ("currentRobotId", "robotStaticStatus", "robotDynamicStatus"):
                require(before[key] == after[key], f"uplink changed {key}")

    connects = [r["clientId"] for r in rows if r["kind"] == "connect"]
    require(connects == [source, *map(str, IDENTITY)], f"unexpected connections: {connects}")
    total = sum(s["received"] for s in stats)
    require(len(callbacks) == sum(r["kind"] == "client-publish" and r["clientId"] != source for r in rows)
            == sum(r["kind"] == "broker-publish" and r["topic"] == TOPIC for r in rows) == total,
            "extra activity outside streams")
    sys.stdout.flush()
    messages = [s for s in (directory / "service.log").read_text(encoding="utf-8").splitlines()
                if s.startswith(("MQTTPublisher: CustomControl ", "MQTTPublisher: 拒绝 CustomControl"))]
    require(messages == ["MQTTPublisher: CustomControl 格式通过，data 为 60 字节"] * total,
            f"unexpected simulator log for {total} samples")
    return dict(passed=True, configuration=configuration, samples=total,
                rejected=sum(s["rejected"] for s in stats), seats=stats, closedPorts=link.ports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    run_publication_check("AT-012/037/038/062/063", "heavy-control-stream",
                          partial(exercise, **vars(parser.parse_args())))
