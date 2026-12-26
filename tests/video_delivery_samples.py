"""Check bounded per-picture Qt sink evidence independently of compressed frame order."""
import json
import re

from check_mqtt_receive import require


def check_deliveries(rows):
    """Return decoded samples grouped by reception, including pictures drained after the last input."""
    sessions = []
    frames = None
    for row in rows:
        event = row["event"]
        if event == "video.input_samples":
            require(frames is None, "Overlapping video traces")
            inputs = json.loads(row["detail"])
            # No decoded picture can precede the first accepted input. Later
            # pictures need not correspond to inputs at the same index.
            last = inputs[0]["assembledNs"] if inputs else None
            frames = []
            delivered = 0
        elif event == "video.decode_frame":
            require(frames is not None and len(frames) < 32 and last is not None,
                    "Unexpected decoded picture outside the sampled prefix")
            require(len(json.dumps(row, ensure_ascii=False).encode("utf-8")) + 1 <= 512,
                    "Oversized video.decode_frame record")
            item = json.loads(row["detail"])
            require(isinstance(item, dict) and set(item) == {"index", "width", "height", "sha256", "presentedNs"}
                    and all(type(item[k]) is int and item[k] > 0 for k in ("index", "width", "height"))
                    and item["index"] == len(frames) + 1 and isinstance(item["sha256"], str)
                    and re.fullmatch("[0-9a-f]{64}", item["sha256"]), "Invalid decoded picture sample")
            at = item["presentedNs"]
            if at is not None:
                require(type(at) is int and at >= last, "Invalid or reversed first delivery time")
                last = at
                delivered += 1
            frames.append(item)
        elif event == "video.decode_queue":
            queue = json.loads(row["detail"])
            require(frames is not None and all(type(queue.get(k)) is int and queue[k] >= 0
                                               for k in ("decoded", "delivered", "undelivered")),
                    "Missing trace or invalid picture totals")
            require(queue["decoded"] == queue["delivered"] + queue["undelivered"]
                    and len(frames) == min(queue["decoded"], 32)
                    and delivered <= queue["delivered"] and len(frames) - delivered <= queue["undelivered"],
                    "First delivery samples disagree with decoder totals")
            sessions.append(frames)
            frames = None
    require(sessions and frames is None, "Missing or unfinished video trace")
    return sessions


def check_complete_decode(queue, sent, max_frame_bytes):
    """These healthy fixtures must decode every sent input, including the final drain."""
    counts = {"accepted", "rejected", "peakFrames", "peakBytes", "clearedOnError", "clearedOnStop",
              "decoded", "delivered", "undelivered"}
    require(set(queue) == counts | {"firstRejection"} and
            all(type(queue[key]) is int and queue[key] >= 0 for key in counts),
            f"Invalid decoder queue summary: {queue}")
    require(not (queue["rejected"] or queue["clearedOnError"] or queue["clearedOnStop"])
            and queue["firstRejection"] is None, f"Rejected or cleared decoder input: {queue}")
    require(queue["accepted"] == queue["decoded"] == sent, f"Incomplete decoder input or output: {queue}")
    require(0 < queue["peakFrames"] <= min(32, sent)
            and max_frame_bytes <= queue["peakBytes"] <= 4 * 1024 * 1024,
            f"Missing or out-of-budget queue peak: {queue}")
    require(queue["delivered"] + queue["undelivered"] == sent, f"Inconsistent decoded picture counts: {queue}")
