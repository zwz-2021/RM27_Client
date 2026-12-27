"""Match one continuous simulator recording to its actual packet and Qt timing evidence after shutdown."""
import csv
import hashlib
import json
from pathlib import Path
import shutil
from tempfile import TemporaryDirectory

from check_hevc_decode import HEIGHT, WIDTH, check, json_file
from hevc_recording_map import match_recording, read_frame_hashes, recording_map
from live_resources import MIB
from video_assembly_peaks import check_serial_peaks
from video_continuous_replay import BUDGETS, FIRST_ID, TIMELINE_SECONDS, check_receiver, check_wraps
from video_decoder_reference import NS, bounded, reconstruct, timeline
from video_delivery_samples import check_complete_decode
from video_frame_latency import receptions
from video_full_latency import THRESHOLD_NS, delivery_window, population_statistics
from video_replay_latency import measure_prefix
from video_replay_resources import LOG_BYTES
from video_replay_samples import LIMIT as PREFIX
from video_timeline import LIMIT, read_timeline

COLUMNS = ["frame", "bytes", "datagrams", "first_ns", "last_ns"]
MAP_FILES = ("source-positions.json", "tagged-packets.json", "decoded-tags.txt",
             "decoded-pixels.txt", "recording-map.json")


def same(actual, expected, name):
    # A JSON true must never validate as ordinal 1.
    check(json.dumps(actual, sort_keys=True, allow_nan=False) == json.dumps(expected, sort_keys=True, allow_nan=False),
          f"Different {name}")


def read_run(directory, report):
    """Bind the same sender, receiver, counters and time window both live and during offline review."""
    continuous = report["continuous"]
    seconds = continuous["minimumSeconds"]
    check(type(seconds) is int and seconds in TIMELINE_SECONDS, "Expected a 90- or 1800-second timeline")
    budget = BUDGETS[seconds]
    same(report["continuousLimits"], dict(**budget, sampledInputs=LIMIT, sampledPictures=LIMIT), "timeline limits")
    maximum = budget["frames"]
    sent = json.loads(bounded(directory / "packetized-inputs.json", maximum * 256))
    check(isinstance(sent, list) and PREFIX < len(sent) <= min(maximum, LIMIT), "Unexpected timeline length")
    same(json.loads(bounded(directory / "sent-inputs.json", PREFIX * 256)), [sent[:PREFIX]], "sender prefix")
    wire = csv.DictReader(bounded(directory / "frames.csv", maximum * 128).decode("ascii").splitlines(), strict=True)
    check(wire.fieldnames == COLUMNS, "Unexpected frame columns")
    rows = list(wire)
    check(len(rows) == len(sent) and all(None not in f for f in rows), "Missing or extra frame records")
    resources = report["resources"]
    window = (resources["firstFrameAt"], resources["lastFrameAt"])
    frames, packets, size = timeline(sent, rows, resource_window=window)
    wire_frames = [tuple(int(r[k]) for k in COLUMNS) for r in rows]
    duration = wire_frames[-1][3] - wire_frames[0][3]
    check(duration == report["sendElapsedNs"] >= seconds * NS and frames[-1].delay_ns >= seconds * NS
          and continuous["durationSeconds"] == window[1] - window[0] >= seconds
          and report["sentFrames"] == len(sent) and packets == report["sentPackets"] <= budget["packets"]
          and size == continuous["wireBytes"] <= budget["wireBytes"], "Different duration or sender totals")
    wraps, gaps = check_wraps(wire_frames, seconds)
    check(wraps == continuous["wrapInputs"] and gaps == continuous["wrapGaps"]
          and continuous["wrapInput"] == wraps[0] and continuous["firstFrameId"] == FIRST_ID
          and continuous["lastFrameId"] == sent[-1]["frameId"], "Different frame IDs or wrap timing")

    log, = directory.glob("client-*.jsonl")
    data = bounded(log, LOG_BYTES)
    check(len(data) == resources["logBytes"] and log.stem.endswith(f"-{resources['client']['pid']}"),
          "Different Qt log or receiver")
    lines = data.splitlines(keepends=True)
    check(max(map(len, lines)) <= 8192, "Oversized Qt log line")
    group, = receptions([json.loads(line) for line in lines], 1)
    check_receiver(group, report["window"], wire_frames, continuous["sourcePort"])
    largest = max(f.size for f in frames)
    check(largest == report["maxFrameBytes"], "Different maximum input size")
    same(check_serial_peaks(group, largest, max(f[2] for f in wire_frames)), report["assemblyPeaks"], "peaks")
    for event, key in (("video.decode_queue", "decodeQueue"), ("video.display_timing", "displayWhileReceiving")):
        same([json.loads(r["detail"]) for r in group if r["event"] == event], [report[key]], event)
    check_complete_decode(report["decodeQueue"], len(sent), largest)
    return frames, sent, group


def read_map(directory, frames):
    """Reconstruct the assignment from independent raw probe and tag outputs, not just a saved table."""
    n = len(frames)
    check(0 < n <= LIMIT, "Too many reference packets")
    check(sum((directory / name).stat().st_size for name in MAP_FILES) <= min(n * 2048 + MIB, 256 * MIB),
          "Oversized recording evidence")
    source, tagged, tags, raw, saved = (bounded(directory / name, n * 768 + MIB) for name in MAP_FILES)
    original = json.loads(source)
    stream, = original["streams"]
    check(stream["codec_name"] == "hevc" and stream["r_frame_rate"] == "60/1", "Expected HEVC at 60 fps")
    entries = original["packets_and_frames"]
    check(len(entries) == 2 * n, "Missing or extra packet/frame records")
    packets = [r for r in entries if r["type"] == "packet"]
    pictures = [r for r in entries if r["type"] == "frame"]
    units = []
    offset = 0
    for frame in frames:
        units.append(dict(offset=offset, size=frame.size, encodedSha256=frame.digest))
        offset += frame.size
    mapping = match_recording(units, packets, pictures, json.loads(tagged), tags.decode("ascii").splitlines(),
                              read_frame_hashes(raw.decode("utf-8")))
    same(json.loads(saved), mapping, "recording map")
    return mapping


def measure(group, sent, mapping, timing):
    """Use presentation order to verify content, then input order to measure latency, including delayed B frames."""
    n = len(sent)
    check(PREFIX < n <= LIMIT and len(mapping) == n, "Incomplete continuous replay")
    pixels = [item["pixelSha256"] for item in sorted(mapping, key=lambda ref: ref["outputIndex"])]
    assembled, delivered, bounds = read_timeline(group, sent, pixels, (WIDTH, HEIGHT))
    inputs = [dict(item, assembledNs=t) for item, t in zip(sent, assembled, strict=True)]
    pictures = [dict(index=i, width=WIDTH, height=HEIGHT, sha256=value, presentedNs=delivered[i - 1])
                for i, value in enumerate(pixels, 1)]
    result = measure_prefix(mapping, sent, inputs, pictures, full=True, first_id=FIRST_ID)
    stats = population_statistics(result)
    check(not stats["unknown"], "Unverified assembly-to-Qt time")
    window = delivery_window(pictures, assembled[-1], timing)
    # Use the frozen count, including in the case of equal timestamps on either side of the cutoff.
    delivered_indices = [i for i, t in enumerate(delivered, 1) if t is not None]
    drain = set(delivered_indices[window["deliveries"]:])
    segments = {k: dict(delivered=0, over100ms=0) for k in ("firstSecond", "receiving", "drain")}
    for row in result:
        if row["status"] == "delivered":
            part = "firstSecond" if row["assembledNs"] - assembled[0] < NS else "receiving"
            counts = segments["drain" if row["outputIndex"] in drain else part]
            counts["delivered"] += 1
            counts["over100ms"] += row["durationNs"] > THRESHOLD_NS
    omitted = delivered[PREFIX:].count(None)
    counts = dict(trace=bounds, after4096Delivered=n - PREFIX - omitted, after4096Undelivered=omitted,
                  whileReceiving=window["deliveries"], drained=window["drainDeliveries"])
    stats.update(segments=segments, reordered=sum(r["inputIndex"] != r["outputIndex"] for r in mapping))
    return result, stats, window, counts


def check_key_pictures(directory, continuous, mapping):
    """Correlate the sender's observed HEVC access points with independently located pictures."""
    n = len(mapping)
    expected = range(1, n + 1, 15)
    for field, value in (("inspectedInputs", n), ("keyInterval", 15), ("keyPictures", len(expected))):
        same(continuous[field], value, field)
    keys = json.loads(bounded(directory / "random-access.json", len(expected) * 128))
    check(isinstance(keys, list) and len(keys) == len(expected), "Wrong key picture count")
    types = bytearray()
    for index, item in zip(expected, keys, strict=True):
        kind = item["nalType"]
        check(type(kind) is int and 16 <= kind <= 21, f"Wrong key picture type at input {index}")
        same(item, dict(index=index, frameId=(FIRST_ID + index - 1) % 65536, nalType=kind), "key picture")
        picture = mapping[index - 1]
        check(picture["inputIndex"] == index and picture["pictureType"] == "I",
              f"Random access input {index} did not map to an I-picture")
        types.append(kind)
    check(hashlib.sha256(types).hexdigest() == continuous["keyNalSha256"], "Different key picture types")


def measure_recording(directory, frames, sent, group, report):
    mapping = read_map(directory, frames)
    if report["continuous"]["minimumSeconds"] == 1800:
        check_key_pictures(directory, report["continuous"], mapping)
    return measure(group, sent, mapping, report["displayWhileReceiving"])


def verify_timeline(directory, recording, report):
    frames, sent, group = read_run(directory, report)
    ffmpeg = shutil.which("ffmpeg")
    check(ffmpeg, "FFmpeg is missing from PATH")
    with TemporaryDirectory(prefix="rm27-timeline-") as tmp:
        clip = Path(tmp) / "sent.hevc"
        with clip.open("xb") as stream:
            reconstruct(recording, frames, stream, Path(ffmpeg))
        # The reconstruction checks every byte range against actual sent data. Probe the exact final boundary.
        print(f"Mapping {len(frames)} verified inputs to decoded pictures...", flush=True)
        recording_map(clip, directory, timeout=3600 if report["continuous"]["minimumSeconds"] == 1800 else 300)
    result, stats, window, counts = measure_recording(directory, frames, sent, group, report)
    path = directory / "full-latency.json"
    json_file(path, result)
    check(0 < path.stat().st_size <= len(frames) * 512, "Oversized per-input latency evidence")
    report["fullLatency"] = stats
    report["verifiedDisplayWindow"] = window
    report["continuous"].update(counts)
