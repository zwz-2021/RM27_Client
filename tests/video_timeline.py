"""Read a complete local simulation timeline. Input and picture ordinals remain independent."""
import base64
import hashlib
import json
import re
import struct

from check_mqtt_receive import require
from video_delivery_samples import check_deliveries
from video_delivery_window import TIMING, check_timing
from video_input_samples import check_inputs
from video_replay_samples import BATCH as PREFIX, LIMIT as SPLIT, read_undelivered

LIMIT = 131072
BLOCK = 1024
MISSING = (1 << 40) - 1
INPUTS = "video.timeline_inputs"
PICTURES = "video.timeline_frames"
MISSES = "video.timeline_undelivered"
SUMMARY = "video.timeline_trace"


def record(row, limit=8192):
    require(len(json.dumps(row, ensure_ascii=False).encode()) + 1 <= limit, "Oversized timeline record")
    data = json.loads(row["detail"])
    require(isinstance(data, dict), "Expected a timeline object")
    return data


def read_times(rows, references, dimensions=None):
    """Rebuild exact nanoseconds and verify each batch against independent content in its own order."""
    compressed = dimensions is None
    times = []
    previous = 0
    require(len(references) <= LIMIT and len(rows) == (len(references) + BLOCK - 1) // BLOCK,
            "Missing or excess timeline blocks")
    for batch, row in enumerate(rows):
        data = record(row)
        start = batch * BLOCK
        require(set(data) == {"first", "baseNs", "offsets", "sha256"}
                and type(data["first"]) is int and data["first"] == start + 1
                and type(data["baseNs"]) is int and 0 <= data["baseNs"] < 2**63
                and isinstance(data["offsets"], str), "Invalid batch boundary")
        entries = references[start:start + BLOCK]
        try:
            raw = base64.b64decode(data["offsets"], validate=True)
        except ValueError as error:
            raise AssertionError("Malformed timeline offsets") from error
        require(len(raw) == 5 * len(entries) and base64.b64encode(raw).decode("ascii") == data["offsets"],
                "Wrong number or encoding of offsets")
        digest = hashlib.sha256(b"I" if compressed else b"P")
        origin = None
        for j, ref in enumerate(entries):
            i = start + j + 1
            delta = int.from_bytes(raw[j * 5:j * 5 + 5], "big")
            if delta == MISSING:
                require(not compressed, "Missing input time")
                at = None
            else:
                at = data["baseNs"] + delta
                require(previous <= at < 2**63, f"Invalid or reversed time at {i}")
                if origin is None:
                    origin = at
                previous = at
            if compressed:
                a, b, value = ref["frameId"], ref["bytes"], ref["sha256"]
                require(type(ref["index"]) is int and ref["index"] == i and type(a) is int and 0 <= a <= 65535
                        and type(b) is int and 0 < b <= 2 * 1024 * 1024, f"Invalid reference input {i}")
            else:
                a, b = dimensions
                value = ref
            require(isinstance(value, str) and re.fullmatch("[0-9a-f]{64}", value), "Invalid reference digest")
            digest.update(struct.pack("!IIIq", i, a, b, -1 if at is None else at))
            digest.update(bytes.fromhex(value))
            times.append(at)
        require(data["baseNs"] == (origin or 0), "Non-canonical batch origin")
        require(digest.hexdigest() == data["sha256"], f"Different content or time at batch {start + 1}")
    return times


def read_timeline(rows, sent, pixels, dimensions):
    """Only complete recordings can be used for per-picture latency or delivery verification."""
    require(len(dimensions) == 2 and all(type(n) is int and 0 < n < 2**32 for n in dimensions),
            "Invalid reference dimensions")
    events = [row["event"] for row in rows]
    require(events.count(SUMMARY) == events.count(TIMING) == 1, "Expected one timeline and timing summary")
    summary = record(rows[events.index(SUMMARY)], 512)
    ni, nf = len(sent), len(pixels)
    require(summary.get("complete") is True and max(ni, nf) <= LIMIT, f"Incomplete timeline: {summary}")
    require(all(type(v) is int for key, v in summary.items() if key != "complete")
            and summary == dict(limit=LIMIT, batch=BLOCK, inputs=ni, pictures=nf,
                                omittedInputs=0, omittedPictures=0, complete=True), "Wrong timeline totals")
    check_inputs(rows, [sent[:PREFIX]])
    sampled, = check_deliveries(rows)
    queue, = [json.loads(r["detail"]) for r in rows if r["event"] == "video.decode_queue"]
    require(queue["accepted"] == ni and queue["decoded"] == nf
            and all(queue[k] == 0 for k in ("rejected", "clearedOnError", "clearedOnStop")),
            "Incomplete input or picture sequence")

    begin = events.index("video.input_samples")
    prefix = ["video.input_samples"] + ["video.decode_frame"] * min(nf, PREFIX)
    nb, fb = (ni + BLOCK - 1) // BLOCK, (nf + BLOCK - 1) // BLOCK
    expected = prefix + [MISSES] + [INPUTS] * nb + [PICTURES] * fb + [SUMMARY, "video.decode_queue", TIMING]
    require(events[begin:begin + len(expected)] == expected
            and sum(k.startswith(("video.replay_", "video.timeline_")) for k in events) == nb + fb + 2,
            "Misplaced, extra or missing timeline records")
    pos = begin + len(prefix) + 1
    assembled = read_times(rows[pos:pos + nb], sent)
    delivered = read_times(rows[pos + nb:pos + nb + fb], pixels, dimensions)
    require(assembled[:PREFIX] == [s["assembledNs"] for s in json.loads(rows[begin]["detail"])],
            "Assembly times differ from prefix")
    for i, item in enumerate(sampled):
        require((item["width"], item["height"], item["sha256"], item["presentedNs"])
                == (*dimensions, pixels[i], delivered[i]), "Picture differs from prefix")
    require(all(t is None or assembled and t >= assembled[0] for t in delivered)
            and delivered.count(None) == queue["undelivered"], "Inconsistent deliveries")

    pictures = [dict(index=i, presentedNs=t) for i, t in enumerate(delivered, 1)]
    missed = read_undelivered(rows[pos - 1], pictures[:SPLIT], queue)
    tail = [p["index"] for p in pictures[SPLIT:] if p["presentedNs"] is None]
    require([e["index"] for e in missed["tail"]] == tail[:PREFIX], "Wrong tail omission positions")
    check_timing(rows[begin + len(expected) - 1], pictures, queue, missed, assembled[-1] if assembled else None)
    return assembled, delivered, dict(summary, undelivered=missed)
