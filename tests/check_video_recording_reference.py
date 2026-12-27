"""Join a measured 30-minute HEVC replay to independently tagged pictures, without estimating GUI latency."""
import argparse
import csv
from datetime import datetime
import json
from pathlib import Path
import re
import shutil
from tempfile import TemporaryDirectory
import traceback

from check_hevc_decode import ROOT, check, json_file
from check_hevc_recording_map import describe
from check_video_decoder_resources import decoder_command, timing
from hevc_recording_map import recording_map
from live_resources import MIB
from video_continuous_replay import FIRST_ID, PAYLOAD
from video_decoder_reference import DURATION, bounded, reconstruct, reference, verified_frames

COLUMNS = ["ordinal", "scheduled_ns", "write_begin_ns", "write_end_ns", "output_ns", "sha256"]
TOOL_SECONDS = 3600
MAP_BYTES = 256 * MIB


def decoder_pixels(rows, frames, run, expected):
    """The left and right sides of the CSV have independent ordinals, even on the same line."""
    check(next(rows, None) == COLUMNS, "Wrong decoder CSV header")
    start = run["timing"]["inputStartNs"]
    check(type(start) is int and start > 0 and run["checkedPictures"] == len(expected)
          and run["exitCode"] == 0, "Incomplete decoder run")
    writes, pictures = [], []
    for i, frame in enumerate(frames, 1):
        row = next(rows, None)
        check(row and len(row) == len(COLUMNS) and row[0] == str(i)
              and all(re.fullmatch("[0-9]{1,19}", cell) for cell in row[1:5])
              and re.fullmatch("[0-9a-f]{64}", row[5]), f"Missing or invalid decoder row {i}")
        scheduled, begin, end, output = map(int, row[1:5])
        check(scheduled == start + frame.delay_ns, f"Different input schedule at {i}")
        check(i > len(expected) or row[5] == expected[i - 1], f"Different reference pixels at output {i}")
        writes.append((begin, end))
        pictures.append((output, row[5]))
    check(next(rows, None) is None, "Unexpected decoder rows")
    check(timing(frames, start, writes, pictures) == run["timing"], "Decoder timing differs from its summary")
    return [digest for _, digest in pictures]


def isolated_outputs(folder, frames, prefix):
    report = json.loads(bounded(folder / "summary.json", MIB))
    count = len(frames)
    check(report["seconds"] == DURATION and report["frames"] == report["matchingOutputs"] == count
          and report["compressedBytes"] == sum(item.size for item in frames)
          and report["referencePictures"] == len(prefix) and 0 < len(prefix) <= count
          and len(report["runs"]) == 2, "Isolated decodes do not cover this replay")
    # Compare the actual relative input times, not the machine-specific path recorded in the report.
    pixels = prefix
    for threads, run in zip((2, 1), report["runs"], strict=True):
        cmd = run["command"]
        check(cmd and cmd == decoder_command(cmd[0], threads), "Different isolated decoder configuration")
        data = bounded(folder / f"decode-{threads}.csv", 24 * MIB)
        pixels = decoder_pixels(csv.reader(data.decode("ascii").splitlines(), strict=True), frames, run, pixels)
    return pixels


def check_positions(mapping, frames, pixels):
    """Match in input order, using only the independently verified output position to look up pixels."""
    count = len(frames)
    check(count > 0 and len(mapping) == len(pixels) == count, "Wrong number of mapped inputs or pictures")
    seen = set()
    offset = 0
    for i, (unit, frame) in enumerate(zip(mapping, frames, strict=True), 1):
        check(all(type(unit[k]) is int for k in ("inputIndex", "outputIndex", "offset", "size"))
              and unit["inputIndex"] == i and unit["offset"] == offset and unit["size"] == frame.size
              and unit["encodedSha256"] == frame.digest, f"Mapped bytes differ from transmitted input {i}")
        output = unit["outputIndex"]
        check(1 <= output <= count and output not in seen and unit["pixelSha256"] == pixels[output - 1],
              f"Missing, reused or different decoded picture at input {i}")
        seen.add(output)
        offset += frame.size


def verify(args, directory, report):
    frames, prefix = reference(args.replay, DURATION)
    wraps = [i + 1 for i in range(len(frames)) if (FIRST_ID + i) % 65536 == 0]
    check(wraps == [4096, 69632], "Expected both wire ID wraps")
    pixels = isolated_outputs(args.decoder, frames, prefix)
    size = sum(item.size for item in frames)
    report.update(replay=args.replay.name, decoder=args.decoder.name, wrapInputs=wraps,
                  inputBytes=size, datagrams=sum((f.size + PAYLOAD - 1) // PAYLOAD for f in frames),
                  qtPrefix=len(prefix), isolatedPictures=len(pixels), decoderThreads=[2, 1])
    print(f"Checked both decoder schedules and {len(pixels)} output digests", flush=True)
    with TemporaryDirectory(prefix="rm27-verified-replay-") as tmp:
        clip = args.hevc
        if clip is None:
            ffmpeg = shutil.which("ffmpeg")
            check(ffmpeg, "FFmpeg is missing from PATH")
            clip = Path(tmp) / "replay.hevc"
            with clip.open("xb") as stream:
                reconstruct(args.recording, frames, stream, Path(ffmpeg))
        check(clip.is_file() and clip.stat().st_size == size, "Unexpected HEVC size")
        with clip.open("rb") as stream:
            for _ in verified_frames(stream, frames):
                pass
        print(f"Checked {size} compressed bytes. Mapping original positions and tagged output...", flush=True)
        mapping, digest = recording_map(clip, directory, timeout=TOOL_SECONDS)
    check_positions(mapping, frames, pixels)
    report.update(describe(mapping, digest))
    report["mapBytes"] = sum(p.stat().st_size for p in directory.iterdir() if p.is_file())
    check(report["mapBytes"] <= MAP_BYTES, "Recording evidence exceeds its budget")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, required=True, help="Complete 1800 s pacing evidence")
    parser.add_argument("--decoder", type=Path, required=True, help="Full two-run isolated decoder evidence")
    source = parser.add_mutually_exclusive_group()
    source.add_argument("--recording", type=Path, default=ROOT / "simulator/resources/videos/demo-1080p60-hevc.mp4")
    source.add_argument("--hevc", type=Path, help="Exact concatenation of transmitted access units")
    args = parser.parse_args()
    directory = ROOT / "logs" / datetime.now().strftime("check-recording-reference-%Y%m%d-%H%M%S-%f")
    directory.mkdir(parents=True)
    print("Recording reference evidence:", directory, flush=True)
    report = dict(passed=False)
    try:
        verify(args, directory, report)
        report["passed"] = True
        print(f"PASS: {report['frames']} mapped inputs, {report['reordered']} reordered, "
              f"{report['repeatedPixels']} repeated pictures.")
    except Exception:
        report["error"] = traceback.format_exc()
        raise
    finally:
        json_file(directory / "summary.json", report)


if __name__ == "__main__":
    main()
