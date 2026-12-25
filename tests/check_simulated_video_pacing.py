"""Replay a local 1080p60 recording through the web simulator sender and the normal Qt window.

The default is the 62.7-second recording from the reported incident (kept locally).
Use --recording to test another 1080p60 MP4 with compressed pictures larger than 64 KiB.
"""
import argparse
import asyncio
from contextlib import AsyncExitStack
import csv
from datetime import datetime
from fractions import Fraction
import json
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import time
import traceback
import uuid

from amqtt.broker import Broker
from check_hevc_decode import json_file
from check_mqtt_receive import ROOT, require
from check_udp_receive import exclusive_udp, open_window
from simulator.server import video_streamer
from video_delivery_samples import check_deliveries
from video_input_samples import check_inputs, observe_sender
from video_sender_timing import SenderCall, save_sender_timing


class MeasuredSocket:
    """Observe successful datagrams and each complete outgoing frame on the sender thread."""

    def __init__(self, sock):
        self.sock = sock
        self.packets = 0
        self.frames = []
        self.first_ns = 0
        self.calls = []

    def record(self, operation, start, end, size, outputs):
        self.calls.append(SenderCall(len(self.frames), operation, start, end, size, outputs))

    def sendto(self, packet, target):
        before = time.perf_counter_ns()
        count = self.sock.sendto(packet, target)
        after = time.perf_counter_ns()
        require(count == len(packet), "Short UDP send")
        frame, part, size = struct.unpack_from("!HHI", packet)
        self.packets += 1
        if part == 0:
            self.first_ns = before
        if part * 1392 + count - 8 == size:
            self.frames.append((frame, size, part + 1, self.first_ns, after))
        return count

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


async def verify(path, configuration, evidence, report):
    frame_count = recording_frames(path)
    # Keep streaming into the next cycle to include seek/decoder restart stalls.
    target_frames = frame_count + 60
    with exclusive_udp(0) as reservation:
        port = reservation.getsockname()[1]
    broker = Broker({
        "listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
        "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}},
    })
    async with AsyncExitStack() as services:
        await broker.start()
        services.push_async_callback(broker.shutdown)
        mqtt_port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        title = "RM27 local video cadence " + uuid.uuid4().hex
        config = evidence / "infantry.json"
        json_file(config, {"mode": "simulation", "seat": "infantry",
                           "window": {"width": 960, "height": 760, "title": title},
                           "mqtt": {"host": "127.0.0.1", "port": mqtt_port, "robotId": 3},
                           "video": {"bindAddress": "127.0.0.1", "port": port}})
        async with open_window(config, title, configuration, trace_video=True) as window:
            await window.observe("session ready", connectionValue="^订阅就绪$", videoPreviewStatus="^等待模拟画面$")
            waiting = await window.action("capturePreview")
            sent_inputs = services.enter_context(observe_sender(video_streamer))
            streamer = MeasuredStreamer("127.0.0.1", port)
            trace = streamer.sock
            try:
                streamer.start()
                require(streamer.set_video_file(str(path)) and streamer.start_streaming(), "Recording did not start")
                await window.observe("playing the recording", videoPreviewStatus="^正在播放$")
                playing = await window.action("capturePreview")
                require(playing["rgb"] != waiting["rgb"], "The displayed recording still matches the empty surface")
                shutil.copyfile(evidence / "capture.png", evidence / "playing.png")
                deadline = time.monotonic() + target_frames / 60 * 2 + 10
                while len(trace.frames) < target_frames:
                    require(streamer.is_streaming, f"Sender stopped early: {streamer.error}")
                    require(time.monotonic() < deadline, "Sender failed to finish one full recording")
                    await asyncio.sleep(0.02)
            finally:
                streamer.stop()
            require(not streamer._worker.is_alive() and streamer.ffmpeg_process is None and trace.sock.fileno() == -1,
                    "Sender still active at timing cutoff")
            # The looping sender can finish another picture before stop. Count every datagram it actually sent.
            with (evidence / "frames.csv").open("w", encoding="utf-8", newline="") as file:
                writer = csv.writer(file)
                writer.writerow(("frame", "bytes", "datagrams", "first_ns", "last_ns"))
                writer.writerows(trace.frames)
            report.update(sourceFrames=frame_count, sentFrames=len(trace.frames), sentPackets=trace.packets,
                          maxFrameBytes=max(row[1] for row in trace.frames))
            report.update(save_sender_timing(evidence, trace.frames, trace.calls, frame_count))
            await window.observe("last frame is marked stale", videoPreviewStatus="^画面已过期$")
            await window.action("diagnosticsTab")
            view = await window.observe("decoder drained", videoDecodeLabel=r"等待输入.*已解码 [1-9]\d* 帧")
            report["window"] = view

    with exclusive_udp(port):
        pass
    rows = [json.loads(line) for line in next(evidence.glob("client-*.jsonl")).read_text(encoding="utf-8").splitlines()]
    json_file(evidence / "sent-inputs.json", [sent_inputs])
    check_inputs(rows, [sent_inputs])
    check_deliveries(rows)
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
    check_pacing(report)
    check_decode_queue(report)


def check_decode_queue(report):
    queue = report["decodeQueue"]
    counts = {"accepted", "rejected", "peakFrames", "peakBytes", "clearedOnError", "clearedOnStop",
              "decoded", "delivered", "undelivered"}
    require(set(queue) == counts | {"firstRejection"} and
            all(type(queue[key]) is int and queue[key] >= 0 for key in counts),
            f"Invalid decoder queue summary: {queue}")
    require(not (queue["rejected"] or queue["clearedOnError"] or queue["clearedOnStop"])
            and queue["firstRejection"] is None, f"Rejected or cleared decoder input: {queue}")
    sent = report["sentFrames"]
    require(queue["accepted"] == queue["decoded"] == sent, f"Incomplete decoder input or output: {queue}")
    require(0 < queue["peakFrames"] <= min(32, sent)
            and report["maxFrameBytes"] <= queue["peakBytes"] <= 4 * 1024 * 1024,
            f"Missing or out-of-budget queue peak: {queue}")
    # Delivery counts include drain, while the timing window ends at the last accepted input.
    require(queue["delivered"] + queue["undelivered"] == sent
            and queue["delivered"] > report["displayWhileReceiving"]["intervals"],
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
    require(coverage >= 0.9, "GUI intervals covered less than 90% of the stream")
    require(report["sendOver100ms"] == 0, f"Sender stalled: {report['sendMaxGapMs']} ms")
    require(timing["over100ms"] == 0, f"Display stalled during input: {timing}")
    # Compare before rounding, including when a displayed value rounds up to 55.
    require(intervals * 1_000_000_000 >= 55 * elapsed_ns,
            f"Qt sink delivery below 55 fps: {intervals} intervals in {elapsed_ns} ns")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Debug")
    parser.add_argument("--recording", type=Path, default=ROOT / "simulator/resources/videos/demo-1080p60-hevc.mp4")
    args = parser.parse_args()
    directory = ROOT / "logs" / datetime.now().strftime("check-simulated-pacing-%Y%m%d-%H%M%S-%f")
    directory.mkdir(parents=True)
    report = {"passed": False, "recording": str(args.recording.resolve()), "configuration": args.configuration,
              "timingWindow": "One loop plus at least 60 more frames. Consecutive successful UDP sends "
                              "between frames and first deliveries of new pictures to Qt up to the last accepted input; "
                              "excludes initial startup and the final decoder drain."}
    print(f"Qt recording cadence evidence: {directory}", flush=True)
    try:
        asyncio.run(verify(args.recording.resolve(), args.configuration, directory, report))
        report["passed"] = True
        print(f"PASS: {report['sentFrames']} frames, {report['sentPackets']} packets, "
              f"Qt sink {report['displayAverageFps']:.3f} fps, no long gaps.")
    except Exception:
        report["error"] = traceback.format_exc()
        print(report["error"], file=sys.stderr)
    json_file(directory / "summary.json", report)
    raise SystemExit(0 if report["passed"] else 1)
