"""AT-066/016. Follow one unaccelerated simulation round through the next preparation."""
import argparse
import asyncio
from contextlib import AsyncExitStack, redirect_stderr, redirect_stdout
from dataclasses import asdict
from datetime import datetime
import json
import logging
import math
from pathlib import Path
import re
import socket
import time
import traceback
import uuid

from amqtt.broker import Broker

from check_hevc_decode import json_file
from check_mqtt_receive import INFANTRY_LABEL, ROOT, require
from check_outpost_stopped import simulator_page
from check_robot_module_status import console_service
from check_udp_receive import open_window
from live_udp import live_udp_port
from simulator.protocol.rm27_base_pb2 import GameStatus
from video_match_clock import SETTLED, STAGES, game_at
from video_status_replay import check_acknowledgements


# One ordinary best-of-three series. Blue has greater control, red greater damage.
TOPIC = "GameStatus"
LENGTHS = {stage: length for stage, (_, length, _) in STAGES.items()}
WAITING = dict(game_at(0), current_stage=0, stage_countdown_sec=300)
RESULT = game_at(SETTLED)
FIRST = [game_at(tick) for tick in range(SETTLED)]
NEXT = [game_at(tick, 2) for tick in range(LENGTHS[1])]


def check_clock(rows):
    """Only collapse consecutive identical 5 Hz samples. Keep every transition and its first time."""
    expected = [WAITING, *FIRST, RESULT, *NEXT]
    ticks = []
    last_at = None
    longest = 0
    samples = 0
    previous = None
    for row in rows:
        at = row["at"]
        require(type(at) in (int, float) and math.isfinite(at), "Invalid observation time")
        if last_at is not None:
            gap = at - last_at
            require(0 <= gap < 1, f"GameStatus clock reversal or stale interval: {gap} s")
            longest = max(longest, gap)
        last_at = at
        samples += 1
        message = GameStatus.FromString(bytes.fromhex(row["hex"]))
        game = {name: getattr(message, name) if message.HasField(name) else None for name in WAITING}
        if game == previous:
            continue
        index = len(ticks)
        require(index < len(expected), "Unexpected state beyond the next preparation")
        require(game == expected[index], f"Transition {index}: expected {expected[index]}, got {game}")
        ticks.append(at)
        previous = game
    require(len(ticks) >= 1 + len(FIRST) + 1 + 3, f"Truncated clock after {len(ticks)} transitions")

    # As in check_game_status, compare first Broker receipts. Allow two nominal
    # publish intervals for alignment to the 5 Hz source and local jitter.
    durations = {}
    offset = 1
    peak = 0
    for stage, length in LENGTHS.items():
        start = ticks[offset]
        for elapsed in range(1, length + 1):
            actual = ticks[offset + elapsed] - start
            error = abs(actual - elapsed)
            require(error <= 0.4, f"Stage {stage}, second {elapsed} arrived at {actual:.3f} s")
            peak = max(peak, error)
        offset += length
        durations[stage] = round(ticks[offset] - start, 6)
    return {"received": samples, "timedSeconds": len(FIRST), "stageSeconds": durations,
            "firstReceiptMaxErrorMs": round(peak * 1000, 3), "maxIntervalMs": round(longest * 1000, 3),
            "nextPreparationSeconds": len(ticks) - offset - 1, "settledAt": ticks[offset],
            "verifiedThrough": ticks[offset + 3]}


async def follow_match(browser, window, command, state, evidence):
    from check_game_status import Game, NO_SAMPLE, SETTLEMENT, STAGE_LABELS, WEB_STAGE_LABELS

    web_names = {**WEB_STAGE_LABELS, 0: "未开始比赛", SETTLEMENT: "比赛结算中"}
    ready = {"snapshot_action": "gameSnapshot", "connectionValue": "^订阅就绪$", "identityValue": "^ID 3 · 步兵$"}
    await window.observe("initial red infantry identity", **ready, seatLabel=re.escape(INFANTRY_LABEL))
    checks = []

    async def checkpoint(expected, label, *, screenshot=None):
        sample = Game(**expected)
        stage = sample.current_stage
        settlement = ("蓝方胜", "控制度") if stage == SETTLEMENT else None

        async def api():
            async with asyncio.timeout(8):
                while Game.from_api((await state())["gameStatus"]) != sample:
                    await asyncio.sleep(.1)

        async with asyncio.TaskGroup() as readers:
            readers.create_task(api())
            readers.create_task(browser("game-status", {
                "action": "read", "stage": web_names[stage], "currentRound": sample.current_round,
                "totalRounds": sample.total_rounds, "red": sample.red_score, "blue": sample.blue_score,
                "remaining": sample.stage_countdown_sec, "elapsed": sample.stage_elapsed_sec,
                "paused": sample.is_paused, "screenshot": screenshot}))
            readers.create_task(window.observe(label, **ready, gameValue=f"^{STAGE_LABELS[stage]}$",
                                               gameSummary=sample.ui_summary(settlement)))
        if settlement:
            await browser("game-status", {"action": "settlement-read", "winner": "蓝方胜利", "reason": "控制度"})
        checks.append({"step": label, "sample": asdict(sample), "observedBy": time.monotonic(),
                       "process": await window.action("processSample")})
        json_file(evidence / "steps.json", checks)

    await checkpoint(WAITING, "before preparation")
    # These are the only stage commands. Do not set time, fast-forward or inject a publication.
    start = time.monotonic()
    await command("start")
    await browser("game-status", {"action": "settlement-totals",
                                  "totals": {"red": {"control": 6, "damage": 50},
                                             "blue": {"control": 10, "damage": 0}}})
    for offset in (5, 60, 120, 177, 186, 197, 202, *range(230, 620, 30), 617):
        await asyncio.sleep(max(0, start + offset - 2 - time.monotonic()))
        label = f"round 1, second {offset}"
        capture = str(offset) if offset in (5, 186, 197, 202, 617) else None
        await checkpoint(FIRST[offset], label, screenshot=capture)

    await checkpoint(RESULT, "timeout settled by control", screenshot="settled")
    await command("start")
    await checkpoint(NEXT[2], "round 2 keeps the score and clears the result", screenshot="next")
    await window.action("stopButton")
    stopped = await window.observe("stop clears game state", snapshot_action="gameSnapshot",
                                   connectionValue="^已停止$", **NO_SAMPLE)
    last = stopped["labelQuery"]
    require(all(row["process"]["productPid"] == last["productPid"] and row["process"]["hwnd"] == last["hwnd"]
                for row in checks), "Process changed between match observations")
    return len(checks), last


def check_packets(packets):
    """Offline check for a single clean red 3 connection. No claim about the UI or its subscriptions."""
    rows = [p for p in packets if p["clientId"] == "3"]
    require(all(type(r.get("connection")) is int and r["connection"] == 1 for r in rows),
            "Unexpected infantry session")
    times = [r["at"] for r in rows]
    require(all(type(t) in (int, float) and math.isfinite(t) for t in times)
            and all(a <= b for a, b in zip(times, times[1:])), "Invalid or reversed session time")
    require([r["kind"] for r in rows if r["kind"] in ("connect", "disconnect", "closed")]
            == ["connect", "disconnect", "closed"], "Incomplete MQTT shutdown")
    require(rows[0]["kind"] == "connect" and rows[-2]["kind"] == "disconnect" and rows[-1]["kind"] == "closed",
            "Traffic outside the connected session")
    require(not any(r["kind"] == "client-publish" for r in rows), "Unexpected infantry publication")
    sent = [r for r in packets if r["kind"] == "client-publish" and r["topic"] == TOPIC]
    received = [r for r in rows if r["kind"] == "broker-publish" and r["topic"] == TOPIC]
    require(sent and received and all(type(r["qos"]) is int and r["qos"] == 1 and r["retain"] is False
                                      for r in sent + received),
            "Missing GameStatus or wrong publishing flags")
    clock = check_clock(received)
    acks = check_acknowledgements(rows, -math.inf, clock["verifiedThrough"])
    counts = {"acked": sum(r["kind"] == "client-puback" for r in rows)}
    if acks["unconfirmedOutsidePlayback"]:
        counts["before-disconnect"] = acks["unconfirmedOutsidePlayback"]
    return dict(clock=clock, publications=len(sent), deliveryCounts=counts)


def check_wire(packets, evidence):
    from check_mqtt_receive import check_connections

    reports = {}
    try:
        report = check_connections(reports, "match", packets, {"3": 1}, infantry_connections={("3", 1)})
    finally:
        json_file(evidence / "acknowledgements.json", reports)
    session, = report["connections"]
    require(session["disconnectAt"] is not None and session["closedAt"] is not None, "Incomplete MQTT shutdown")
    result = check_packets(packets)
    require(result["deliveryCounts"] == report["counts"], "Independent delivery counts disagree")
    return {**result, "subscriptions": session["subscriptions"],
            "clientBusinessPublishes": session["businessPublishes"]}


async def verify(configuration, evidence):
    # The full test needs the matching workspace's clock, verdict controls and MQTT observer.
    # Check before launching any service. Never silently fall back to the offline test.
    import check_mqtt_receive as mqtt
    require((ROOT / "tests/check_game_status.py").is_file()
            and all(hasattr(mqtt, name) for name in ("check_connections", "ConnectionPacketLog"))
            and "settlement-totals" in (ROOT / "tests/robot_status_form.cjs").read_text(encoding="utf-8"),
            "Live match requires the matching GameStatus, settlement web driver and MQTT session checks. "
            "Use --broker-log for offline clock and receipt verification.")
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 "check_mqtt_receive.ConnectionPacketLog": {}}})
    packets = broker.plugins_manager.get_plugin("ConnectionPacketLog").packets
    with live_udp_port() as udp, (evidence / "service.log").open("w", encoding="utf-8") as log, \
            redirect_stdout(log), redirect_stderr(log):
        async with AsyncExitStack() as services:
            services.callback(json_file, evidence / "broker.json", packets)
            await broker.start()
            services.push_async_callback(broker.shutdown)
            mqtt = broker._servers["default"].instance.sockets[0].getsockname()[1]
            url, command, state = await services.enter_async_context(console_service(mqtt))
            await command("set_current_robot", robot_id=3)
            title = "RM27 timed match " + uuid.uuid4().hex
            config = evidence / "infantry.json"
            json_file(config, {"mode": "simulation", "seat": "infantry", "window": {"title": title},
                               "mqtt": {"host": "127.0.0.1", "port": mqtt, "robotId": 3},
                               "video": {"bindAddress": "127.0.0.1", "port": udp}})
            async with (simulator_page(url, evidence, 3, True) as browser,
                        open_window(config, title, configuration) as window):
                count, query = await follow_match(browser, window, command, state, evidence)

    web = int(url.rsplit(":", 1)[-1])
    for port in (mqtt, web):
        with socket.socket() as probe:
            probe.settimeout(1)
            require(probe.connect_ex(("127.0.0.1", port)) != 0, f"Port {port} still listening")
    receipt = json.loads((evidence / "closed.json").read_bytes())
    require(query["productPid"] == receipt["productPid"], "Label reads did not belong to the closed client")
    client_log, = evidence.glob("client-*.jsonl")
    records = [json.loads(line) for line in client_log.read_bytes().splitlines()]
    require(client_log.stem.endswith(f"-{receipt['productPid']}") and records[-1]["event"] == "client.stop",
            "Missing normal stop for this window")
    video = [r for r in records if r["event"] in ("video.bound", "video.stopped", "video.bind_failed")]
    require([r["event"] for r in video] == ["video.bound", "video.stopped"]
            and f"127.0.0.1:{udp} ·" in video[0]["detail"], "Unexpected video session")
    return {**check_wire(packets, evidence), "sharedObservations": count, "exitMs": receipt["exitMs"],
            "labelQuery": query, "releasedPorts": {"udp": udp, "mqtt": mqtt, "web": web}}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    parser.add_argument("--broker-log", type=Path, help="Check only the recorded clock and deliveries in broker.json")
    args = parser.parse_args()
    if args.broker_log:
        print(json.dumps(check_packets(json.loads(args.broker_log.read_bytes())), indent=2))
        raise SystemExit(0)
    directory = ROOT / "logs" / datetime.now().strftime("check-timed-match-%Y%m%d-%H%M%S-%f")
    directory.mkdir(parents=True)
    print(f"AT-066 evidence: {directory}", flush=True)
    logging.basicConfig(level=logging.ERROR)
    result = {"passed": False, "configuration": args.configuration}
    try:
        result.update(asyncio.run(verify(args.configuration, directory)))
        result["passed"] = True
        print("PASS: timed match, automatic settlement and next preparation.")
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"])
    json_file(directory / "summary.json", result)
    raise SystemExit(0 if result["passed"] else 1)
