"""Verify simultaneous status delivery and a finite simulator recording in one infantry window."""
import asyncio
from collections import Counter, defaultdict, deque
from contextlib import asynccontextmanager
import json
from pathlib import Path
import socket
import time
from unittest.mock import patch

from check_infantry_memory import traffic
from check_mqtt_receive import INFANTRY_TOPICS, RecoveryPacketLog, require
from check_robot_module_status import console_service
from simulator.protocol.rm27_base_pb2 import GameStatus, RobotStaticStatus
from simulator.server import app
from video_match_clock import (SETTLED, TOTALS, absolute_second, check_clock, check_judgement, checkpoint_name,
                               checkpoints, display_matches, game_at, judgement_totals, wire_position)


class PacketHistory(list):
    """Bound the observer. A callback may finish during shutdown, so fail on any overflow."""
    limit = 196608
    overflow = False

    def append(self, row):
        if len(self) >= self.limit:
            self.overflow = True
        else:
            super().append(row)


class ReplayPacketLog(RecoveryPacketLog):
    """Observe both hops separately. The local broker can change the effective QoS."""

    def __init__(self, context):
        super().__init__(context)
        self.packets = PacketHistory()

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


def align_publications(topic, source, received, start, end):
    # A message sent before the first frame can arrive after it. A message
    # sent near the last frame can arrive outside playback. Allow those edges
    # but never skip an interior publication even when adjacent bytes agree.
    if not received:
        require(not any(start <= x["at"] <= end - 1 for x in source), f"No downstream {topic}")
        return []
    first = received[0]["at"]
    for i in range(len(source) - len(received), -1, -1):
        if source[i]["at"] < first - 1:
            break
        if source[i]["at"] > first or (i and source[i - 1]["at"] >= start):
            continue
        stop = i + len(received)
        if stop < len(source) and source[stop]["at"] <= end - 1:
            continue
        items = source[i:stop]
        if all(a["hex"] == b["hex"] and 0 <= b["at"] - a["at"] <= 1 for a, b in zip(items, received)):
            return items
    raise AssertionError(f"No continuous simulator publication sequence for {topic}")


def check_sources(packets, rows, start, end):
    publishers = {p["clientId"] for p in packets if p["kind"] == "client-publish"}
    require(len(publishers) == 1, "Expected one simulator publisher")
    source = [p for p in packets if p["clientId"] in publishers]
    report = check_acknowledgements(source, start, end, upstream=True)
    available, delivered = defaultdict(list), defaultdict(list)
    for p in source:
        if p["kind"] == "client-publish" and p["topic"] in INFANTRY_TOPICS:
            available[p["topic"]].append(p)
    for row in rows:
        if row["kind"] == "broker-publish" and start <= row["at"] <= end:
            require(row["topic"] in INFANTRY_TOPICS, f"Unexpected infantry delivery: {row['topic']}")
            delivered[row["topic"]].append(row)
    conversions = Counter()
    for topic in sorted(available.keys() | delivered.keys()):
        received = delivered[topic]
        publications = align_publications(topic, available[topic], received, start, end)
        for sent, row in zip(publications, received, strict=True):
            if sent["qos"] != row["qos"]:
                conversions[topic] += 1
            if topic == "GameStatus":
                require(sent["qos"] == row["qos"] == 1, "Wrong clock QoS")
            elif topic == "RobotStaticStatus":
                identity = RobotStaticStatus.FromString(bytes.fromhex(row["hex"]))
                require(identity.robot_id == identity.robot_type == 3, "Not the red 3 infantry identity")
    return dict(simulatorPublish=report, changedQosByTopic=conversions,
                matchedPublications=sum(map(len, delivered.values())))


def check_status(packets, samples, start, end, sent, receipt, *, records, transitions=False, rounds=1):
    require(0 < start < end and sent > 0, "Missing frame interval")
    require(not getattr(packets, "overflow", False) and len(packets) <= PacketHistory.limit,
            "Broker history exceeded the recording budget")
    report = traffic(packets, start, end, True)
    report.update(brokerRecords=len(packets), brokerRecordLimit=PacketHistory.limit)
    rows = [p for p in packets if p["clientId"] == "3"]
    report.update(check_acknowledgements(rows, start, end))
    report.update(check_sources(packets, rows, start, end))
    games = [p for p in rows if p["kind"] == "broker-publish" and p["topic"] == "GameStatus"]
    clock = [p for p in games if start <= p["at"] <= end]
    # Long recordings interleave the quarter-of-video observations and clock boundaries.
    quarters = ["quarter", "middle", "three quarters"]
    targets = {checkpoint_name(n, t): (n, t) for n, t in checkpoints(transitions, rounds)}
    labels = [s["phase"] for s in samples]
    require([label for label in labels if label not in targets] == ["before", *quarters, "after"]
            and [label for label in labels if label in targets] == list(targets)
            and labels[0] == "before" and labels[-1] == "after", "Incomplete video and status observations")
    if transitions:
        first = next((p["at"] for p in games if p["hex"] == samples[0]["expectedHex"]), None)
        require(first is not None and first <= samples[0]["at"] <= start, "Missing preparation baseline")
        clock = [p for p in games if first <= p["at"] <= end]
    report.update(check_clock(clock, transitions=transitions, rounds=rounds))
    if rounds > 1:
        verdicts = {t["round"]: check_judgement(rows, t["at"], t["round"])
                    for t in report["transitions"] if t["stage"] == 5}
        require(list(verdicts) == list(range(1, rounds)), "Missing settlement observations")
        report.update(judgement=verdicts[1], judgementsByRound=verdicts)
    require(receipt["observation"] == "closed" and receipt["productPid"] > 0, "Missing client receipt")
    last_query = 0
    hwnd = samples[0]["view"]["labelQuery"]["hwnd"]
    previous = (1, 0)
    for i, s in enumerate(samples):
        request, at = s["requestedAt"], s["at"]
        view, game = s["view"], s["game"]
        query = view["labelQuery"]
        tick = absolute_second(game["current_stage"], game["stage_elapsed_sec"])
        number, label = game["current_round"], s["phase"]
        require((transitions or tick < 180) and previous <= (number, tick) and number <= rounds,
                "Unexpected stage, round or clock reversal in window")
        previous = (number, tick)
        if label in targets:
            require((number, tick) == targets[label], f"Missed stage boundary: {label}")
        require(game == game_at(tick, number) and display_matches(view, tick, number), "Window and API disagree")
        if rounds > 1:
            # These attack totals are used for the timeout tie-breaker only. They
            # differ from cumulative team damage (GlobalUnitStatus fields 13/14).
            totals = judgement_totals(number, tick, rounds)
            require(s["settlementTotals"] == totals, f"Wrong settlement totals in {label}")
        require(query["productPid"] == receipt["productPid"] and query["hwnd"] == hwnd and hwnd
                and query["totalQueries"] > last_query, "Different or reused Qt observation")
        last_query = query["totalQueries"]
        require(request <= at and (not i or samples[i - 1]["at"] <= request), "Reversed observation")
        require(any(wire_position(p) == (number, tick) for p in reversed(games)
                    if request - 1 < p["at"] <= at and p["hex"] == s["expectedHex"]), "No matching live clock")
        if i == 0:
            require(at <= start and s["sent"] == 0, "Already streaming at the baseline")
        elif label == "after":
            require(end <= request and s["sent"] == sent, "Missing final frame or stop observation")
        else:
            require(start <= request <= at <= end and samples[i - 1]["sent"] < s["sent"] < sent,
                    "Not a live observation inside the frame interval")
            if label in quarters:
                rank = quarters.index(label) + 1
                require(abs(4 * s["sent"] - rank * sent) * 2 <= sent, "Missed the intended quarter of playback")
        video = s["video"]
        require(video["is_streaming"] is (0 < i < len(samples) - 1) and not video["paused"] and not video["error"],
                "Unexpected simulator video state")
    require(samples[labels.index("quarter")]["game"] != samples[labels.index("three quarters")]["game"],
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
        self.transitions = False
        self.rounds = self.number = 1
        self.pending = deque()

    async def sample(self, window, phase, target=None):
        async with asyncio.timeout(8):
            while True:
                requested = time.monotonic()
                state = await self.state()
                video = state["videoStatus"]
                require(video["current_video"] == self.path.name, "Wrong simulator recording")
                fields = state["gameStatus"]
                tick = absolute_second(fields["current_stage"], fields["stage_elapsed_sec"])
                require(self.transitions or tick < 180, "Simulator left preparation during short replay")
                if target is not None:
                    require(tick <= target, f"Missed {phase}, already at second {tick}")
                    if tick != target:
                        await asyncio.sleep(.03)
                        continue
                game = game_at(tick, self.number)
                require(all(fields[k] == v for k, v in game.items()), "Unexpected simulator clock")
                view = await window.action("gameSnapshot")
                at = time.monotonic()
                if display_matches(view, tick, self.number):
                    break
                # Wait out an ordinary API-to-MQTT transition. Re-read both endpoints.
                await asyncio.sleep(.05)
        sample = dict(phase=phase, requestedAt=requested, at=at, game=game, view=view,
                      sent=len(self.streamer.sock.frames), video=video,
                      expectedHex=GameStatus(**game).SerializeToString().hex())
        if self.rounds > 1:
            sample["settlementTotals"] = {key: state["globalUnitStatus"][key] for key in TOTALS}
            require(sample["settlementTotals"] == judgement_totals(self.number, tick, self.rounds),
                    f"Missing or stale totals in {phase}")
        self.samples.append(sample)
        with (self.evidence / "status.jsonl").open("a", encoding="utf-8") as log:
            log.write(json.dumps(sample, ensure_ascii=False) + "\n")

    async def sample_boundary(self, window, packets):
        if not self.pending or time.monotonic() < self.started_at + self.pending[0][1] + .1:
            return
        number, target = self.pending.popleft()
        require(number == self.number, "Unexpected round while observing video")
        await self.sample(window, checkpoint_name(number, target), target)
        if (number, target) == (2, 0) and self.rounds == 3:
            # The fresh opening must have zero totals before this second edit.
            await self.command("set_settlement_totals", expected_round=2, **judgement_totals(2, 1, 3))
        if target == SETTLED:
            # A second start in any earlier stage would fast-forward the match.
            # Require the actual displayed result AND a matching recent downlink first.
            sample = self.samples[-1]
            require(any(r["clientId"] == "3" and r["kind"] == "broker-publish" and r["topic"] == "GameStatus"
                        and sample["requestedAt"] - 1 < r["at"] <= sample["at"]
                        and r["hex"] == sample["expectedHex"] for r in reversed(packets)),
                    "No settlement receipt before restart")
            require(self.number < self.rounds, "Unplanned restart")
            self.number += 1
            self.started_at = time.monotonic()
            await self.command("start")

    async def start(self, window, *, transitions=False, rounds=1):
        self.transitions = transitions
        self.rounds = rounds
        self.pending.extend(checkpoints(transitions, rounds))
        await self.command("set_video", filename=str(self.path))
        require(Path(self.streamer.current_video).resolve() == self.path, "Simulator did not select the recording")
        self.started_at = time.monotonic()
        await self.command("start")
        if rounds > 1:
            await self.command("set_settlement_totals", expected_round=1, **TOTALS)
        await self.sample(window, "before", 0 if transitions else None)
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
                              records=records, transitions=self.transitions, rounds=self.rounds)
        return dict(report, releasedMqttPort=mqtt_port, releasedWebPort=self.web_port)


@asynccontextmanager
async def replay_console(mqtt_port, udp_port, factory, path, evidence):
    # Only instrument the normal service's single sender and route it to this temporary receiver.
    with patch.object(app, "VideoStreamer", lambda target_ip: factory("127.0.0.1", udp_port)):
        async with console_service(mqtt_port, include_app=True) as (url, command, state, server):
            streamer = server.fastapi_app.state.simulator.video_streamer
            await command("set_current_robot", robot_id=3)
            yield ReplayConsole(url, command, state, streamer, path, evidence)
