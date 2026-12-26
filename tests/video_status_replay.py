"""Verify simultaneous status delivery and a finite simulator recording in one infantry window."""
import asyncio
from collections import Counter, defaultdict, deque
from contextlib import asynccontextmanager
import json
from pathlib import Path
import re
import socket
import time
from unittest.mock import patch

from check_infantry_memory import traffic
from check_mqtt_receive import INFANTRY_LABEL, INFANTRY_TOPICS, RecoveryPacketLog, require
from check_robot_module_status import console_service
from simulator.protocol.rm27_base_pb2 import GameStatus, RobotStaticStatus
from simulator.server import app


class ReplayPacketLog(RecoveryPacketLog):
    """Observe both hops separately. The local broker can change the effective QoS."""

    async def on_mqtt_packet_sent(self, *, packet, session=None):
        from amqtt.mqtt.packet import PUBACK
        if packet.fixed_header.packet_type == PUBACK:
            self.packets.append(dict(at=time.monotonic(), clientId=session.client_id,
                                     kind="broker-puback", id=packet.variable_header.packet_id))
        else:
            await super().on_mqtt_packet_sent(packet=packet, session=session)

    def _record(self, row, session, packet):
        if row["kind"] == "broker-publish":
            row.update(qos=packet.qos, id=packet.variable_header.packet_id,
                       retain=bool(packet.retain_flag), dup=bool(packet.dup_flag))
        elif row["kind"] == "client-publish":
            row.update(hex=packet.payload.data.hex(), id=packet.variable_header.packet_id,
                       dup=bool(packet.dup_flag))
        super()._record(row, session, packet)


def preparation(tick):
    require(type(tick) is int and 0 <= tick < 180, f"Not a preparation tick: {tick}")
    return dict(current_round=1, total_rounds=3, red_score=0, blue_score=0, current_stage=1,
                stage_countdown_sec=180 - tick, stage_elapsed_sec=tick, is_paused=False,
                game_result=255, end_reason=255)


def clock_tick(row):
    message = GameStatus.FromString(bytes.fromhex(row["hex"]))
    for field, value in preparation(message.stage_elapsed_sec).items():
        require(message.HasField(field) and getattr(message, field) == value,
                f"Unexpected {field} during video playback: {row}")
    return message.stage_elapsed_sec


def display_matches(view, tick):
    expected = (rf"局号 1 / 3\s+·\s+比分 红 0 : 蓝 0\s+"
                rf"剩余 {180 - tick} 秒\s+·\s+已过 {tick} 秒\s+·\s+暂停 否")
    # The earlier client also shows a fixed explanatory line in this field.
    note = r"(?:\s+结算结果仅在收到结算阶段时展示；时间与比分按报文显示。)?"
    return (view["connectionValue"] == "订阅就绪" and view["seatLabel"] == INFANTRY_LABEL
            and view["identityValue"] == "ID 3 · 步兵" and view["gameValue"] == "准备阶段"
            and re.fullmatch(expected + note, view["gameSummary"] or "") is not None)


def check_acknowledgements(rows, start, end, *, upstream=False):
    # One clean connection per side. Reuse of an ID after its ACK is legal.
    connections = [r for r in rows if r["kind"] == "connect"]
    require(len(connections) == 1 and connections[0]["cleanSession"], "Expected one clean MQTT connection")
    publish, ack = ("client-publish", "broker-puback") if upstream else ("broker-publish", "client-puback")
    pending = {}
    confirmed = Counter()
    qos0 = Counter()
    for row in rows:
        if row["kind"] == publish:
            number = row["id"]
            require(type(row["qos"]) is int and row["qos"] in (0, 1) and not (row["retain"] or row["dup"]),
                    f"Unexpected publication in ordinary playback: {row}")
            if row["qos"] == 0:
                require(number is None, f"QoS 0 publication with an ID: {row}")
                if start <= row["at"] <= end:
                    qos0[row["topic"]] += 1
                continue
            require(type(number) is int and 1 <= number <= 65535 and number not in pending,
                    f"Ambiguous delivery ID: {row}")
            pending[number] = row
        elif row["kind"] == ack:
            require(type(row["id"]) is int, f"Invalid PUBACK: {row}")
            delivery = pending.pop(row["id"], None)
            require(delivery is not None and delivery["at"] <= row["at"], f"Unpaired PUBACK: {row}")
            if start <= delivery["at"] <= end:
                confirmed[delivery["topic"]] += 1
    require(not any(start <= p["at"] <= end for p in pending.values()), "Unconfirmed delivery during playback")
    return dict(confirmedByTopic=confirmed, qos0ByTopic=qos0, unconfirmedOutsidePlayback=len(pending))


def check_sources(packets, rows, start, end):
    publishers = {p["clientId"] for p in packets if p["kind"] == "client-publish"}
    require(len(publishers) == 1, "Expected one simulator publisher")
    source = [p for p in packets if p["clientId"] in publishers]
    report = check_acknowledgements(source, start, end, upstream=True)
    available = defaultdict(deque)
    for p in source:
        if p["kind"] == "client-publish":
            available[p["topic"]].append(p)
    conversions = Counter()
    for row in rows:
        if row["kind"] != "broker-publish" or not start <= row["at"] <= end:
            continue
        topic = row["topic"]
        require(topic in INFANTRY_TOPICS, f"Unexpected infantry delivery: {topic}")
        # Take each matching publication once, in topic order. Boundary messages
        # published before playback can still reach Qt inside the interval.
        queue = available[topic]
        while queue and (queue[0]["at"] < row["at"] - 1 or queue[0]["hex"] != row["hex"]):
            queue.popleft()
        require(queue and queue[0]["at"] <= row["at"], f"No matching simulator publication: {topic}")
        sent = queue.popleft()
        if sent["qos"] != row["qos"]:
            conversions[topic] += 1
        if topic == "GameStatus":
            require(sent["qos"] == row["qos"] == 1, "Wrong clock QoS")
        elif topic == "RobotStaticStatus":
            identity = RobotStaticStatus.FromString(bytes.fromhex(row["hex"]))
            require(identity.robot_id == identity.robot_type == 3, "Not the red 3 infantry identity")
    return dict(simulatorPublish=report, changedQosByTopic=conversions)


def check_clock(clock):
    first = None
    previous = None
    peak = 0
    peak_tick = None
    for row in clock:
        tick = clock_tick(row)
        if previous is not None:
            require(tick in (previous, previous + 1), f"Clock jumped from {previous} to {tick}")
            if tick != previous:
                # The first observed second may already be part-way through.
                if first is None:
                    first = tick, row["at"]
                error = abs((row["at"] - first[1]) - (tick - first[0]))
                if error > peak:
                    peak, peak_tick = error, tick
        previous = tick
    require(first is not None, "Clock did not advance during the recording")
    gaps = [b["at"] - a["at"] for a, b in zip(clock, clock[1:])]
    # Keep the complete observations on a drift failure. check_pacing applies
    # this test alongside video cadence and latency, before rounding.
    return dict(firstSecond=clock_tick(clock[0]), lastSecond=previous,
                clockWithinLimit=peak <= .4, maxClockErrorSecond=peak_tick,
                maxClockErrorMs=round(peak * 1000, 3), maxIntervalMs=round(max(gaps) * 1000, 3))


def check_status(packets, samples, start, end, sent, receipt, *, records):
    require(0 < start < end and sent > 0, "Missing frame interval")
    report = traffic(packets, start, end, True)
    rows = [p for p in packets if p["clientId"] == "3"]
    report.update(check_acknowledgements(rows, start, end))
    report.update(check_sources(packets, rows, start, end))
    games = [p for p in rows if p["kind"] == "broker-publish" and p["topic"] == "GameStatus"]
    clock = [p for p in games if start <= p["at"] <= end]
    report.update(check_clock(clock))
    require([s["phase"] for s in samples] == ["before", "quarter", "middle", "three quarters", "after"],
            "Incomplete video and status observations")
    require(receipt["observation"] == "closed" and receipt["productPid"] > 0, "Missing client receipt")
    last_query = 0
    hwnd = samples[0]["view"]["labelQuery"]["hwnd"]
    for i, s in enumerate(samples):
        request, at = s["requestedAt"], s["at"]
        view, game = s["view"], s["game"]
        query = view["labelQuery"]
        tick = game["stage_elapsed_sec"]
        require(game == preparation(tick) and display_matches(view, tick), "Window and API disagree")
        require(query["productPid"] == receipt["productPid"] and query["hwnd"] == hwnd and hwnd
                and query["totalQueries"] > last_query, "Different or reused Qt observation")
        last_query = query["totalQueries"]
        require(request <= at and (not i or samples[i - 1]["at"] <= request), "Reversed observation")
        require(any(clock_tick(p) == tick for p in reversed(games)
                    if request - 1 < p["at"] <= at and p["hex"] == s["expectedHex"]), "No matching live clock")
        if i == 0:
            require(at <= start and s["sent"] == 0, "Already streaming at the baseline")
        elif i == 4:
            require(end <= request and s["sent"] == sent, "Missing final frame or stop observation")
        else:
            require(start <= request <= at <= end and samples[i - 1]["sent"] < s["sent"] < sent,
                    "Not a live observation inside the frame interval")
            require(abs(4 * s["sent"] - i * sent) * 2 <= sent, "Missed the intended quarter of playback")
        video = s["video"]
        require(video["is_streaming"] is (0 < i < 4) and not video["paused"] and not video["error"],
                "Unexpected simulator video state")
    require(samples[1]["game"]["stage_elapsed_sec"] < samples[-2]["game"]["stage_elapsed_sec"],
            "No visible clock progression during playback")
    # A PUBACK can precede a parser rejection. A later clear must not erase
    # the failure from the normal, fault-free playback check.
    diagnostics = [r["detail"] for r in records if r["event"] == "session.diagnostic" and r["detail"]]
    return dict(report, clientDiagnostics=len(diagnostics), firstDiagnostic=next(iter(diagnostics), None),
                firstFrameAt=start, lastFrameAt=end, observations=len(samples),
                productPid=receipt["productPid"], hwnd=hwnd, exitMs=receipt["exitMs"])


class ReplayConsole:
    def __init__(self, url, command, state, streamer, path, evidence):
        self.web_port = int(url.rsplit(":", 1)[-1])
        self.command = command
        self.state = state
        self.streamer = streamer
        self.path = path
        self.evidence = evidence
        self.samples = []

    async def sample(self, window, phase):
        async with asyncio.timeout(8):
            while True:
                requested = time.monotonic()
                state = await self.state()
                video = state["videoStatus"]
                require(video["current_video"] == self.path.name, "Wrong simulator recording")
                fields = state["gameStatus"]
                tick = fields["stage_elapsed_sec"]
                game = preparation(tick)
                require(all(fields[k] == v for k, v in game.items()), "Unexpected simulator clock")
                view = await window.action("gameSnapshot")
                at = time.monotonic()
                if display_matches(view, tick):
                    break
                # Wait out an ordinary API-to-MQTT transition. Re-read both endpoints.
                await asyncio.sleep(.05)
        sample = dict(phase=phase, requestedAt=requested, at=at, game=game, view=view,
                      sent=len(self.streamer.sock.frames), video=video,
                      expectedHex=GameStatus(**game).SerializeToString().hex())
        self.samples.append(sample)
        with (self.evidence / "status.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps(sample, ensure_ascii=False) + "\n")

    async def start(self, window):
        await self.command("set_video", filename=str(self.path))
        require(Path(self.streamer.current_video).resolve() == self.path, "Simulator did not select the recording")
        await self.command("start")
        await self.sample(window, "before")
        await self.command("video_control", action="start")
        require(self.streamer.is_streaming, "Simulator did not start the recording")

    async def stop(self):
        await self.command("video_control", action="stop")
        require(not self.streamer.is_streaming and self.streamer.ffmpeg_process is None, "Video did not stop")

    def verify(self, packets, mqtt_port, records):
        for port in (mqtt_port, self.web_port):
            with socket.socket() as probe:
                probe.settimeout(1)
                require(probe.connect_ex(("127.0.0.1", port)) != 0, f"Listener remained on {port}")
        receipt = json.loads((self.evidence / "closed.json").read_bytes())
        log, = self.evidence.glob("client-*.jsonl")
        require(log.stem.endswith(f"-{receipt['productPid']}") and records[-1]["event"] == "client.stop",
                "Wrong client log or missing normal stop")
        trace = self.streamer.sock
        report = check_status(packets, self.samples, trace.first_at, trace.last_at, len(trace.frames), receipt,
                              records=records)
        return dict(report, releasedMqttPort=mqtt_port, releasedWebPort=self.web_port)


@asynccontextmanager
async def replay_console(mqtt_port, udp_port, factory, path, evidence):
    # Only instrument the normal service's single sender and route it to this temporary receiver.
    with patch.object(app, "VideoStreamer", lambda target_ip: factory("127.0.0.1", udp_port)):
        async with console_service(mqtt_port, include_app=True) as (url, command, state, server):
            streamer = server.fastapi_app.state.simulator.video_streamer
            await command("set_current_robot", robot_id=3)
            yield ReplayConsole(url, command, state, streamer, path, evidence)
