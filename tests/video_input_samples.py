"""Compare trace-only decoder submissions with input bytes at the actual simulator packetizer."""
from contextlib import contextmanager
import hashlib
import json
from unittest.mock import patch

from check_mqtt_receive import require


@contextmanager
def observe_sender(module, *, limit=32):
    """Observe only this sender. The sending thread must stop before the context exits."""
    require(type(limit) is int and 0 < limit <= 4096, "Invalid sender trace limit")
    samples = []
    send = module.send_video_frame

    def record(sock, target, frame_number, frame):
        result = send(sock, target, frame_number, frame)
        if len(samples) < limit:
            samples.append(dict(index=len(samples) + 1, frameId=frame_number % 65536, bytes=len(frame),
                                sha256=hashlib.sha256(frame).hexdigest()))
        return result

    with patch.object(module, "send_video_frame", record):
        yield samples


def check_inputs(rows, expected):
    """The fixtures expect successful admission of the selected sender's entire sampled prefix."""
    records = [row for row in rows if row["event"] == "video.input_samples"]
    queues = [json.loads(row["detail"]) for row in rows if row["event"] == "video.decode_queue"]
    require(len(records) == len(expected) == len(queues), "Missing or duplicate decoder input trace")
    for session, (record, sent, queue) in enumerate(zip(records, expected, queues), 1):
        require(len(json.dumps(record, ensure_ascii=False).encode("utf-8")) + 1 <= 8192,
                f"Session {session}: input trace exceeded 8 KiB")
        samples = json.loads(record["detail"])
        require(isinstance(samples, list) and type(queue.get("accepted")) is int
                and len(samples) == len(sent) == min(queue["accepted"], 32),
                f"Session {session}: incomplete or unbounded input trace")
        last = 0
        for item, reference in zip(samples, sent):
            require(isinstance(item, dict)
                    and all(type(item.get(k)) is int for k in ("index", "frameId", "bytes", "assembledNs"))
                    and item["assembledNs"] >= last,
                    f"Session {session}: missing fields or reversed assembly time")
            last = item["assembledNs"]
            require(item == dict(reference, assembledNs=last),
                    f"Session {session}: input {reference['index']} differs from the sender")
