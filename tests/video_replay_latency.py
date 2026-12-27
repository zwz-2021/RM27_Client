"""Bounded, opt-in verification of the actual packetized HEVC stream after a pacing run."""
import json
from pathlib import Path
import struct
from tempfile import TemporaryDirectory

from check_hevc_decode import WIDTH, HEIGHT, check, json_file
from hevc_recording_map import recording_map
from video_frame_latency import measure_picture, receptions


class ReplayCapture:
    """Hold immutable datagrams only until the test sender and client stop. Never write in the send loop."""
    MAX_PACKETS = 131072
    MAX_BYTES = 128 * 1024 * 1024

    def __init__(self):
        self.packets = []
        self.size = 0
        self.overflow = False

    def record(self, packet):
        if self.overflow:
            return
        if len(self.packets) >= self.MAX_PACKETS or self.size + len(packet) > self.MAX_BYTES:
            self.overflow = True
            return
        self.packets.append(bytes(packet))
        self.size += len(packet)

    def write_clip(self, stream, frames):
        check(not self.overflow, "Replay capture exceeded the packet or byte budget")
        index = 0
        for number, (wire, length, parts, _, _) in enumerate(frames):
            check(wire == number % 65536 and 0 < length <= 2 * 1024 * 1024 and parts == (length + 1391) // 1392,
                  f"Invalid or incomplete sent frame {number + 1}")
            for part in range(parts):
                check(index < len(self.packets), f"Missing datagram {index}")
                packet = self.packets[index]
                check(len(packet) == 8 + min(1392, length - 1392 * part)
                      and struct.unpack_from("!HHI", packet) == (wire, part, length),
                      f"Wrong datagram at input {number + 1}, part {part}")
                stream.write(packet[8:])
                index += 1
        check(index == len(self.packets) and index > 0, "Unexpected trailing datagram or empty replay")


def measure_prefix(mapping, sent, inputs, pictures, *, full=False, first_id=0):
    """A B picture can put either end of a pair outside the bounded prefix."""
    limit = len(mapping) if full else min(len(mapping), 32)
    check(0 < limit == len(inputs) == len(pictures) == len(sent), "Missing sampled input or output")
    check(all(type(r[key]) is int for r in mapping for key in ("inputIndex", "outputIndex", "size"))
          and {r["outputIndex"] for r in mapping} == set(range(1, len(mapping) + 1)),
          "Invalid or duplicated output assignment")
    result = []
    for index, ref in enumerate(mapping, 1):
        check(ref["inputIndex"] == index, "Unexpected input order")
        output = ref["outputIndex"]
        if output <= limit:
            frame = pictures[output - 1]
            check((frame["index"], frame["width"], frame["height"], frame["sha256"])
                  == (output, WIDTH, HEIGHT, ref["pixelSha256"]),
                  f"Decoded picture {output} differs from the tagged replay")
        if index > limit:
            continue
        sample = inputs[index - 1]
        expected = dict(index=index, bytes=ref["size"], sha256=ref["encodedSha256"],
                        frameId=(first_id + index - 1) % 65536)
        check(sent[index - 1] == expected and sample == dict(expected, assembledNs=sample["assembledNs"]),
              f"Input {index} differs from the sent datagrams")
        item = dict(inputIndex=index, outputIndex=output, frameId=sample["frameId"],
                    assembledNs=sample["assembledNs"], status="unknown", durationNs=None)
        if output > limit:
            item["reason"] = "Mapped output outside the sampled pictures"
        else:
            measure_picture(item, ref, sample, pictures[output - 1])
        result.append(item)
    return result


def mapped_replay(capture, frames, directory):
    with TemporaryDirectory(prefix="rm27-sent-") as tmp:
        path = Path(tmp) / "sent.hevc"
        with path.open("wb") as stream:
            capture.write_clip(stream, frames)
        capture.packets.clear()
        mapping, digest = recording_map(path, directory)
    check(len(mapping) == len(frames) and all(ref["size"] == wire[1] for ref, wire in zip(mapping, frames)),
          "Sent frame boundaries differ from the offline recording")
    return mapping, digest


def verify_replay(capture, frames, rows, sent, pictures, directory, report):
    group, = receptions(rows, 1)
    inputs, = [json.loads(row["detail"]) for row in group if row["event"] == "video.input_samples"]
    mapping, digest = mapped_replay(capture, frames, directory)
    result = measure_prefix(mapping, sent, inputs, pictures)
    json_file(directory / "sample-latency.json", result)
    counts = {key: sum(item["status"] == key for item in result) for key in ("delivered", "undelivered", "unknown")}
    report["sampleLatency"] = dict(capturedBytes=capture.size, encodedSha256=digest, **counts,
                                   sampled=len(result), unsampled=len(frames) - len(result),
                                   measuredFraction=counts["delivered"] / len(frames))
    check(all(r["status"] != "unknown" or r["outputIndex"] > len(pictures) for r in result),
          "Unverified sampled duration. See sample-latency.json")
    check(counts["delivered"] > 0, "No measurable first delivery in the prefix")
