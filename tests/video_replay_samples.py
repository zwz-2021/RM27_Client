"""Read one bounded replay trace without guessing at missing samples or session boundaries."""
import json
import re

from check_mqtt_receive import require
from video_delivery_samples import check_deliveries
from video_delivery_window import TIMING, check_timing
from video_input_samples import check_inputs

BATCH = 32
LIMIT = 4096
SUMMARY = "video.replay_trace"
INPUTS = "video.replay_inputs"
PICTURES = "video.replay_frames"
MISSES = "video.replay_undelivered"


def read_undelivered(row, pictures, queue):
    """Validate each range independently so a busy prefix cannot hide a later omission."""
    require(len(json.dumps(row, ensure_ascii=False).encode()) + 1 <= 8192, "Oversized omission record")
    data = json.loads(row["detail"])
    require(isinstance(data, dict) and set(data) == {"limitPerRange", "prefix", "tail", "omittedPrefix", "omittedTail"}
            and type(data["limitPerRange"]) is int and data["limitPerRange"] == BATCH, "Invalid omission limits")
    missing = [p["index"] for p in pictures if p["presentedNs"] is None]
    decoded = queue["decoded"]
    tail_count = queue["undelivered"] - len(missing)
    stopped = False
    for key, low, high, count in (("prefix", 0, len(pictures), len(missing)),
                                  ("tail", LIMIT, max(LIMIT, decoded), tail_count)):
        entries = data[key]
        omitted = data["omitted" + key.capitalize()]
        require(isinstance(entries, list) and 0 <= count <= high - low and len(entries) == min(count, BATCH)
                and type(omitted) is int and omitted == count - len(entries), f"Invalid {key} omission count")
        last = low
        for position, entry in enumerate(entries):
            require(isinstance(entry, dict) and set(entry) == {"index", "reason"}
                    and type(entry["index"]) is int and last < entry["index"] <= high,
                    f"Invalid or repeated {key} picture")
            index, reason = entry["index"], entry["reason"]
            require(reason in ("pendingReplaced", "currentReplaced", "pendingStopped", "currentStopped"),
                    "Unknown omission reason")
            if stopped:
                require(reason in ("pendingReplaced", "pendingStopped"), "Current picture already stopped")
            if reason == "currentStopped":
                # No later output can have reached a sink while this picture was still current.
                later = count - position - 1 + (tail_count if key == "prefix" else 0)
                require(decoded - index == later, "Delivered picture after current picture stopped")
                stopped = True
            else:
                require((index == decoded) == (reason == "pendingStopped"), "Inconsistent final output")
            last = index
        require(last + omitted <= high, f"No space for remaining {key} omissions")
    require([e["index"] for e in data["prefix"]] == missing[:BATCH],
            "Undelivered indices disagree with the observed prefix")
    return data


def read_replay(rows, sent, *, allow_legacy=False):
    """Require the entire accepted input sequence from the sender, including any omitted tail."""
    check_inputs(rows, [sent[:BATCH]])
    pictures, = check_deliveries(rows)
    inputs, = [json.loads(row["detail"]) for row in rows if row["event"] == "video.input_samples"]
    queue, = [json.loads(row["detail"]) for row in rows if row["event"] == "video.decode_queue"]
    accepted, decoded = queue["accepted"], queue["decoded"]
    require(accepted == len(sent), "Replay input total differs from the actual sender")
    ni, nf = min(accepted, LIMIT), min(decoded, LIMIT)
    # Check exact batch lengths and ordering across both sequences. A decoder
    # may have consumed inputs without producing the same number of pictures.
    tail = []
    for start in range(BATCH, max(ni, nf), BATCH):
        if ni > start:
            tail.append((INPUTS, inputs, min(BATCH, ni - start)))
        if nf > start:
            tail.append((PICTURES, pictures, min(BATCH, nf - start)))
    events = [row["event"] for row in rows]
    prefix = ["video.input_samples"] + ["video.decode_frame"] * min(BATCH, nf)
    # Historical logs may be used to reconstruct decoder inputs only. Live
    # replay verification always requires the new evidence, even for zero misses.
    omissions = [] if allow_legacy and MISSES not in events else [MISSES]
    expected = prefix + [key for key, _, _ in tail] + omissions + [SUMMARY, "video.decode_queue", TIMING]
    begin = events.index("video.input_samples")
    require(events[begin:begin + len(expected)] == expected and events.count(TIMING) == 1
            and sum(key.startswith("video.replay_") for key in events) == len(tail) + len(omissions) + 1,
            "Missing, extra or misplaced replay records")
    first = begin + len(prefix)
    for row, (event, dest, length) in zip(rows[first:first + len(tail)], tail, strict=True):
        require(len(json.dumps(row, ensure_ascii=False).encode()) + 1 <= 8192, f"Oversized {event} record")
        data = json.loads(row["detail"])
        require(isinstance(data, list) and len(data) == length, f"Wrong batch size for {event}")
        dest.extend(data)
    record = rows[first + len(tail) + len(omissions)]
    summary = json.loads(record["detail"])
    require(len(json.dumps(record, ensure_ascii=False).encode()) + 1 <= 512
            and isinstance(summary, dict) and all(type(v) is int for v in summary.values())
            and summary == dict(limit=LIMIT, inputs=ni, pictures=nf,
                                omittedInputs=accepted - ni, omittedPictures=decoded - nf),
            "Wrong replay limit, counts or omissions")
    last = 0
    for index, (item, reference) in enumerate(zip(inputs, sent[:ni], strict=True), 1):
        require(isinstance(item, dict) and set(item) == {"index", "frameId", "bytes", "sha256", "assembledNs"}
                and all(type(item[k]) is int for k in ("index", "frameId", "bytes", "assembledNs"))
                and item["index"] == index and item["assembledNs"] >= last
                and item == dict(reference, assembledNs=item["assembledNs"]),
                f"Wrong replay input or assembly time at {index}")
        last = item["assembledNs"]
    last = inputs[0]["assembledNs"] if inputs else 0
    delivered = 0
    for index, item in enumerate(pictures, 1):
        require(isinstance(item, dict) and set(item) == {"index", "width", "height", "sha256", "presentedNs"}
                and all(type(item[k]) is int and item[k] > 0 for k in ("index", "width", "height"))
                and item["index"] == index and isinstance(item["sha256"], str)
                and re.fullmatch("[0-9a-f]{64}", item["sha256"]), f"Invalid replay picture {index}")
        at = item["presentedNs"]
        if at is not None:
            require(type(at) is int and at >= last, f"Invalid or reversed delivery at picture {index}")
            delivered += 1
            last = at
    require(len(inputs) == ni and len(pictures) == nf and delivered <= queue["delivered"]
            and nf - delivered <= queue["undelivered"], "Replay samples disagree with totals")
    if omissions:
        summary["undelivered"] = read_undelivered(rows[first + len(tail)], pictures, queue)
    last_input = inputs[-1]["assembledNs"] if inputs and ni == accepted else None
    check_timing(rows[begin + len(expected) - 1], pictures, queue, summary.get("undelivered"),
                 last_input, allow_legacy=allow_legacy)
    return inputs, pictures, summary
