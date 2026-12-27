"""Replay the same measured inputs into two isolated FFmpeg decoders on Windows."""
import argparse
from concurrent.futures import FIRST_COMPLETED, FIRST_EXCEPTION, Future, ThreadPoolExecutor, wait
import csv
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import shutil
from tempfile import TemporaryFile
from threading import Event
import time
import traceback

from check_hevc_decode import HEIGHT, ROOT, WIDTH, check, json_file
from live_resources import INTERVAL
from video_decoder_reference import NS, child, reconstruct, reference, verified_frames
import video_replay_resources as resources
import video_replay_stability as stability

PIXELS = WIDTH * HEIGHT * 3 // 2
MAX_SLIP = NS // 10


def decoder_command(ffmpeg, threads):
    # Match the client's live software path. Only the Y4M destination changes.
    check(type(threads) is int and threads in (2, 1), "Invalid HEVC thread count")
    return [str(ffmpeg), "-hide_banner", "-nostdin", "-y", "-loglevel", "error",
            "-protocol_whitelist", "pipe", "-hwaccel", "none", "-c:v", "hevc",
            "-threads", str(threads), "-max_pixels", str(WIDTH * 1088), "-err_detect", "explode",
            "-probesize", "32", "-analyzeduration", "1", "-max_error_rate", "1", "-filter_threads", "1",
            "-f", "hevc", "-i", "pipe:0", "-map", "0:v:0", "-fps_mode", "passthrough",
            "-pix_fmt", "yuv420p", "-f", "yuv4mpegpipe", "-flush_packets", "1", "pipe:1"]


def feed(pipe, source, frames, first):
    writes = []
    start = 0
    for item, data in zip(frames, verified_frames(source, frames), strict=True):
        due = start + item.delay_ns
        remaining = due - time.monotonic_ns()
        if remaining > 0:
            time.sleep(remaining / NS)
        begin = time.monotonic_ns()
        check(pipe.write(data) == len(data), "Partial HEVC pipe write")
        pipe.flush()
        writes.append((begin, time.monotonic_ns()))
        if len(writes) == 1:
            start = writes[0][1]
            first.set_result(start)
    pipe.close()
    return writes


def receive(pipe, count, expected, activity=None):
    """Check the entire reference prefix, then compare both runs at every output ordinal."""
    header = pipe.readline(1025)
    fields = header.split()
    check(0 < len(header) <= 1024 and header.endswith(b"\n") and fields[:1] == [b"YUV4MPEG2"]
          and [v for v in fields[1:] if v[:1] in (b"W", b"H", b"F", b"C")]
          == [b"W1920", b"H1080", b"F60:1", b"C420mpeg2"], "Unexpected decoder stream header")
    check(0 < len(expected) <= count, "Invalid reference picture count")
    pixels = bytearray(PIXELS)
    pictures = []
    for i in range(count):
        check(pipe.readline(64) == b"FRAME\n" and pipe.readinto(pixels) == PIXELS,
              f"Missing or truncated YUV picture {i + 1}")
        now = time.monotonic_ns()
        digest = hashlib.sha256(pixels).hexdigest()
        check(i >= len(expected) or digest == expected[i], f"Different pixels at picture {i + 1}")
        pictures.append((now, digest))
        if activity is not None:
            activity.set()
    check(not pipe.read(1), "Extra output after the final picture")
    return pictures


def sample_report(rows, start, last, seconds, executable, parent, identity, *, role="decoder"):
    """Use the ordinary ceilings for a single process with no external window driver."""
    check(role in resources.LIMITS, "Unknown process role")
    check(type(seconds) is int and seconds in (30, stability.DURATION)
          and len(rows) == seconds // INTERVAL and seconds <= last - start < seconds + INTERVAL,
          "Incomplete decoder measurement")
    for i, row in enumerate(rows, 1):
        offset = INTERVAL * i
        check(type(row["offset"]) is int and row["offset"] == offset
              and start + offset <= row["requestedAt"] <= row["at"] <= min(last, start + offset + 1),
              f"Missing or late sample at {offset}s")
        check(resources.check_process(row[role], executable, parent) == identity
              and identity[0] != parent, f"{role} changed during observation")
    high = resources.usage(rows, role, include_driver=False)
    limits = resources.LIMITS[role]
    violations = [k for k, limit in limits.items() if high[k] > limit]
    metrics = {}
    if seconds == stability.DURATION:
        active = rows[stability.WARMUP // INTERVAL:]
        for key in stability.LIMITS:
            item = stability.inspect_metric([r[role][key] for r in active], key)
            metrics[key] = item
            violations.extend(key + "." + reason for reason in item["failures"])
    first, final = rows[0][role], rows[-1][role]
    cpu = final["cpuUs"] - first["cpuUs"]
    check(cpu > 0, f"No CPU progress for {role}")
    return dict(pid=identity[0], startedUs=identity[1], samples=len(rows), maxima=high, limits=limits,
                pageFaults=final["pageFaults"] - first["pageFaults"],
                meanCores=cpu / ((rows[-1]["at"] - rows[0]["at"]) * 1e6),
                metrics=metrics, violations=violations)


def timing(frames, start, writes, pictures):
    check(len(frames) == len(writes) == len(pictures) > 1, "Wrong decoder input or output count")
    ends = [end for _, end in writes]
    decoded = [at for at, _ in pictures]
    slip = [end - start - f.delay_ns for end, f in zip(ends, frames)]
    check(ends[0] == start and all(a <= b for a, b in writes) and all(v >= 0 for v in slip)
          and all(a[1] <= b[0] for a, b in zip(writes, writes[1:]))
          and all(a <= b for a, b in zip(decoded, decoded[1:])) and decoded[0] >= writes[0][0],
          "Reversed decode or input timestamps")
    span = decoded[-1] - decoded[0]
    check(span > 0, "No decode interval")
    return dict(frames=len(frames), inputStartNs=start, lastWriteNs=ends[-1],
                maxWriteSlipNs=max(slip), maxWriteNs=max(b - a for a, b in writes),
                maxOutputGapNs=max(b - a for a, b in zip(decoded, decoded[1:])),
                firstOutputNs=decoded[0], lastOutputNs=decoded[-1],
                outputFps=(len(decoded) - 1) * NS / span,
                afterFinalWrite=sum(x > ends[-1] for x in decoded))


def check_activity(activity, last, offset):
    # A blocked input pipe can leave both workers waiting on the same child.
    # Abort after two empty sampling intervals instead of waiting 30 minutes.
    if activity.is_set():
        activity.clear()
        return offset
    check(offset - last < 2 * INTERVAL, "No decoded pictures for two sampling intervals")
    return last


def observe(proc, seconds, start, jobs, log, activity):
    import psutil

    process = psutil.Process(proc.pid)
    check(process.cmdline() == proc.args, "Unexpected live decoder arguments")
    identity = proc.pid, round(process.create_time() * 1e6)
    rows = []
    last = 0
    for offset in range(INTERVAL, seconds + 1, INTERVAL):
        due = start + offset * NS
        while time.monotonic_ns() < due:
            done, _ = wait(jobs, max(0, (due - time.monotonic_ns()) / NS), return_when=FIRST_COMPLETED)
            for job in done:
                job.result()
                raise AssertionError("Playback ended before the final sample")
        requested = time.monotonic()
        sample = resources.measure(process)
        row = dict(offset=offset, requestedAt=requested, at=time.monotonic(), decoder=sample)
        rows.append(row)
        print(json.dumps(row), file=log, flush=True)
        last = check_activity(activity, last, offset)
        if offset % 300 == 0:
            print(f"Decoder {proc.pid} sampled through {offset}s", flush=True)
    done, pending = wait(jobs, timeout=15, return_when=FIRST_EXCEPTION)
    for job in done:
        job.result()
    check(not pending, "Decoder did not drain on time")
    return rows, identity


def run_one(folder, frames, source, expected, ffmpeg, threads, seconds):
    args = decoder_command(ffmpeg, threads)
    prefix = folder / f"decode-{threads}"
    source.seek(0)
    with prefix.with_suffix(".jsonl").open("x", encoding="utf-8") as log:
        with ThreadPoolExecutor(max_workers=2) as pool, child(args, decode=True) as proc:
            first, activity = Future(), Event()
            rx = pool.submit(receive, proc.stdout, len(frames), expected, activity)
            tx = pool.submit(feed, proc.stdin, source, frames, first)
            done, _ = wait([tx, rx, first], timeout=5, return_when=FIRST_COMPLETED)
            for ready in done:
                ready.result()
            check(first.done(), "Decoder did not accept the first input on time")
            start = first.result()
            rows, identity = observe(proc, seconds, start, [tx, rx], log, activity)
        end = time.monotonic_ns()
    writes, pictures = tx.result(), rx.result()
    with prefix.with_suffix(".csv").open("x", newline="", encoding="ascii") as log:
        out = csv.writer(log)
        # Input and output ordinals are independent. Do not infer per-picture latency here.
        out.writerow(["ordinal", "scheduled_ns", "write_begin_ns", "write_end_ns", "output_ns", "sha256"])
        for i, (item, write, picture) in enumerate(zip(frames, writes, pictures, strict=True), 1):
            out.writerow([i, start + item.delay_ns, *write, *picture])
    times = timing(frames, start, writes, pictures)
    data = sample_report(rows, start / NS, times["lastWriteNs"] / NS, seconds, ffmpeg, os.getpid(), identity)
    if times["maxWriteSlipNs"] > MAX_SLIP:
        data["violations"].append("inputSchedule")
    if times["outputFps"] < 55:
        data["violations"].append("decodeRate")
    data.update(command=args, timing=times, checkedPictures=len(expected), exitCode=proc.returncode,
                drainAndExitMs=(end - times["lastWriteNs"]) / 1e6, passed=not data["violations"])
    print(f'{threads} thread(s), {len(pictures)} pictures, {data["violations"]}', flush=True)
    return data, [digest for _, digest in pictures]


def compare(args, folder, report):
    path = shutil.which("ffmpeg")
    check(path is not None, "FFmpeg is missing from PATH")
    ffmpeg = Path(path).resolve()
    frames, expected = reference(args.replay, args.seconds)
    size = sum(f.size for f in frames)
    report.update(replay=str(args.replay.resolve()), seconds=args.seconds, frames=len(frames),
                  compressedBytes=size, referencePictures=len(expected), checkSteadyState=args.seconds == stability.DURATION,
                  maxWriteSlipNs=MAX_SLIP, runs=[])
    with (args.hevc.open("rb") if args.hevc else TemporaryFile(dir=folder)) as source:
        if not args.hevc:
            reconstruct(args.recording, frames, source, ffmpeg)
        check(source.seek(0, os.SEEK_END) == size, "Unexpected HEVC size")
        for threads in (2, 1):
            data, expected = run_one(folder, frames, source, expected, ffmpeg, threads, args.seconds)
            report["runs"].append(data)
            json_file(folder / "summary.json", report)
    report.update(matchingOutputs=len(expected), passed=all(item["passed"] for item in report["runs"]))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, required=True, help="Folder of a complete 1800 s pacing check")
    parser.add_argument("--seconds", type=int, choices=(30, stability.DURATION), default=30,
                        help="Short smoke check (default) or full 30-minute stability comparison per process")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--recording", type=Path, default=ROOT / "simulator/resources/videos/demo-1080p60-hevc.mp4")
    source.add_argument("--hevc", type=Path, help="Optional exact concatenation of the measured HEVC inputs")
    args = parser.parse_args()
    folder = ROOT / "logs" / datetime.now().strftime("check-video-decoder-%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print("Decoder evidence:", folder, flush=True)
    report = dict(passed=False)
    try:
        compare(args, folder, report)
    except Exception:
        report["error"] = traceback.format_exc()
        raise
    finally:
        json_file(folder / "summary.json", report)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
