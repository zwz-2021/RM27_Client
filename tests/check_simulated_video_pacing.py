"""Replay a local 1080p60 recording through the web simulator sender and the normal Qt window.

The default is the 62.7-second recording from the reported incident (kept locally).
Use --recording to test another 1080p60 MP4 with compressed pictures larger than 64 KiB.
"""
import argparse
import asyncio
from bisect import bisect_right
from contextlib import AsyncExitStack, redirect_stderr, redirect_stdout
import csv
from datetime import datetime
from fractions import Fraction
from math import ceil
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time
from threading import Lock
import traceback
import uuid

from amqtt.broker import Broker
from check_hevc_decode import json_file
from check_mqtt_receive import ROOT, require
from check_udp_receive import open_window
from live_udp import live_udp_port
from simulator.server import video_streamer
from video_assembly_peaks import check_serial_peaks
import video_continuous_replay as continuous_replay
from video_delivery_samples import check_complete_decode, check_deliveries
from video_full_latency import require_capacity, unverified, verify_full_replay
from video_input_samples import check_inputs, observe_sender
from video_replay_samples import BATCH, LIMIT
from video_replay_latency import ReplayCapture, verify_replay
from video_read_only_input import ACTIONS, OFFSET as INPUT_OFFSET, exercise, verify_input
from video_sender_timing import ReadWait, SenderCall, save_read_waits, save_sender_timing


class MeasuredSocket:
    """Observe successful datagrams and each complete outgoing frame on the sender thread."""

    def __init__(self, sock):
        self.sock = sock
        self.packets = 0
        self.frames = []
        self.first_ns = 0
        self._calls = []
        self.waits = []
        self._record_lock = Lock()
        self.call_limit = None
        self.call_overflow = False
        self.capture = None
        self.first_at = self.last_at = None

    def _append(self, target, item):
        # A pipe read and a sender wait can finish concurrently. Reserve one common budget.
        with self._record_lock:
            if self.call_limit is not None and len(self._calls) + len(self.waits) >= self.call_limit:
                self.call_overflow = True
                raise AssertionError("Sender exceeded the replay call budget")
            target.append(item)

    def record(self, operation, start, end, size, outputs):
        self._append(self._calls, SenderCall(len(self.frames), operation, start, end, size, outputs))

    def record_wait(self, start, end, timeout, ready):
        self._append(self.waits, ReadWait(len(self.frames), start, end, ceil(timeout * 1e9), ready))

    @property
    def calls(self):
        # A read can finish during or after a UDP send. Recover the count at
        # its start from the sender's exact completion times after streaming.
        endings = [row[4] for row in self.frames]
        return [call._replace(sent=bisect_right(endings, call.start_ns)) if call.operation == "read" else call
                for call in self._calls]

    def sendto(self, packet, target):
        before = time.perf_counter_ns()
        count = self.sock.sendto(packet, target)
        after = time.perf_counter_ns()
        require(count == len(packet), "Short UDP send")
        frame, part, size = struct.unpack_from("!HHI", packet)
        if self.capture is not None:
            self.capture.record(packet)
        self.packets += 1
        if part == 0:
            self.first_ns = before
        if part * 1392 + count - 8 == size:
            # Match the Broker observer's monotonic clock in this same test process.
            self.last_at = time.monotonic()
            if self.first_at is None:
                self.first_at = self.last_at
            self.frames.append((frame, size, part + 1, self.first_ns, after))
        return count

    def fileno(self):
        return self.sock.fileno()

    def close(self):
        self.sock.close()


class MeasuredPipe:
    """Wrap only the stdout of this check's encoder. The normal stop path closes it."""

    def __init__(self, pipe, record):
        self.pipe = pipe
        self.record = record

    def read1(self, size):
        start = time.perf_counter_ns()
        data = self.pipe.read1(size)
        self.record("read", start, time.perf_counter_ns(), len(data), 0)
        return data

    def close(self):
        self.pipe.close()


class MeasuredExtractor:
    def __init__(self, extractor, record):
        self.extractor = extractor
        self.record = record

    def reset(self):
        self.extractor.reset()

    def push(self, data):
        start = time.perf_counter_ns()
        frames = self.extractor.push(data)
        self.record("push", start, time.perf_counter_ns(), len(data), len(frames))
        return frames

    def flush(self):
        start = time.perf_counter_ns()
        frames = self.extractor.flush()
        self.record("flush", start, time.perf_counter_ns(), 0, len(frames))
        return frames


class MeasuredStreamer(video_streamer.VideoStreamer):
    """Keep the web simulator's own worker, read loop, extractor and packetizer."""

    def __init__(self, host, port):
        super().__init__(host, port)
        self.sock = MeasuredSocket(self.sock)
        self.frame_extractor = MeasuredExtractor(self.frame_extractor, self.sock.record)

    def _wait_for_read(self, reading, timeout):
        if self.sock.call_limit is None:
            return super()._wait_for_read(reading, timeout)
        start = time.perf_counter_ns()
        ready = super()._wait_for_read(reading, timeout)
        self.sock.record_wait(start, time.perf_counter_ns(), timeout, ready)
        return ready

    def _send_frame(self, data):
        number = self.frame_id
        super()._send_frame(data)
        capture = self.sock.capture
        if isinstance(capture, continuous_replay.ContinuousCapture) and capture.seconds == 1800:
            capture.check_access_unit(number, data)

    def _start_ffmpeg(self):
        start = time.perf_counter_ns()
        if not super()._start_ffmpeg():
            return False
        self.sock.record("start", start, time.perf_counter_ns(), 0, 0)
        with self._process_lock:
            # Stop can take ownership of the process just after it starts.
            if self.ffmpeg_process is not None:
                self.ffmpeg_process.stdout = MeasuredPipe(self.ffmpeg_process.stdout, self.sock.record)
        return True


def recording_frames(path):
    require(path.is_file(), f"Recording missing: {path}. Supply a local 1080p60 MP4 with --recording.")
    metadata = subprocess.check_output(
        ["ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
         "stream=width,height,avg_frame_rate,nb_frames", "-of", "json", str(path)], timeout=30)
    video = json.loads(metadata)["streams"][0]
    require((video["width"], video["height"], Fraction(video["avg_frame_rate"])) == (1920, 1080, 60),
            "This incident regression requires a 1920x1080, 60 fps recording")
    require(str(video.get("nb_frames", "")).isdigit(), "MP4 must provide its source frame count")
    return int(video["nb_frames"])


async def verify(path, configuration, evidence, report, *, check_latency=False, full_latency=False,
                 with_status=False, measure_resources=False, continuous=False, seconds=90, read_only_input=None,
                 check_timeline=False):
    require(read_only_input is None or (continuous and read_only_input in ACTIONS),
            "Read-only input needs a continuous status and video session")
    require(not check_timeline or (continuous and seconds in continuous_replay.TIMELINE_SECONDS),
            "Use timeline measurement with 90 or 1800 seconds of continuous playback")
    stability = continuous and seconds == 1800
    require(not stability or read_only_input is not None, "30-minute playback needs a read-only input")
    pending_input = read_only_input
    require(not continuous or not (check_latency or full_latency), "Use timeline mode for continuous playback latency")
    require(not with_status or full_latency or continuous, "Concurrent status needs full or continuous replay")
    require(continuous or seconds == 90, "Only continuous playback accepts a duration")
    if continuous:
        with_status = measure_resources = True
    extended = full_latency or continuous
    resources = None
    frame_count = recording_frames(path)
    # Keep streaming into the next cycle to include seek/decoder restart stalls.
    target_frames = frame_count + 60
    if full_latency:
        require_capacity(target_frames)
    if continuous:
        require(0 < frame_count <= continuous_replay.MAX_SOURCE_FRAMES,
                "Continuous playback needs a recording of at most 4800 frames")
        capture = continuous_replay.ContinuousCapture(seconds, timeline=check_timeline)
        report["continuousLimits"] = capture.limits
    plugins = {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}}
    console = None
    if with_status:
        from video_status_replay import replay_console
        plugins["video_status_replay.ReplayPacketLog"] = {}
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}}, "plugins": plugins})
    async with AsyncExitStack() as services:
        if measure_resources:
            from video_replay_resources import ReplayResources
            executable = ROOT / "build" / ("local-" + configuration.lower()) / "bin" / "RM27_Client.exe"
            resources = await services.enter_async_context(ReplayResources(evidence, executable))
        port = services.enter_context(live_udp_port())
        if continuous:
            source = services.enter_context(live_udp_port())
            services.callback(json_file, evidence / "packetized-inputs.json", capture.inputs)
            if stability:
                services.callback(json_file, evidence / "random-access.json", capture.random_access)
        if with_status:
            log = services.enter_context((evidence / "service.log").open("w", encoding="utf-8"))
            services.enter_context(redirect_stdout(log))
            services.enter_context(redirect_stderr(log))
            packets = broker.plugins_manager.get_plugin("ReplayPacketLog").packets
            services.callback(json_file, evidence / "broker.json", packets)
        await broker.start()
        services.push_async_callback(broker.shutdown)
        mqtt_port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        if with_status:
            console = await services.enter_async_context(
                replay_console(mqtt_port, port, MeasuredStreamer, path, evidence))
        title = "RM27 local video cadence " + uuid.uuid4().hex
        config = evidence / "infantry.json"
        json_file(config, {"mode": "simulation", "seat": "infantry",
                           "window": {"width": 960, "height": 760, "title": title},
                           "mqtt": {"host": "127.0.0.1", "port": mqtt_port, "robotId": 3},
                           "video": {"bindAddress": "127.0.0.1", "port": port}})
        async with open_window(config, title, configuration, trace_video=not extended,
                               trace_replay=extended and not check_timeline, trace_timeline=check_timeline) as window:
            await window.observe("session ready", connectionValue="^订阅就绪$", videoPreviewStatus="^等待模拟画面$")
            waiting = await window.action("capturePreview")
            if resources:
                await resources.before(window)
            sent_inputs = services.enter_context(observe_sender(video_streamer, limit=LIMIT if extended else BATCH))
            streamer = console.streamer if console else MeasuredStreamer("127.0.0.1", port)
            trace = streamer.sock
            if continuous:
                # Seed the fixture only. The simulator still increments and wraps every ID.
                streamer.frame_id = continuous_replay.FIRST_ID
                trace.sock.bind(("127.0.0.1", source))
                trace.capture = capture
                trace.call_limit = capture.limits["calls"]
            elif check_latency or full_latency:
                trace.capture = ReplayCapture()
            try:
                if console:
                    await console.start(window, transitions=continuous and seconds >= 225,
                                        rounds={640: 2, 1800: 3}.get(seconds, 1))
                else:
                    streamer.start()
                    require(streamer.set_video_file(str(path)) and streamer.start_streaming(), "Recording did not start")
                await window.observe("playing the recording", videoPreviewStatus="^正在播放$")
                playing = await window.action("capturePreview")
                require(playing["rgb"] != waiting["rgb"], "The displayed recording still matches the empty surface")
                shutil.copyfile(evidence / "capture.png", evidence / "playing.png")
                deadline = time.monotonic() + (seconds + 40 if continuous else target_frames / 60 * 2 + 10)
                # Keep the last five-second process observation inside active video.
                target = seconds + 1 if continuous else target_frames
                checks = [(target * i // 4, phase)
                          for i, phase in enumerate(("quarter", "middle", "three quarters"), 1)]
                while True:
                    progress = trace.last_at - trace.first_at if continuous else len(trace.frames)
                    if progress >= target:
                        break
                    require(streamer.is_streaming, f"Sender stopped early: {streamer.error}")
                    require(time.monotonic() < deadline, "Sender failed to finish the expected replay")
                    if resources:
                        await resources.sample_if_due(window, streamer)
                    if pending_input and progress >= INPUT_OFFSET:
                        # One intent per fresh window. Never retry an ambiguous activation.
                        pending_input = None
                        await exercise(window, trace, read_only_input)
                    if console:
                        require(not packets.overflow, "Broker observation exceeded its recording budget")
                    if console and checks and progress >= checks[0][0]:
                        await console.sample(window, checks.pop(0)[1])
                    if console and console.transitions:
                        await console.sample_boundary(window, packets)
                    await asyncio.sleep(0.02)
                if console:
                    await console.stop()
            finally:
                if not console:
                    streamer.stop()
            await window.observe("last frame is marked stale", videoPreviewStatus="^画面已过期$")
            if console:
                await console.sample(window, "after")
            # The looping sender can finish another picture before stop. Count every datagram it actually sent.
            with (evidence / "frames.csv").open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(("frame", "bytes", "datagrams", "first_ns", "last_ns"))
                writer.writerows(trace.frames)
            report.update(sourceFrames=frame_count, sentFrames=len(trace.frames), sentPackets=trace.packets,
                          maxFrameBytes=max(row[1] for row in trace.frames))
            report.update(save_sender_timing(evidence, trace.frames, trace.calls, frame_count, max_pending=2))
            # Consecutive first datagrams, on the sender's own clock. Never
            # subtract a Qt timestamp from this clock to infer network latency.
            send_span = trace.frames[-1][3] - trace.frames[0][3]
            require(send_span > 0, "Missing sender duration")
            report.update(sendElapsedNs=send_span, sendAverageFps=(len(trace.frames) - 1) * 1_000_000_000 / send_span)
            if full_latency or check_timeline:
                report["fullLatency"] = unverified(len(trace.frames))
            await window.action("diagnosticsTab")
            view = await window.observe("decoder drained", videoDecodeLabel=r"等待输入.*已解码 [1-9]\d* 帧")
            report["window"] = view
            if resources:
                await resources.drained(window)

    require(not streamer._worker.is_alive() and streamer.ffmpeg_process is None and trace.sock.fileno() == -1,
            "Sender still active after shutdown")
    require(len(trace.frames) == report["sentFrames"] and trace.packets == report["sentPackets"],
            "Sender changed after the timing cutoff")
    report["releasedUdpPort"] = port
    if continuous:
        report["releasedSourcePort"] = source
        require(not trace.call_overflow, "Missing sender calls after budget overflow")
        report["readerWaits"] = save_read_waits(evidence, trace.frames, trace.waits)
    client_log, = evidence.glob("client-*.jsonl")
    rows = [json.loads(line) for line in client_log.read_text(encoding="utf-8").splitlines()]
    if resources:
        try:
            report["resources"] = resources.finish(trace, client_log, stability=stability)
        except Exception:
            report["resourceError"] = traceback.format_exc()
    json_file(evidence / "sent-inputs.json", [sent_inputs])
    if console:
        try:
            report["statusTraffic"] = console.verify(packets, mqtt_port, rows)
        except Exception:
            # Still account for the actual video. A failed status check must fail the whole run.
            report["statusError"] = traceback.format_exc()
        if read_only_input and "statusTraffic" in report:
            try:
                report["readOnlyInput"] = verify_input(evidence, read_only_input, report["statusTraffic"],
                                                      packets, len(trace.frames))
            except Exception:
                report["inputError"] = traceback.format_exc()
    queues = [json.loads(row["detail"]) for row in rows if row["event"] == "video.decode_queue"]
    require(len(queues) == 1, "Expected one decoder queue summary")
    report["decodeQueue"] = queues[0]
    timings = [json.loads(row["detail"]) for row in rows if row["event"] == "video.display_timing"]
    require(len(timings) == 1, "Expected one timing summary from the product's video sink")
    report["displayWhileReceiving"] = timings[0]
    require(report["maxFrameBytes"] > 65536, "Fixture did not exercise a large burst")
    require(view["udpCountersLabel"].startswith(f"有效包 {trace.packets} · 丢弃 0（"), "Missing or invalid UDP packets")
    require(f"完整帧 {len(trace.frames)} · 丢帧 0（超时 0" in view["udpAssemblyLabel"], "Missing or expired frames")
    require(f"已解码 {len(trace.frames)} 帧" in view["videoDecodeLabel"] and
            "输入丢弃 0 帧" in view["videoDecodeLabel"] and "\n" not in view["videoDecodeLabel"],
            "Incomplete or corrupted decode")
    report["assemblyPeaks"] = check_serial_peaks(rows, report["maxFrameBytes"], max(row[2] for row in trace.frames))
    check_decode_queue(report)
    if continuous:
        report["continuous"] = continuous_replay.check_continuous(
            trace, sent_inputs, rows, report, console.samples, source)
        if check_timeline:
            from video_timeline_latency import verify_timeline
            if stability:
                # The offline passes can take longer than the playback. Keep the unverified live results.
                json_file(evidence / "playback.json", report)
            print("Playback stopped. Verifying every input and picture offline...", flush=True)
            try:
                verify_timeline(evidence, path, report)
            except Exception:
                report["timelineError"] = traceback.format_exc()
    elif full_latency:
        verify_full_replay(trace.capture, trace.frames, rows, sent_inputs, evidence, report)
    else:
        check_inputs(rows, [sent_inputs])
        pictures, = check_deliveries(rows)
        if check_latency:
            verify_replay(trace.capture, trace.frames, rows, sent_inputs, pictures, evidence, report)
    check_pacing(report)


def check_decode_queue(report):
    queue = report["decodeQueue"]
    check_complete_decode(queue, report["sentFrames"], report["maxFrameBytes"])
    # Delivery counts include drain, while the timing window ends at the last accepted input.
    require(queue["delivered"] > report["displayWhileReceiving"]["intervals"],
            f"Inconsistent decoded picture counts: {queue}")


def check_pacing(report):
    timing = report["displayWhileReceiving"]
    intervals = timing.get("intervals")
    elapsed_ns = timing.get("elapsedNs")
    sent = report["sentFrames"]
    # A first delivery starts the clock. N delivered pictures span N-1 intervals.
    require(type(intervals) is int and 0 < intervals < sent, f"Invalid delivery count: {timing}")
    require(type(elapsed_ns) is int and elapsed_ns > 0, f"Missing delivery duration: {timing}")
    report["displayAverageFps"] = intervals * 1_000_000_000 / elapsed_ns
    # Keep the independent coverage check: a short fast burst is insufficient.
    coverage = intervals / sent
    report["displayIntervalCoverage"] = round(coverage, 4)
    # Keep concurrent failures visible in the same run.
    problems = {}
    if "resourceError" in report:
        problems["resources"] = report["resourceError"]
    elif "resources" in report and report["resources"]["passed"] is not True:
        problems["resources"] = f"Replay resource limits exceeded: {report['resources']['violations']}"
    stability = report.get("continuous", {}).get("minimumSeconds") == 1800
    status = report.get("statusTraffic", {})
    if stability:
        if report.get("resources", {}).get("stability", {}).get("passed") is not True:
            problems.setdefault("resources", "Missing or unsuccessful steady-state check")
        if status.get("lastRound") != 3 or status.get("clientBusinessPublishes") != 0:
            problems["status"] = "Expected a third round with no infantry publications"
    if stability or "readOnlyInput" in report:
        action = report.get("readOnlyInput")
        if not (isinstance(action, dict) and isinstance(action.get("mode"), str) and action["mode"] in ACTIONS
                and type(action.get("clientBusinessPublishes")) is int and action["clientBusinessPublishes"] == 0
                and status.get("clientBusinessPublishes") == 0
                and all(type(action.get(k)) is int and action[k] == status.get(k) != 0
                        for k in ("productPid", "hwnd"))):
            problems["input"] = "Missing or mismatched read-only input evidence"
    if "inputError" in report:
        problems["input"] = report["inputError"]
    if "statusError" in report:
        problems["status"] = report["statusError"]
    elif "statusTraffic" in report:
        if "resources" in report:
            resource = report["resources"]
            if (resource["client"]["pid"] != status["productPid"]
                    or any(resource[k] != status[k] for k in ("hwnd", "firstFrameAt", "lastFrameAt"))):
                problems["resourceSession"] = "Resource and status observations cover different windows or streams"
        if status["clockWithinLimit"] is not True:
            problems["status"] = (f"GameStatus clock drifted by {status['maxClockErrorMs']} ms "
                                  f"in round {status.get('maxClockErrorRound', 1)} at second {status['maxClockErrorSecond']}")
        if status["clientDiagnostics"]:
            problems["clientDiagnostic"] = f"Client reported a session problem: {status['firstDiagnostic']}"
    if coverage < 0.9:
        problems["coverage"] = "GUI intervals covered less than 90% of the stream"
    if report["sendOver100ms"] != 0:
        problems["sendGap"] = f"Sender stalled: {report['sendMaxGapMs']} ms"
    if timing["over100ms"] != 0:
        problems["displayGap"] = f"Display stalled during input: {timing}"
    # Compare before rounding, including when a displayed value rounds up to 55.
    if intervals * 1_000_000_000 < 55 * elapsed_ns:
        problems["displayRate"] = f"Qt sink delivery below 55 fps: {intervals} intervals in {elapsed_ns} ns"
    if "timelineError" in report:
        problems["timeline"] = report["timelineError"]
    elif "fullLatency" in report and report["fullLatency"]["passed"] is not True:
        problems["latency"] = "Fewer than 95% of inputs reached Qt within 100 ms"
    report["failedChecks"] = list(problems)
    require(not problems, " | ".join(problems.values()))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Debug")
    parser.add_argument("--recording", type=Path, default=ROOT / "simulator/resources/videos/demo-1080p60-hevc.mp4")
    latency = parser.add_mutually_exclusive_group()
    latency.add_argument("--check-latency", action="store_true", help="Verify the first 32 replay samples")
    latency.add_argument("--check-full-latency", action="store_true",
                         help="Verify every input through the final drain (up to 4096) and check the 100 ms P95")
    latency.add_argument("--check-continuous", nargs="?", type=int, const=90, choices=tuple(continuous_replay.BUDGETS),
                         help="Status and resources. Default 90 s, 225 s into battle, 640 s into round 2, "
                              "1800 s into round 3 (requires --read-only-input)")
    parser.add_argument("--check-timeline", action="store_true",
                        help="Verify all assembly-to-Qt times after --check-continuous 90 or 1800")
    parser.add_argument("--with-status", action="store_true",
                        help="Run the full replay in the simulator while it publishes infantry status")
    parser.add_argument("--measure-resources", action="store_true",
                        help="Sample the Windows client and its own FFmpeg decoder every 5 seconds (requires psutil)")
    parser.add_argument("--read-only-input", choices=tuple(ACTIONS),
                        help="Exercise one infantry action during continuous playback in a fresh window")
    args = parser.parse_args()
    if args.check_timeline and args.check_continuous not in continuous_replay.TIMELINE_SECONDS:
        parser.error("--check-timeline requires --check-continuous 90 or 1800")
    if args.read_only_input and not args.check_continuous:
        parser.error("--read-only-input requires --check-continuous")
    if args.check_continuous == 1800 and not args.read_only_input:
        parser.error("--check-continuous 1800 requires --read-only-input button or f6")
    if args.check_continuous:
        args.with_status = args.measure_resources = True
    if args.with_status and not (args.check_full_latency or args.check_continuous):
        parser.error("--with-status requires --check-full-latency or --check-continuous")
    directory = ROOT / "logs" / datetime.now().strftime("check-simulated-pacing-%Y%m%d-%H%M%S-%f")
    directory.mkdir(parents=True)
    report = {"passed": False, "recording": str(args.recording.resolve()), "configuration": args.configuration,
              "timingWindow": "One loop plus at least 60 more frames. Consecutive successful UDP sends "
                              "between frames and first deliveries of new pictures to Qt up to the last accepted input; "
                              "excludes initial startup and the final decoder drain."}
    if args.check_timeline:
        report["timingWindow"] = ("Continuous replay. Assembly-to-Qt includes startup and drain. "
                                  "Delivery intervals end at the last accepted input. Offline mapping after shutdown.")
    elif args.check_continuous:
        report["timingWindow"] = (f"At least {args.check_continuous} seconds of continuous replay. "
                                  "Delivery intervals end at the last "
                                  "accepted input. Counts include the drain. Only the first 4096 inputs and "
                                  "pictures are sampled by the client. No whole-stream latency measurement.")
    print(f"Qt recording cadence evidence: {directory}", flush=True)
    try:
        asyncio.run(verify(args.recording.resolve(), args.configuration, directory, report,
                           check_latency=args.check_latency, full_latency=args.check_full_latency,
                           with_status=args.with_status, measure_resources=args.measure_resources,
                           continuous=args.check_continuous is not None, seconds=args.check_continuous or 90,
                           read_only_input=args.read_only_input, check_timeline=args.check_timeline))
        if args.measure_resources:
            data = report["resources"]
            print(f"Resources: {data['samples']} playback samples, combined private memory up to "
                  f"{data['peakCombinedPrivateBytes'] / 1048576:.2f} MiB, {data['logBytes']} client log bytes.")
            if "stability" in data:
                steady = data["stability"]
                print(f"Steady state: {steady['samples']} samples after {steady['warmupSeconds']} s warmup, "
                      f"{len(steady['violations'])} growth alerts.")
        if args.with_status:
            live = report["statusTraffic"]
            print(f"Concurrent status: {live['observations']} checks, {live['deliveries']['GameStatus']} clock "
                  f"deliveries, {live['clientBusinessPublishes']} business publications.")
            if "stageSeconds" in live:
                print(f"Completed stage durations by round: {live['stageSecondsByRound']}, "
                      f"maximum clock error {live['maxClockErrorMs']} ms.")
        if args.read_only_input:
            tested = report["readOnlyInput"]
            print(f"Read-only: {tested['mode']}, feedback observed after {tested['observedAfterMs']} ms, "
                  "no infantry publications.")
        if args.check_continuous:
            counts = report["continuous"]
            queue = report["decodeQueue"]
            tail = counts["after4096Undelivered"] if args.check_timeline else counts["unsampledUndelivered"]
            print(f"Continuous: {counts['durationSeconds']:.3f} s, ID wraps at {counts['wrapInputs']}, "
                  f"{queue['delivered']}/{queue['decoded']} delivered, {queue['undelivered']} undelivered "
                  f"({queue['undelivered'] - tail} in the prefix, {tail} in the tail).")
        if args.check_full_latency or args.check_timeline:
            stats = report["fullLatency"]
            print(f"Full replay: {stats['within100ms']}/{stats['inputs']} within 100 ms, "
                  f"rank {stats['rank']} at {stats['p95Ns'] / 1e6:.4f} ms including startup and drain.")
        report["passed"] = True
        print(f"PASS: {report['sentFrames']} frames, {report['sentPackets']} packets, "
              f"Qt sink {report['displayAverageFps']:.3f} fps, no long gaps.")
    except Exception:
        report["error"] = traceback.format_exc()
        print(report["error"], file=sys.stderr)
    json_file(directory / "summary.json", report)
    raise SystemExit(0 if report["passed"] else 1)
