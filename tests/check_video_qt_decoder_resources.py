"""Observe the Windows Qt stream decoder and its own FFmpeg child on one measured replay."""
import argparse
from bisect import bisect_left
from concurrent.futures import ThreadPoolExecutor
import csv
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
from tempfile import TemporaryDirectory
import time
import traceback

from check_hevc_decode import ROOT, check, json_file, probe_environment
from check_video_decoder_resources import MAX_SLIP, decoder_command, sample_report, timing
from live_resources import INTERVAL, MIB
from video_decoder_reference import DURATION, NS, bounded, reconstruct, reference
import video_replay_resources as resources
import video_replay_stability as stability
from video_timeline_latency import check_key_pictures, measure, read_map, read_run, same

TARGET = "RM27_HevcStreamResourceProbe.exe"
HEADER = ["ordinal", "begin_ns", "end_ns", "queued_frames", "queued_bytes", "output_ns", "sha256"]


def replay_inputs(folder, mapping, seconds):
    """Use the old 4096-picture evidence with an independent map or a new full timeline."""
    if mapping is not None:
        frames, prefix = reference(folder, DURATION)
        table = read_map(mapping, frames)
    else:
        report = json.loads(bounded(folder / "summary.json", MIB))
        check(report["continuous"]["minimumSeconds"] == DURATION, "Expected a full 30-minute reference")
        frames, sent, group = read_run(folder, report)
        table = read_map(folder, frames)
        check_key_pictures(folder, report["continuous"], table)
        _, stats, window, counts = measure(group, sent, table, report["displayWhileReceiving"])
        same(stats, report["fullLatency"], "reference latency")
        same(window, report["verifiedDisplayWindow"], "reference display window")
        for key, value in counts.items():
            same(report["continuous"][key], value, key)
        prefix = []
    check(DURATION * NS <= frames[-1].delay_ns < (DURATION + INTERVAL) * NS, "Wrong replay duration")
    pixels = [item["pixelSha256"] for item in sorted(table, key=lambda item: item["outputIndex"])]
    check(prefix == pixels[:len(prefix)], "Different reference decoder prefix")
    if seconds != DURATION:
        check(seconds == 30, "Choose a 30- or 1800-second replay")
        stop = bisect_left(frames, (seconds + 1) * NS, key=lambda f: f.delay_ns) + 1
        # A final B-frame may move across the cut. Reject an incomplete presentation prefix.
        check({r["outputIndex"] for r in table[:stop]} == set(range(1, stop + 1)), "Reordered cut boundary")
        return frames[:stop], pixels[:stop]
    return frames, pixels


def plan(frames):
    return b"".join(struct.pack("!IQI32s", i, f.delay_ns, f.size, bytes.fromhex(f.digest))
                    for i, f in enumerate(frames, 1))


def check_rows(rows, frames, pixels, summary):
    """Do not subtract the two ordinals: input N need not be responsible for picture N."""
    n = len(frames)
    check(1 < n == len(pixels) == summary["inputs"] == summary["outputs"] <= 131072, "Wrong probe totals")
    check(next(rows, None) == HEADER, "Wrong probe columns")
    writes, pictures = [], []
    peak_frames = peak_bytes = 0
    sizes = [0]
    for i, (frame, pixel) in enumerate(zip(frames, pixels, strict=True), 1):
        row = next(rows, None)
        check(row and len(row) == len(HEADER) and row[0] == str(i)
              and all(re.fullmatch("[0-9]{1,19}", field) for field in row[1:-1]), f"Invalid probe record {i}")
        begin, end, queued, size, output = map(int, row[1:-1])
        sizes.append(sizes[-1] + frame.size)
        check(1 <= queued <= min(i, 32) and 0 < size <= 4 * MIB and size == sizes[i] - sizes[i - queued],
              f"Invalid decoder queue at input {i}")
        check(row[-1] == pixel, f"Different pixels at decoded picture {i}")
        peak_frames = max(queued, peak_frames)
        peak_bytes = max(size, peak_bytes)
        writes.append((begin, end))
        pictures.append((output, pixel))
    check(next(rows, None) is None, "Extra probe rows")
    start = writes[0][1]
    check(all(begin >= start + f.delay_ns for (begin, _), f in zip(writes[1:], frames[1:])),
          "Submitted before the recorded deadline")
    times = timing(frames, start, writes, pictures)
    finish = summary["finishedNs"]
    check(type(finish) is int and max(writes[-1][1], pictures[-1][0]) <= finish <= writes[-1][1] + 16 * NS,
          "Invalid decoder stop clock")
    active = [at for at, _ in pictures if at <= writes[-1][1]]
    check(len(active) > 1, "Missing outputs during input")
    return dict(**times, peakQueuedFrames=peak_frames, peakQueuedBytes=peak_bytes,
                maxActiveGapNs=max(b - a for a, b in zip(active, active[1:])),
                drainMs=(finish - writes[-1][1]) / 1e6)


def check_command(args, ffmpeg):
    check(args and Path(args[0]).name.lower() in ("ffmpeg", "ffmpeg.exe") and Path(ffmpeg).name.lower() == "ffmpeg.exe"
          and args[1:-1] == decoder_command(ffmpeg, 2)[1:-1]
          and re.fullmatch(r"\\\\\.\\pipe\\rm27-hevc-[\da-f]{8}(?:-[\da-f]{4}){3}-[\da-f]{12}", args[-1]),
          "Unexpected FFmpeg settings or named pipe")


def process_report(rows, run, seconds, times):
    """Sampling starts just after the first acceptance, bracketed by the controller's two readings."""
    before, start = run["requestedAt"], run["startedAt"]
    span = (times["lastWriteNs"] - times["inputStartNs"]) / NS
    check(0 < before <= start <= before + .1 and seconds <= span < seconds + INTERVAL,
          "Ambiguous input start or duration")
    # Require each sample to fall in the valid interval even for the earliest possible first submission.
    last = before + span
    check(all(r["at"] <= before + r["offset"] + 1 for r in rows), "Late observation")
    check(run["exitCode"] == 0 and run["childExited"] is True and run["exitedAt"] >= last,
          "Incomplete decoder shutdown")
    check_command(run["command"], run["ffmpeg"])
    ids = run["monitorPid"], run["clientPid"], run["decoderPid"]
    check(len(set(ids)) == 3 and all(type(pid) is int and pid > 0 for pid in ids), "Ambiguous process IDs")
    results = {}
    failures = []
    for role, parent, key in (("client", ids[0], "probe"), ("decoder", ids[1], "ffmpeg")):
        identity = run[role + "Pid"], run[role + "StartedUs"]
        results[role] = sample_report(rows, start, last, seconds, Path(run[key]), parent, identity, role=role)
        failures.extend(role + "." + item for item in results[role]["violations"])
    pair = [r["client"]["privateBytes"] + r["decoder"]["privateBytes"] for r in rows]
    if max(pair) > resources.PAIR_BYTES:
        failures.append("pair.privateBytes")
    if sum(data["meanCores"] for data in results.values()) > resources.PAIR_CORES:
        failures.append("pair.cpu")
    metric = None
    if seconds == DURATION:
        metric = stability.inspect_metric(pair[stability.WARMUP // INTERVAL:], "privateBytes")
        failures.extend("pair.privateBytes." + reason for reason in metric["failures"])
    if times["maxWriteSlipNs"] > MAX_SLIP:
        failures.append("inputSchedule")
    if times["outputFps"] < 55:
        failures.append("decodeRate")
    return dict(**results, peakCombinedPrivateBytes=max(pair), pairTrend=metric, samples=len(rows),
                violations=failures, passed=not failures)


def review(folder, frames, pixels, seconds):
    check(bounded(folder / "input-plan.bin", 32 * MIB) == plan(frames), "Different probe input plan")
    run = json.loads(bounded(folder / "process.json", MIB))
    summary = run["result"]
    check(summary["pid"] == run["clientPid"] and Path(run["probe"]).name == TARGET, "Different probe identity")
    check((folder / "probe.log").stat().st_size == 0, "Unexpected probe diagnostics")
    raw = bounded(folder / "timing.csv", 32 * MIB)
    times = check_rows(csv.reader(raw.decode("ascii").splitlines(), strict=True), frames, pixels, summary)
    rows = [json.loads(line) for line in bounded(folder / "resources.jsonl", MIB).splitlines()]
    return dict(timing=times, **process_report(rows, run, seconds, times))


def wait_until(proc, due):
    # A timed process wait can return slightly early. Check the clock again before sampling.
    while (remaining := due - time.monotonic()) > 0:
        try:
            proc.wait(timeout=remaining)
        except subprocess.TimeoutExpired:
            continue
        raise AssertionError("Probe exited before the next process sample")


def observe(proc, host, ffmpeg, seconds, run, log):
    import psutil

    child = None
    start = run["startedAt"]
    for offset in range(INTERVAL, seconds + 1, INTERVAL):
        wait_until(proc, start + offset)
        requested = time.monotonic()
        check(proc.poll() is None and host.is_running(), f"Probe stopped before sample {offset}")
        current = resources.own_decoder(host, ffmpeg)
        if child is None:
            child = current
            run.update(decoderPid=child.pid, decoderStartedUs=round(child.create_time() * 1e6),
                       command=child.cmdline())
            check_command(run["command"], ffmpeg)
        check(child == current and child.is_running(), "Decoder restarted during replay")
        row = dict(offset=offset, requestedAt=requested, client=resources.measure(host),
                   decoder=resources.measure(child), availableBytes=psutil.virtual_memory().available,
                   at=time.monotonic())
        print(json.dumps(row), file=log, flush=True)
        if offset % 300 == 0:
            print(f"Sampled Qt probe {host.pid} and decoder {child.pid} through {offset}s", flush=True)
    run.update(exitCode=proc.wait(timeout=25), exitedAt=time.monotonic(), childExited=not child.is_running())


def collect(folder, clip, config, seconds, ffmpeg):
    import psutil

    probe, env = probe_environment(config, target=TARGET)
    run = dict(probe=str(probe), ffmpeg=str(ffmpeg), monitorPid=os.getpid(),
               systemBytes=psutil.virtual_memory().total, logicalProcessors=psutil.cpu_count())
    errors = folder / "probe.log"
    with (folder / "resources.jsonl").open("x", encoding="utf-8") as log, errors.open("xb") as err, \
            ThreadPoolExecutor(max_workers=1) as pool, subprocess.Popen(
                [str(probe), str(clip.resolve())], cwd=folder, env=env, stdin=subprocess.PIPE,
                stdout=subprocess.PIPE, stderr=err, creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        host = psutil.Process(proc.pid)
        try:
            run.update(clientPid=proc.pid, clientStartedUs=round(host.create_time() * 1e6))
            check(pool.submit(proc.stdout.readline, 256).result(timeout=10).strip() == b"ready",
                  "Probe failed to initialize. See probe.log")
            run["requestedAt"] = time.monotonic()
            proc.stdin.write(b"G\n")
            proc.stdin.close()
            check(pool.submit(proc.stdout.readline, 256).result(timeout=5).strip() == b"started",
                  "Probe did not accept the first input")
            run["startedAt"] = time.monotonic()
            observe(proc, host, ffmpeg, seconds, run, log)
            check(run["exitCode"] == 0 and err.tell() == 0, "Unexpected probe exit or diagnostics. See probe.log")
            run["result"] = json.loads(proc.stdout.read(4096))
            check(not proc.stdout.read(1), "Unexpected trailing probe output")
        finally:
            # Only reap children still attached to this specific probe if observation fails.
            if proc.poll() is None:
                try:
                    for child in host.children():
                        if child.ppid() == proc.pid and Path(child.exe()).resolve() == ffmpeg:
                            child.kill()
                            child.wait(timeout=5)
                except psutil.NoSuchProcess:
                    pass
                finally:
                    if proc.poll() is None:
                        proc.kill()
                    proc.wait(timeout=5)
            json_file(folder / "process.json", run)


def verify(args, folder, report):
    executable = shutil.which("ffmpeg")
    check(executable, "Missing FFmpeg")
    ffmpeg = Path(executable).resolve()
    frames, pixels = replay_inputs(args.replay, args.mapping, args.seconds)
    size = sum(f.size for f in frames)
    report.update(configuration=args.configuration, seconds=args.seconds, frames=len(frames),
                  replay=args.replay.name, mapping=(args.mapping or args.replay).name, compressedBytes=size,
                  checkSteadyState=args.seconds == DURATION, maxSubmitSlipNs=MAX_SLIP)
    (folder / "input-plan.bin").write_bytes(plan(frames))
    print(f"Verified reference for {len(frames)} inputs and pictures", flush=True)
    with TemporaryDirectory(prefix="rm27-qt-decoder-") as tmp:
        clip = args.hevc
        if clip is None:
            clip = Path(tmp) / "sent.hevc"
            with clip.open("xb") as stream:
                reconstruct(args.recording, frames, stream, ffmpeg)
        check(clip.is_file() and clip.stat().st_size == size, "Wrong length for scheduled HEVC input")
        collect(folder, clip, args.configuration, args.seconds, ffmpeg)
    report.update(review(folder, frames, pixels, args.seconds))
    print(f"Decoded {len(pixels)} pictures, {report['timing']['outputFps']:.3f} fps, "
          f"violations {report['violations']}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Release", "Debug"), default="Release")
    parser.add_argument("--replay", type=Path, required=True, help="Full 30-minute timeline or legacy run")
    parser.add_argument("--mapping", type=Path, help="Independent full reference folder for legacy prefix logs")
    parser.add_argument("--seconds", type=int, choices=(30, DURATION), default=30)
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--recording", type=Path, default=ROOT / "simulator/resources/videos/demo-1080p60-hevc.mp4")
    source.add_argument("--hevc", type=Path, help="Exact concatenated inputs for this duration only")
    args = parser.parse_args()
    folder = ROOT / "logs" / datetime.now().strftime("check-qt-decoder-%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    report = dict(passed=False)
    print("Qt decoder evidence:", folder, flush=True)
    try:
        verify(args, folder, report)
    except Exception:
        report["error"] = traceback.format_exc()
        raise
    finally:
        json_file(folder / "summary.json", report)
    return 0 if report["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
