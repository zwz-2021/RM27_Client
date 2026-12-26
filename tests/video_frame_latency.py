"""Local assembly-to-sink times for finite, independently mapped HEVC fixtures only."""
import json
import re

from check_hevc_decode import HEIGHT, WIDTH, check
from video_assembly_peaks import EVENT, check_serial_peaks
from video_delivery_samples import check_complete_decode, check_deliveries
from video_input_samples import check_inputs


def receptions(rows, count):
    """Keep trace records inside their actual receiver lifetime, including the stop-time drain."""
    groups = []
    current = None
    for row in rows:
        event = row["event"]
        if not event.startswith("video."):
            continue
        if event == "video.bound":
            check(current is None, "Overlapping video receptions")
            current = []
        check(current is not None, f"{event} outside a video reception")
        current.append(row)
        if event == "video.decode_summary":
            groups.append(current)
            current = None
    check(current is None and len(groups) == count, "Missing, extra or unfinished video reception")
    return groups


def validate_map(mapping, sent):
    n = len(sent)
    check(0 < n <= 32 and len(mapping) == n, "Incomplete or unsampled fixture")
    offset = 0
    outputs = set()
    pixels = set()
    for i, (ref, wire) in enumerate(zip(mapping, sent), 1):
        check(all(type(ref[k]) is int for k in ("inputIndex", "outputIndex", "offset", "size", "replayFrameId"))
              and ref["inputIndex"] == i and ref["offset"] == offset and ref["size"] > 0
              and ref["replayFrameId"] == (65534 + i - 1) % 65536, f"Invalid input range or ID at {i}")
        check(all(re.fullmatch("[0-9a-f]{64}", ref[k]) for k in ("encodedSha256", "pixelSha256"))
              and 1 <= ref["outputIndex"] <= n and ref["outputIndex"] not in outputs
              and ref["pixelSha256"] not in pixels, f"Ambiguous picture assignment at input {i}")
        check(all(type(wire[k]) is int for k in ("index", "frameId", "bytes"))
              and wire == dict(index=i, frameId=ref["replayFrameId"], bytes=ref["size"], sha256=ref["encodedSha256"]),
              f"Sent input {i} does not match the mapped byte range")
        outputs.add(ref["outputIndex"])
        pixels.add(ref["pixelSha256"])
        offset += ref["size"]


def measure_sessions(rows, maps, sent):
    """Never try to re-align by ID after a missing start/stop or a damaged boundary."""
    try:
        check(len(maps) == len(sent), "Missing sender session")
        groups = receptions(rows, len(maps))
    except (AssertionError, KeyError, AttributeError, TypeError) as error:
        return [[dict(inputIndex=i, status="unknown", durationNs=None, reason=f"Reception boundary: {error}")
                 for i in range(1, len(mapping) + 1)] for mapping in maps]
    return [measure_reception(group, mapping, wire) for group, mapping, wire in zip(groups, maps, sent, strict=True)]


def measure_reception(rows, mapping, sent):
    """Fail closed on broken session evidence. Never use a partial trace to infer a skipped picture."""
    result = [dict(inputIndex=i, status="unknown", durationNs=None) for i in range(1, len(mapping) + 1)]
    try:
        validate_map(mapping, sent)
        expected = ["bound", "assembly_summary", "stopped", "input_samples",
                    *(["decode_frame"] * len(sent)), "decode_queue", "display_timing", "decode_summary"]
        # Old traces lack peaks. If present, require one exact record at the stop boundary.
        if any(row["event"] == EVENT for row in rows):
            size = max(row["bytes"] for row in sent)
            check_serial_peaks(rows, size, (size + 1391) // 1392)
            expected.insert(2, "assembly_peaks")
        check([r["event"] for r in rows] == ["video." + name for name in expected],
              "Missing, duplicate or misplaced video records")
        check_inputs(rows, [sent])
        frames, = check_deliveries(rows)
        detail = {r["event"]: r["detail"] for r in rows}
        inputs = json.loads(detail["video.input_samples"])
        queue = json.loads(detail["video.decode_queue"])
        timing = json.loads(detail["video.display_timing"])
        check_complete_decode(queue, len(sent), max(row["bytes"] for row in sent))
        check(type(timing["intervals"]) is int and 0 <= timing["intervals"] <= max(0, queue["delivered"] - 1),
              "Invalid display interval count")
        check(len({frame["sha256"] for frame in frames}) == len(frames), "Duplicate decoded picture")
    except (AssertionError, KeyError, ValueError, TypeError, AttributeError) as error:
        for item in result:
            item["reason"] = f"Unverified reception: {error}"
        return result

    for item, ref, sample in zip(result, mapping, inputs, strict=True):
        frame = frames[ref["outputIndex"] - 1]
        measure_picture(item, ref, sample, frame)
    return result


def measure_picture(item, ref, sample, frame):
    """Only called after checking both ordered traces against this reception."""
    start, end = sample["assembledNs"], frame["presentedNs"]
    item.update(outputIndex=ref["outputIndex"], frameId=sample["frameId"], assembledNs=start)
    if (frame["width"], frame["height"], frame["sha256"]) != (WIDTH, HEIGHT, ref["pixelSha256"]):
        item["reason"] = "Picture at mapped output does not match the independent pixel reference"
    elif end is None:
        item.update(status="undelivered", presentedNs=None, reason="Explicit null first delivery at stop")
    elif end < start:
        item.update(presentedNs=end, reason="First delivery precedes assembly of its mapped input")
    else:
        item.update(status="delivered", presentedNs=end, durationNs=end - start)
