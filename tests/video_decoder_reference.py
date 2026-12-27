"""Reconstruct the precise compressed input of one local 30-minute replay."""
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import csv
import hashlib
import json
import re
import subprocess
from tempfile import TemporaryFile
from typing import NamedTuple

from check_hevc_decode import HEIGHT, WIDTH, check
from live_resources import MIB
from video_assembly_peaks import LIMITS
from video_continuous_replay import BUDGETS, FIRST_ID, PAYLOAD
from video_replay_resources import LOG_BYTES, positive
from video_replay_samples import LIMIT, read_replay
from video_replay_stability import DURATION
from simulator.server.video_streamer import hevc_stream_command

BUDGET = BUDGETS[DURATION]
NS = 1_000_000_000


class Frame(NamedTuple):
    delay_ns: int
    size: int
    digest: str


def bounded(path, limit):
    check(0 < path.stat().st_size <= limit, f"Missing or excessive evidence: {path.name}")
    with path.open("rb") as stream:
        data = stream.read(limit + 1)
    check(0 < len(data) <= limit, f"Invalid size for {path.name}")
    return data


def timeline(sent, rows, *, resource_window=None):
    """Replay the last-datagram times, not a nominal 60 Hz timer or wrapped IDs."""
    check(isinstance(sent, list) and 0 < len(sent) <= BUDGET["frames"], "Invalid replay length")
    frames = []
    total = packets = previous = origin = 0
    for i, (item, row) in enumerate(zip(sent, rows, strict=True)):
        size = item["bytes"]
        wire = (FIRST_ID + i) % 65536
        check(type(item["index"]) is int and item["index"] == i + 1 and type(item["frameId"]) is int
              and item["frameId"] == wire and positive(size) and size <= LIMITS["frameBytes"]
              and isinstance(item["sha256"], str) and re.fullmatch("[a-f0-9]{64}", item["sha256"]), f"Invalid input {i + 1}")
        parts = (size + PAYLOAD - 1) // PAYLOAD
        first, last = int(row["first_ns"]), int(row["last_ns"])
        check((int(row["frame"]), int(row["bytes"]), int(row["datagrams"])) == (wire, size, parts)
              and 0 < first and previous <= first <= last and (not i or last - previous < NS),
              f"Inconsistent frame or timing at input {i + 1}")
        if not i:
            origin = last
        packets += parts
        total += size + 8 * parts
        check(packets <= BUDGET["packets"] and total <= BUDGET["wireBytes"], "Replay exceeds packet budget")
        frames.append(Frame(last - origin, size, item["sha256"]))
        previous = last
    if resource_window is not None:
        # The sender records a monotonic observation just after recording the
        # successful last datagram. Do not use a schedule from another run.
        for actual, declared in zip((origin, previous), resource_window, strict=True):
            check(0 <= round(declared * NS) - actual <= NS // 10, "Unrelated replay time window")
    return frames, packets, total


def reference(folder, seconds):
    check(type(seconds) is int and seconds in (30, DURATION), "Choose a short check or the entire replay")
    report = json.loads(bounded(folder / "summary.json", MIB))
    sent = json.loads(bounded(folder / "packetized-inputs.json", 32 * MIB))
    raw = bounded(folder / "frames.csv", 16 * MIB).decode("ascii").splitlines()
    session = report["resources"]
    window = session["firstFrameAt"], session["lastFrameAt"]
    frames, packets, total = timeline(sent, csv.DictReader(raw), resource_window=window)
    continuous = report["continuous"]
    check(continuous["minimumSeconds"] == DURATION and DURATION * NS <= frames[-1].delay_ns < (DURATION + 5) * NS
          and len(frames) == report["sentFrames"] == continuous["inspectedInputs"]
          and packets == report["sentPackets"] and total == continuous["wireBytes"]
          and report["decodeQueue"]["accepted"] == report["decodeQueue"]["decoded"] == len(frames)
          and report["decodeQueue"]["rejected"] == 0, "Expected a complete 30-minute HEVC reference")
    log, = folder.glob("client-*.jsonl")
    rows = [json.loads(line) for line in bounded(log, LOG_BYTES).splitlines()]
    check(log.stem.endswith(f"-{session['client']['pid']}") and
          [json.loads(r["detail"]) for r in rows if r["event"] == "video.decode_queue"] == [report["decodeQueue"]],
          "Reference client and queue do not match the summary")
    _, pictures, _ = read_replay(rows, sent, allow_legacy=True)
    check(len(pictures) == LIMIT and all((p["width"], p["height"]) == (WIDTH, HEIGHT) for p in pictures),
          "Need the 1080p replay prefix")
    if seconds != DURATION:
        # Include a second beyond the last sample, just like the original live check.
        frames = frames[:bisect_left(frames, (seconds + 1) * NS, key=lambda f: f.delay_ns) + 1]
    return frames, [p["sha256"] for p in pictures[:len(frames)]]


def verified_frames(stream, frames):
    for index, frame in enumerate(frames, 1):
        data = stream.read(frame.size)
        check(len(data) == frame.size and hashlib.sha256(data).hexdigest() == frame.digest,
              f"Missing or different HEVC bytes at input {index}")
        yield data
    check(not stream.read(1), "Unexpected trailing HEVC data")


@contextmanager
def child(args, *, decode=False):
    """Reap our own child before joining any workers blocked on its pipes."""
    with TemporaryFile() as errors, subprocess.Popen(
            args, stdin=subprocess.PIPE if decode else subprocess.DEVNULL, stdout=subprocess.PIPE,
            stderr=errors, bufsize=256 * 1024, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as proc:
        try:
            yield proc
            code = proc.wait(timeout=5)
            errors.seek(0)
            text = errors.read(65537)
            check(code == 0 and len(text) <= 65536 and not (decode and text.strip()),
                  f"Unexpected FFmpeg exit or diagnostics ({code}): {text[-500:]!r}")
        finally:
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=5)


def reconstruct(recording, frames, target, ffmpeg):
    """Keep x265's log level: it is part of the encoded parameter string."""
    check(recording.is_file(), "Expected a local recording")
    args = hevc_stream_command(str(recording.resolve()))
    check(args[:4] == ["ffmpeg", "-re", "-stream_loop", "-1"] and args[-3:] == ["-f", "hevc", "-"],
          "Recheck simulator encoder arguments")
    args = [str(ffmpeg), "-nostdin", "-nostats", "-hide_banner", "-xerror", *args[2:-3],
            "-frames:v", str(len(frames)), *args[-3:]]

    def copy(pipe):
        for i, data in enumerate(verified_frames(pipe, frames), 1):
            check(target.write(data) == len(data), "Short temporary HEVC write")
            if i % 10000 == 0:
                print(f"Reconstructed {i}/{len(frames)} verified inputs", flush=True)

    with ThreadPoolExecutor(max_workers=1) as pool, child(args) as proc:
        pool.submit(copy, proc.stdout).result(timeout=60 + len(frames) / 30)
    target.flush()
