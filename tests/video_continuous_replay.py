"""Bounded send, receiver and trace checks for a continuous local infantry replay."""
import hashlib
import math
import struct

from check_hevc_decode import HEIGHT, WIDTH, nal_units
from check_mqtt_receive import require
from video_assembly_peaks import LIMITS
from video_frame_latency import receptions
from video_replay_samples import LIMIT, read_replay
from video_timeline import LIMIT as TIMELINE_LIMIT


# Input 4095 is 65535, the last sampled input is 0, the first omitted one is 1.
FIRST_ID = 65536 - LIMIT + 1
MAX_SOURCE_FRAMES = 4800
PAYLOAD = 1392
TIMELINE_SECONDS = (90, 1800)
BUDGETS = {
    90: dict(frames=8192, packets=131072, wireBytes=128 * 1024 * 1024, calls=65536),
    225: dict(frames=16384, packets=262144, wireBytes=256 * 1024 * 1024, calls=131072),
    640: dict(frames=49152, packets=786432, wireBytes=768 * 1024 * 1024, calls=393216),
    1800: dict(frames=131072, packets=2097152, wireBytes=2 * 1024 ** 3, calls=1048576),
}


class ContinuousCapture:
    """Digest payloads after successful sendto, without storing datagrams or whole frames."""

    def __init__(self, seconds=90, *, timeline=False):
        require(type(seconds) is int and seconds in BUDGETS, "Invalid continuous playback duration")
        require(not timeline or seconds in TIMELINE_SECONDS, "Timeline replay requires 90 or 1800 seconds")
        self.seconds = seconds
        self.timeline = timeline
        maximum = TIMELINE_LIMIT if timeline else LIMIT
        self.limits = dict(**BUDGETS[seconds], sampledInputs=maximum, sampledPictures=maximum)
        self.inputs = []
        self.inspected = 0
        self.random_access = []
        self.size = self.packets = self.part = 0
        self.length = 0
        self.digest = None

    def record(self, packet):
        require(8 < len(packet) <= 1400, "Invalid datagram length")
        require(self.packets < self.limits["packets"] and self.size + len(packet) <= self.limits["wireBytes"]
                and len(self.inputs) < self.limits["frames"], "Continuous replay exceeded the sender budget")
        wire, part, length = struct.unpack_from("!HHI", packet)
        index = len(self.inputs)
        require(wire == (FIRST_ID + index) % 65536 and part == self.part,
                f"Unexpected frame/fragment {wire}/{part} at input {index + 1}")
        remaining = length - part * PAYLOAD
        require(0 < length <= LIMITS["frameBytes"] and remaining > 0 and len(packet) == 8 + min(PAYLOAD, remaining),
                f"Invalid fragment length at input {index + 1}")
        if not part:
            self.digest = hashlib.sha256()
            self.length = length
        require(self.length == length, "Frame length changed between fragments")
        self.digest.update(memoryview(packet)[8:])
        self.packets += 1
        self.size += len(packet)
        self.part += 1
        if remaining <= PAYLOAD:
            self.inputs.append(dict(index=index + 1, frameId=wire, bytes=length, sha256=self.digest.hexdigest()))
            self.digest = None
            self.part = 0

    def check_access_unit(self, number, data):
        """Inspect the complete Annex B frame after its datagrams succeeded. Retain no video."""
        index = self.inspected + 1
        require(len(self.inputs) == index and self.inputs[-1] == dict(
            index=index, frameId=number, bytes=len(data), sha256=hashlib.sha256(data).hexdigest()),
            f"Successful fragments disagree with complete HEVC input {index}")
        slices = [(kind, start, end) for kind, start, end in nal_units(data) if kind < 32]
        require(slices and all(end >= start + 3 and kind == slices[0][0] for kind, start, end in slices)
                and [bool(data[start + 2] & 128) for _, start, _ in slices] == [True] + [False] * (len(slices) - 1),
                f"Invalid HEVC picture boundary at input {index}")
        kind = slices[0][0]
        random_access = 16 <= kind <= 21
        require(random_access == (index % 15 == 1), f"Unexpected HEVC key picture interval at input {index}")
        if random_access:
            self.random_access.append(dict(index=index, frameId=number, nalType=kind))
        self.inspected = index

    def check(self, frames, packets, sent):
        require(not self.part and self.digest is None and len(self.inputs) == len(frames) > LIMIT,
                "Truncated replay or missing unsampled tail")
        require(self.packets == packets == sum(frame[2] for frame in frames)
                and self.size == packets * 8 + sum(frame[1] for frame in frames),
                "Datagram totals differ from frame measurements")
        for i, (entry, frame) in enumerate(zip(self.inputs, frames, strict=True)):
            wire, size, count, start, end = frame
            require(entry["index"] == i + 1 and entry["frameId"] == wire == (FIRST_ID + i) % 65536
                    and entry["bytes"] == size and count == (size + PAYLOAD - 1) // PAYLOAD
                    and 0 < start <= end and (not i or frames[i - 1][4] <= start),
                    f"Unexpected completed frame at input {i + 1}")
        require(sent == self.inputs[:LIMIT], "Packetizer prefix differs from successfully sent bytes")
        if self.seconds == 1800:
            require(self.inspected == len(frames)
                    and [r["index"] for r in self.random_access] == list(range(1, len(frames) + 1, 15)),
                    "Missing successful HEVC picture observations")


def check_receiver(rows, view, frames, source_port):
    """Check the tail independently of the capped per-picture log."""
    wire, size, parts, _, _ = frames[-1]
    sender = f"127.0.0.1:{source_port}"
    last = size - (parts - 1) * PAYLOAD + 8
    require(view["udpHeaderLabel"] == f"最近有效包 · 来源 {sender} · 整包 {last} 字节 · 帧号 {wire}"
            f" · 分片号 {parts - 1} · 整帧 {size} 字节"
            and view["udpLastFrameLabel"] == f"最近完整帧 · 帧号 {wire} · 长度 {size} 字节 · 来源 {sender}",
            "Last packet, frame or source differs from the sender")
    expected = {
        "video.stopped": f"有效包 {sum(f[2] for f in frames)} · 丢弃 0",
        "video.assembly_summary": f"本机模拟组帧 · 完整帧 {len(frames)} · 丢帧 0（超时 0 · 冲突 0 · 超出预算 0）"
                                  " · 重复分片 0 · 迟到分片 0\n在途 0 帧 · 缓存 0 字节（0 片）",
        "video.decode_summary": f"本机模拟解码 · 等待输入 · 已解码 {len(frames)} 帧 · {WIDTH}×{HEIGHT}"
                                " · 排队 0 帧 / 0 字节 · 输入丢弃 0 帧",
    }
    for key, text in expected.items():
        require([row["detail"] for row in rows if row["event"] == key] == [text],
                f"Missing or inconsistent receiver summary: {key}")
    require(view["udpAssemblyLabel"] == expected["video.assembly_summary"]
            and view["videoDecodeLabel"] == expected["video.decode_summary"], "Window and stop counts disagree")


def delivery_counts(rows, inputs, queue, timing):
    """Check the sampled prefix against the full counters. No inferred input-to-output timestamps."""
    _, pictures, bounds = read_replay(rows, inputs)
    require(len(pictures) == LIMIT and all((x["width"], x["height"]) == (WIDTH, HEIGHT) for x in pictures),
            "Missing or wrong-sized sampled pictures")
    times = [p["presentedNs"] for p in pictures if p["presentedNs"] is not None]
    intervals, elapsed = timing["intervals"], timing["elapsedNs"]
    longest = timing["maxGapMs"]
    require(type(intervals) is int and type(elapsed) is int and type(timing["over100ms"]) is int
            and type(longest) in (int, float) and math.isfinite(longest) and 0 < longest
            and 0 <= timing["over100ms"] <= intervals, "Invalid delivery timing")
    # In this steady replay, the prefix must finish while the unsampled tail is still arriving.
    require(len(times) >= 2 and intervals + 1 > len(times) and times[-1] - times[0] < elapsed,
            "Delivery timing does not cover the sampled pictures and subsequent input")
    gaps = [b - a for a, b in zip(times, times[1:])]
    require(max(gaps) <= round(longest * 1e6) and sum(gap > 100_000_000 for gap in gaps) <= timing["over100ms"],
            "Sampled gaps exceed the reported display gaps")
    tail = queue["delivered"] - len(times)
    missing = queue["undelivered"] - (len(pictures) - len(times))
    require(bounds["omittedInputs"] == bounds["omittedPictures"] == len(inputs) - LIMIT
            and tail >= 0 and missing >= 0 and tail + missing == bounds["omittedPictures"]
            and queue["delivered"] >= intervals + 1, "Unaccounted tail or drain deliveries")
    return dict(trace=bounds, sampledDelivered=len(times),
                sampledUndelivered=[p["index"] for p in pictures if p["presentedNs"] is None],
                unsampledDelivered=tail, unsampledUndelivered=missing,
                whileReceiving=intervals + 1, drained=queue["delivered"] - intervals - 1)


def check_wraps(frames, seconds):
    """Use the one-based send ordinal, since a wire ID can now appear twice."""
    expected = [4096, 69632] if seconds == 1800 else [4096]
    indices = [i for i, frame in enumerate(frames, 1) if frame[0] == 0]
    require(indices == expected, "Missing or unexpected frame ID wrap")
    intervals = []
    for i in indices:
        require(i < len(frames), "No evidence after frame ID wrap")
        left, zero, right = frames[i - 2:i + 1]
        require((left[0], zero[0], right[0]) == (65535, 0, 1)
                and 0 < left[3] <= left[4] <= zero[3] <= zero[4] <= right[3] <= right[4],
                "Invalid neighbors at frame ID wrap")
        intervals.append(dict(index=i, beforeNs=zero[3] - left[4], afterNs=right[3] - zero[4]))
    return indices, intervals


def check_continuous(trace, sent, rows, report, samples, source_port):
    frames = trace.frames
    capture = trace.capture
    capture.check(frames, trace.packets, sent)
    count, source = len(frames), report["sourceFrames"]
    require(0 < source <= MAX_SOURCE_FRAMES and count >= source + 60,
            "Replay did not pass the nominal source loop by 60 frames")
    require(frames[-1][3] - frames[0][3] >= capture.seconds * 1_000_000_000
            and trace.last_at - trace.first_at >= capture.seconds,
            f"Less than {capture.seconds} seconds of continuous video")
    calls = trace.calls
    waits = len(trace.waits)
    require(waits > 0 and report["readerWaits"]["waits"] == waits, "Incomplete reader wait evidence")
    require(len(calls) + waits <= capture.limits["calls"] and sum(c.operation == "start" for c in calls) == 1
            and not any(c.operation == "flush" for c in calls), "Encoding restarted or exceeded the call budget")
    require(samples[0]["video"]["frame_id"] == FIRST_ID
            and samples[-1]["video"]["frame_id"] == (FIRST_ID + count) % 65536,
            "Simulator start or stop frame counter disagrees with the wire")
    group, = receptions(rows, 1)
    check_receiver(group, report["window"], frames, source_port)
    # A timeline has no legacy 4096-picture log. Its counts require the independently mapped output order.
    counts = {} if capture.timeline else delivery_counts(
        group, capture.inputs, report["decodeQueue"], report["displayWhileReceiving"])
    indices, intervals = check_wraps(frames, capture.seconds)
    duration = trace.last_at - trace.first_at
    if capture.seconds == 1800:
        counts.update(inspectedInputs=capture.inspected, keyPictures=len(capture.random_access), keyInterval=15)
        if capture.timeline:
            types = bytes(r["nalType"] for r in capture.random_access)
            counts["keyNalSha256"] = hashlib.sha256(types).hexdigest()
    return dict(**counts, firstFrameId=FIRST_ID, wrapInput=indices[0], wrapInputs=indices, wrapGaps=intervals,
                lastFrameId=frames[-1][0], encodedMbps=(capture.size - 8 * trace.packets) * 8 / duration / 1e6,
                sourcePort=source_port, calls=len(calls), totalCalls=len(calls) + waits, wireBytes=capture.size,
                minimumSeconds=capture.seconds, durationSeconds=duration)
