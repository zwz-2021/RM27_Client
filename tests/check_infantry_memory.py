"""AT-066. Compare a red 3 window with/without status traffic and with/without control reads."""
import argparse
import asyncio
from collections import Counter
from contextlib import AsyncExitStack, redirect_stderr, redirect_stdout
from datetime import datetime
import json
import logging
import socket
import time
import traceback
import uuid

from amqtt.broker import Broker

from check_hevc_decode import json_file
from check_mqtt_receive import INFANTRY_TOPICS, ROOT, require
from check_robot_module_status import console_service
from check_udp_receive import open_window
from live_resources import measure, schedule, summarize
from live_udp import live_udp_port


CASES = ("idle", "idle-once", "idle-read", "status", "status-once", "status-read")


def query_offsets(case, seconds):
    require(case in CASES, "Unknown condition")
    times = schedule(seconds)
    if case.endswith("-once"):
        return [0]
    return list(times[:-1]) if case.endswith("-read") else []


def summarize_reads(samples, observations, offsets, game_only):
    require([r["offset"] for r in observations] == offsets, "Missing or unexpected UI reads")
    spans = {a["offset"]: (a["at"], b["requestedAt"]) for a, b in zip(samples, samples[1:])}
    durations = []
    for n, row in enumerate(observations, 1):
        # Measurements bracket a query. Neither sample time is the time the controls were read.
        start, end = spans[row["offset"]]
        require(start <= row["requestedAt"] <= row["at"] <= end, "Query outside its process samples")
        durations.append(row["at"] - row["requestedAt"])
        if game_only:
            query = row["labelQuery"]
            require(query["productPid"] == samples[0]["productPid"] and query["hwnd"] == samples[0]["hwnd"],
                    "Read labels from the wrong client")
            require(query["totalQueries"] == n, "Unexpected label read count")
    return {"readsDuringMeasurement": len(durations),
            "longestReadMs": round(1000 * max(durations), 3) if durations else None}


async def ready(packets, active):
    # Checking the broker instead of the UI avoids enabling accessibility in
    # the untouched window. Both kinds of client subscribe to the same topics.
    async with asyncio.timeout(15):
        while True:
            rows = [r for r in packets if r["clientId"] == "3"]
            confirmed = sum(len(r["codes"]) for r in rows if r["kind"] == "suback")
            topics = {r["topic"] for r in rows if r["kind"] == "broker-publish"}
            if confirmed == len(INFANTRY_TOPICS) and (not active or {"GameStatus", "RobotStaticStatus"} <= topics):
                return
            await asyncio.sleep(.1)


def traffic(packets, start, end, active):
    rows = [r for r in packets if r["clientId"] == "3"]
    require(sum(r["kind"] == "connect" for r in rows) == 1, "Expected one infantry connection")
    require(not any(r["kind"] == "client-publish" for r in rows), "Unexpected infantry publication")
    subs = [r for r in rows if r["kind"] == "subscribe"]
    require(sorted(tuple(pair) for r in subs for pair in r["topics"]) == sorted((t, 1) for t in INFANTRY_TOPICS),
            "Unexpected infantry subscriptions")
    acks = [(r["id"], r["codes"]) for r in rows if r["kind"] == "suback"]
    require(sorted(acks) == sorted((r["id"], [1] * len(r["topics"])) for r in subs),
            "Incomplete infantry SUBACK")
    deliveries = [r for r in rows if r["kind"] == "broker-publish"]
    seen = [r for r in deliveries if start <= r["at"] <= end]
    counts = Counter(r["topic"] for r in seen)
    if active:
        times = [start] + [r["at"] for r in seen if r["topic"] == "GameStatus"] + [end]
        gaps = [b - a for a, b in zip(times, times[1:])]
        require(counts["RobotStaticStatus"] and counts["RobotDynamicStatus"] and counts["GameStatus"]
                and min(gaps) >= 0 and max(gaps) < 1, f"Missing or stale simulated traffic: {counts}")
    else:
        require(not deliveries, "Silent control received a publish")
    return {"deliveries": counts, "clientBusinessPublishes": 0, "subscriptions": len(INFANTRY_TOPICS)}


async def verify(configuration, evidence, case, seconds, *, game_only=False):
    queries = query_offsets(case, seconds)
    active = case.startswith("status")
    observations = []

    async def snapshot(window, offset):
        if offset not in queries:
            return
        requested = time.monotonic()
        view = await window.action("gameSnapshot" if game_only else "snapshot")
        row = {"offset": offset, "requestedAt": requested, "at": time.monotonic()}
        row.update({k: view.get(k) for k in ("connectionValue", "gameSummary", "identityValue")})
        if game_only:
            row["labelQuery"] = view["labelQuery"]
        with (evidence / "queries.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps(row, ensure_ascii=False) + "\n")
        require(row["connectionValue"] == "订阅就绪", f"Window not ready at {offset} seconds: {row}")
        observations.append(row)

    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 "check_mqtt_receive.RecoveryPacketLog": {}}})
    packets = broker.plugins_manager.get_plugin("RecoveryPacketLog").packets
    with live_udp_port() as udp:
        async with AsyncExitStack() as services:
            services.callback(json_file, evidence / "broker.json", packets)
            await broker.start()
            services.push_async_callback(broker.shutdown)
            mqtt = broker._servers["default"].instance.sockets[0].getsockname()[1]
            ports = {"mqtt": mqtt}
            if active:
                url, command, _ = await services.enter_async_context(console_service(mqtt))
                await command("set_current_robot", robot_id=3)
                ports["web"] = int(url.rsplit(":", 1)[-1])
            title = "RM27 resources " + uuid.uuid4().hex
            config = evidence / "infantry.json"
            json_file(config, {"mode": "simulation", "seat": "infantry", "window": {"title": title},
                               "mqtt": {"host": "127.0.0.1", "port": mqtt, "robotId": 3},
                               "video": {"bindAddress": "127.0.0.1", "port": udp}})
            async with open_window(config, title, configuration) as window:
                await ready(packets, active)
                if active:
                    await command("start")
                samples = await measure(window, evidence, seconds, snapshot if queries else None)
                # This first UI check in the untouched group is after the last measurement.
                fields = ({"identityValue": "^ID 3 · 步兵$", "gameSummary": "局号 1"}
                          if active else {"identityValue": "^—$", "gameSummary": "^尚未收到本会话的数据。"})
                view = await window.observe("after measurement", connectionValue="^订阅就绪$", **fields)
                if not active and "gameValue" in view:
                    require(view["gameValue"] == "—", "Unexpected stage on the silent control")
                await window.action("stopButton")
                await window.observe("stopped", connectionValue="^已停止$")

    for port in ports.values():
        with socket.socket() as probe:
            probe.settimeout(1)
            require(probe.connect_ex(("127.0.0.1", port)) != 0, f"Listener remained on {port}")
    receipt = json.loads((evidence / "closed.json").read_bytes())
    exe = ROOT / "build" / ("local-" + configuration.lower()) / "bin" / "RM27_Client.exe"
    usage = summarize(samples, receipt, exe, seconds)
    reads = summarize_reads(samples, observations, queries, game_only)
    client_log, = evidence.glob("client-*.jsonl")
    records = [json.loads(line) for line in client_log.read_bytes().splitlines()]
    require(client_log.stem.endswith(f"-{receipt['productPid']}") and records[-1]["event"] == "client.stop",
            "No normal shutdown for this PID")
    video = [r for r in records if r["event"] in ("video.bound", "video.bind_failed", "video.stopped")]
    require([r["event"] for r in video] == ["video.bound", "video.stopped"]
            and f"127.0.0.1:{udp} ·" in video[0]["detail"] and video[1]["detail"] == "有效包 0 · 丢弃 0",
            "Invalid video control: expected the configured receiver and no video traffic")
    return {"resources": usage, **reads, "exitMs": receipt["exitMs"],
            "releasedPorts": {**ports, "udp": udp},
            **traffic(packets, samples[0]["at"], samples[-1]["at"], active)}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    parser.add_argument("--case", choices=CASES, required=True)
    parser.add_argument("--seconds", type=int, default=360)
    parser.add_argument("--game-only", action="store_true", help="Read only the five match labels during measurement")
    args = parser.parse_args()
    directory = ROOT / "logs" / datetime.now().strftime(f"check-infantry-memory-{args.case}-%Y%m%d-%H%M%S-%f")
    directory.mkdir(parents=True)
    print(f"Memory evidence: {directory}", flush=True)
    logging.basicConfig(level=logging.ERROR)
    result = {"passed": False, **vars(args)}
    try:
        with (directory / "service.log").open("w", encoding="utf-8") as log, redirect_stdout(log), redirect_stderr(log):
            result.update(asyncio.run(verify(args.configuration, directory, args.case, args.seconds,
                                             game_only=args.game_only)))
        result["passed"] = True
        print("PASS", args.case, result["resources"]["privateBytes"])
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"])
    json_file(directory / "summary.json", result)
    raise SystemExit(0 if result["passed"] else 1)
