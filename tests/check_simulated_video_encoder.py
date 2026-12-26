"""Measure bounded, unpaced sections of the normal simulator's 1080p60 FFmpeg command."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryFile
import time
import traceback

from check_hevc_decode import ROOT, check, json_file
from check_simulated_video_pacing import recording_frames
from simulator.server.hevc_annexb import HevcAnnexBFrameExtractor
from simulator.server.video_streamer import hevc_stream_command

STAGES = ("decode", "encode", "read", "extract")
HIDDEN = getattr(subprocess, "CREATE_NO_WINDOW", 0)
MAX_FRAMES = 4096
MAX_BYTES = 128 * 1024 * 1024


def command(path, count, stage, progress):
    """No -re, looping, UDP or Qt. Other input and HEVC settings come from the real launcher."""
    check(stage in STAGES and type(count) is int and 1 <= count <= MAX_FRAMES, "Invalid stage or frame budget")
    cmd = hevc_stream_command(str(path))
    check(cmd[:4] == ["ffmpeg", "-re", "-stream_loop", "-1"] and cmd[-3:] == ["-f", "hevc", "-"]
          and cmd.count("-i") == 1, "Recheck how the simulator paces and loops its input")
    first_output = cmd.index("-i") + 2
    output = ["-an", "-f", "null", "-"] if stage == "decode" else cmd[first_output:]
    return [cmd[0], "-hide_banner", "-nostats", "-nostdin", "-loglevel", "level+info", "-xerror",
            "-progress", str(progress), *cmd[4:first_output], "-frames:v", str(count), *output]


def check_progress(code, stderr, progress, count, encoded):
    check(code == 0, f"FFmpeg returned {code}: {stderr[-500:]}")
    error = re.search(r"(?im)^.*(?:\[(?:fatal|error|panic)\]|unknown option|error setting option).*", stderr)
    check(not error, f"FFmpeg diagnostic: {error[0][:500] if error else ''}")
    fields = {}
    ended = False
    previous = 0
    for line in progress.splitlines():
        name, sep, value = line.partition("=")
        check(not ended and sep and name and name not in fields, "Invalid or duplicated FFmpeg progress field")
        fields[name] = value.strip()
        if name == "progress":
            check(value in ("continue", "end"), "Unknown FFmpeg progress state")
            frame = fields.get("frame", "")
            check(frame.isascii() and frame.isdecimal() and previous <= int(frame) <= count
                  and fields.get("dup_frames") == fields.get("drop_frames") == "0",
                  "Invalid frame progression, duplicated or dropped frames")
            previous = int(frame)
            ended = value == "end"
            if not ended:
                fields = {}
    check(ended and previous == count, "Missing end or incomplete frames")
    if encoded:
        check(fields.get("total_size", "").isdigit() and 0 < int(fields["total_size"]) <= MAX_BYTES,
              "Missing, empty or excessive HEVC output")
    return fields


def encoder_mode(diagnostics):
    """Check the settings x265 actually applied. A tune may override the requested thread count."""
    threads = re.findall(r"(?i)frame threads\s*/\s*pool features\s*:\s*(\d+)\s*/", diagnostics)
    delays = re.findall(r"(?i)lookahead\s*/\s*bframes\s*/\s*badapt\s*:\s*(\d+)\s*/\s*(\d+)\s*/", diagnostics)
    check(len(threads) == len(delays) == 1, "Need an unambiguous x265 thread and lookahead report")
    pools = re.findall(r"(?i)thread pool (?:created|\d+) using (\d+) threads?\b", diagnostics)
    return dict(frameThreads=int(threads[0]), lookaheadFrames=int(delays[0][0]), bFrames=int(delays[0][1]),
                poolThreads=sum(map(int, pools)) if pools else None)


def check_encoder_mode(mode, *, limited=False):
    check(mode["frameThreads"] == 2 and mode["lookaheadFrames"] == mode["bFrames"] == 0,
          f"Expected two frame threads without lookahead or B pictures, got {mode}")
    if limited:
        check(mode["poolThreads"] == 8, f"Expected eight x265 pool threads, got {mode}")


def read_output(pipe, capture, sizes):
    extractor = HevcAnnexBFrameExtractor() if sizes is not None else None
    while True:
        chunk = pipe.read1(64 * 1024)
        if not chunk:
            break
        check(len(capture) + len(chunk) <= MAX_BYTES, "Pipe exceeded the recording budget")
        capture.extend(chunk)
        if extractor:
            sizes.extend(map(len, extractor.push(chunk)))
            check(len(sizes) <= MAX_FRAMES, "Too many access units")
    if extractor:
        sizes.extend(map(len, extractor.flush()))
        check(len(sizes) <= MAX_FRAMES, "Too many access units")


def measure(args, stage, folder, count, *, timeout=300):
    capture = bytearray()
    sizes = [] if stage == "extract" else None
    piped = stage in ("read", "extract")
    # Keep stderr off the output pipe. A failed reader must release a producer
    # blocked on a full pipe, and a stuck reader must not outlive the child.
    with TemporaryFile() as errors, ThreadPoolExecutor(max_workers=1) as worker:
        start = time.perf_counter_ns()
        with subprocess.Popen(args, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE if piped else subprocess.DEVNULL,
                              stderr=errors, bufsize=10**6, creationflags=HIDDEN) as proc:
            try:
                if piped:
                    worker.submit(read_output, proc.stdout, capture, sizes).result(timeout=timeout)
                code = proc.wait(timeout=max(0.1, timeout - (time.perf_counter_ns() - start) / 1e9))
            except BaseException:
                if proc.poll() is None:
                    proc.kill()
                proc.wait(timeout=10)
                raise
        elapsed = time.perf_counter_ns() - start
        errors.seek(0)
        stderr = errors.read().decode("utf-8", "replace")
    progress = folder / (stage + ".progress")
    fields = check_progress(code, stderr, progress.read_text("utf-8") if progress.exists() else "",
                            count, stage != "decode")
    result = dict(command=args, frames=count, elapsedNs=elapsed, averageFps=count * 1_000_000_000 / elapsed)
    if stage != "decode":
        result["bytes"] = int(fields["total_size"])
        result["encoder"] = encoder_mode(stderr)
    if piped:
        check(len(capture) == result["bytes"], "Pipe did not return all HEVC bytes")
        result["sha256"] = hashlib.sha256(capture).hexdigest()
    if sizes is not None:
        check(len(sizes) == count and sum(sizes) == len(capture) and min(sizes) > 0, "Incomplete simulator extraction")
    return result, capture, sizes


def probe_output(capture, sizes):
    meta = subprocess.run(["ffprobe", "-v", "error", "-threads", "2", "-err_detect", "explode", "-count_frames",
                           "-select_streams", "v:0", "-show_data_hash", "sha256", "-show_entries",
                           "packet=pos,size,data_hash,flags:stream=width,height,r_frame_rate,codec_name,has_b_frames,nb_read_frames",
                           "-of", "json", "-f", "hevc", "pipe:0"], input=capture, capture_output=True,
                          check=True, timeout=180, creationflags=HIDDEN)
    check(not meta.stderr.strip(), f"FFprobe diagnostics: {meta.stderr[:500]}")
    return check_packets(capture, sizes, json.loads(meta.stdout))


def check_packets(capture, sizes, metadata):
    stream, = metadata["streams"]
    count = len(sizes)
    check((stream["codec_name"], stream["width"], stream["height"], stream["r_frame_rate"], stream["nb_read_frames"])
          == ("hevc", 1920, 1080, "60/1", str(count)), "Changed stream or incomplete independent decode")
    check(stream["has_b_frames"] == 0, "Unexpected reordering in the low-latency stream")
    packets = metadata["packets"]
    check(len(packets) == count > 0, "Incomplete FFprobe packet list")
    offset = 0
    units = []
    for i, (size, packet) in enumerate(zip(sizes, packets, strict=True)):
        digest = hashlib.sha256(capture[offset:offset + size]).hexdigest()
        check(int(packet["pos"]) == offset and int(packet["size"]) == size and 0 < size <= 2 * 1024**2
              and packet["data_hash"] == "SHA256:" + digest, f"Wrong simulated access unit at {i}")
        key = "K" in packet["flags"]
        check(key == (i % 15 == 0), f"Changed key picture interval at {i}")
        units.append(dict(index=i + 1, bytes=size, sha256=digest, key=key))
        offset += size
    check(offset == len(capture), "Trailing or missing bytes")
    return units


def verify(path, count, folder, report):
    check(1 <= count <= MAX_FRAMES and count <= recording_frames(path), "Select 1..4096 frames within the recording")
    with path.open("rb") as source:
        digest = hashlib.file_digest(source, "sha256").hexdigest()
    report.update(recording=path.name, sourceSha256=digest,
                  frames=count, simulatorCommand=hevc_stream_command(str(path)),
                  ffmpeg=subprocess.check_output(["ffmpeg", "-version"], creationflags=HIDDEN).decode().splitlines()[0],
                  unpaced=True, stages={})
    for stage in STAGES:
        args = command(path, count, stage, folder / (stage + ".progress"))
        result, capture, sizes = measure(args, stage, folder, count)
        report["stages"][stage] = result
        json_file(folder / "summary.json", report)
        if stage != "decode":
            params = args[args.index("-x265-params") + 1].split(":")
            check_encoder_mode(result["encoder"], limited="pools=8" in params)
        print(f"{stage} {result['averageFps']:.3f} fps", flush=True)
        if stage == "extract":
            units = probe_output(capture, sizes)
            json_file(folder / "access-units.json", units)
        del capture
    stages = report["stages"]
    check(stages["encode"]["bytes"] == stages["read"]["bytes"] == stages["extract"]["bytes"]
          and stages["read"]["sha256"] == stages["extract"]["sha256"], "Repeated HEVC outputs differ")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--recording", type=Path, default=ROOT / "simulator/resources/videos/demo-1080p60-hevc.mp4")
    parser.add_argument("--frames", type=int, default=600)
    opts = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-video-encoder-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"Unpaced encoder evidence: {evidence}", flush=True)
    summary = dict(passed=False)
    try:
        verify(opts.recording.resolve(), opts.frames, evidence, summary)
        summary["passed"] = True
        print("PASS: all finite outputs verified. Throughput is not a real-time acceptance result.")
    except Exception:
        summary["error"] = traceback.format_exc()
        print(summary["error"], file=sys.stderr)
    json_file(evidence / "summary.json", summary)
    raise SystemExit(0 if summary["passed"] else 1)
