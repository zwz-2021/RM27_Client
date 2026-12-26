"""Read one bounded replay trace without guessing at missing samples or session boundaries."""
import json
import re

from check_mqtt_receive import require
from video_delivery_samples import check_deliveries
from video_input_samples import check_inputs

BATCH = 32
LIMIT = 4096
SUMMARY = "video.replay_trace"
INPUTS = "video.replay_inputs"
PICTURES = "video.replay_frames"


def read_replay(rows, sent):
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
    expected = prefix + [key for key, _, _ in tail] + [SUMMARY, "video.decode_queue"]
    begin = events.index("video.input_samples")
    require(events[begin:begin + len(expected)] == expected
            and sum(key.startswith("video.replay_") for key in events) == len(tail) + 1,
            "Missing, extra or misplaced replay records")
    first = begin + len(prefix)
    for row, (event, dest, length) in zip(rows[first:first + len(tail)], tail, strict=True):
        require(len(json.dumps(row, ensure_ascii=False).encode()) + 1 <= 8192, f"Oversized {event} record")
        data = json.loads(row["detail"])
        require(isinstance(data, list) and len(data) == length, f"Wrong batch size for {event}")
        dest.extend(data)
    record = rows[first + len(tail)]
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
    return inputs, pictures, summary
