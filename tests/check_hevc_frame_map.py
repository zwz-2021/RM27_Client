"""Match complete Annex B input units to decoded pictures in two finite 1080p60 fixtures."""
import argparse
from datetime import datetime
import hashlib
import json
from pathlib import Path
import re
import struct
import subprocess
from tempfile import TemporaryDirectory
from unittest.mock import patch

from check_hevc_decode import (FRAMES, HEIGHT, ROOT, WIDTH, check, compare_frames, json_file, make_clip,
                               probe_environment, run_probe)
from check_simulated_video_decode import make_recording
from simulator.server.hevc_annexb import HevcAnnexBFrameExtractor
from simulator.server.video_datagrams import send_video_frame
from simulator.tools import video_sender


def split_clip(data, chunk):
    extractor = HevcAnnexBFrameExtractor()
    units = []
    for start in range(0, len(data), chunk):
        units.extend(extractor.push(data[start:start + chunk]))
    tail = extractor.flush()
    check(tail and not extractor.flush(), "Expected a final access unit and no second drain")
    units.extend(tail)
    check(all(units) and b"".join(units) == data, "The extractor changed or lost input bytes")
    return units, len(tail)


class Capture:
    def __init__(self):
        self.packets = []
        self.closed = False

    def sendto(self, data, target):
        check(not self.closed, "Packet after close")
        self.packets.append(data)
        return len(data)

    def close(self):
        self.closed = True

    def verify(self, units, first_id):
        expected = []
        for i, unit in enumerate(units):
            for part, start in enumerate(range(0, len(unit), 1392)):
                header = struct.pack("!HHI", (first_id + i) % 65536, part, len(unit))
                expected.append(header + unit[start:start + 1392])
        check(self.packets == expected, "Unexpected fragment order, frame ID, size or payload")


def ordinary_clip(directory):
    recording, hashes = make_recording(directory, "finite", range(208, 31, -16), 160, 96)
    # Keep the normal transcode, reads, drain and fragmentation. Collect the
    # actual sendto calls in memory without opening a network endpoint.
    capture = Capture()
    with patch.object(video_sender, "socket") as sockets:
        sockets.socket.return_value = capture
        video_sender.send_video_as_hevc_udp(str(recording), "127.0.0.1", 3334, loop=False)
    check(capture.closed and capture.packets, "Expected packets and sender shutdown")
    clip = directory / "finite.hevc"
    clip.write_bytes(b"".join(packet[8:] for packet in capture.packets))
    units, _ = split_clip(clip.read_bytes(), 65536)
    capture.verify(units, 0)
    return clip, hashes


def number(row, key):
    value = row.get(key)
    check(type(value) in (int, str) and re.fullmatch("[0-9]+", str(value)), f"Missing or invalid {key}")
    return int(value)


def match_pictures(units, source, packets, frames, prefixes, first_id):
    """Prove the byte range and independently identify the new pixels at each EOF."""
    n = len(units)
    check(n and n == len(source) == len(packets) == len(frames) == len(prefixes), "Incomplete picture evidence")
    known = set(source)
    check(len(known) == n and all(isinstance(h, str) and re.fullmatch("[0-9a-f]{64}", h) for h in source),
          "Fixture needs distinct, valid pixel hashes")
    seen = set()
    offset = 0
    result = []
    for index, (unit, packet, events) in enumerate(zip(units, packets, prefixes), 1):
        encoded = hashlib.sha256(unit).hexdigest()
        check(unit and number(packet, "pos") == offset and number(packet, "size") == len(unit)
              and packet.get("data_hash") == "SHA256:" + encoded,
              f"Input {index} differs from the encoded packet")
        # Adding a B picture can insert it before previously decoded pictures.
        # Never assume it is the last output, even at EOF.
        pixels = {event["sha256"] for event in events}
        check(len(pixels) == len(events) == index and seen < pixels <= known,
              f"Input {index} did not add exactly one known picture")
        compare_frames(events, [digest for digest in source if digest in pixels])
        digest, = pixels - seen
        seen = pixels
        output = source.index(digest)
        frame = frames[output]
        check(number(frame, "pkt_pos") == offset and number(frame, "pkt_size") == len(unit),
              f"Input {index} byte range does not match output {output + 1}")
        check(frame.get("pict_type") in ("I", "P", "B"), "Unknown fixture picture type")
        result.append(dict(inputIndex=index, replayFrameId=(first_id + index - 1) % 65536,
                           offset=offset, size=len(unit), encodedSha256=encoded,
                           outputIndex=output + 1, pictureType=frame["pict_type"], pixelSha256=digest))
        offset += len(unit)
    return result


def verify_clip(directory, probe, env, reordered):
    directory.mkdir()
    if reordered:
        clip, hashes = make_clip(directory, "ffmpeg", "ffprobe", WIDTH, HEIGHT, FRAMES)
    else:
        clip, hashes = ordinary_clip(directory)
    data = clip.read_bytes()
    units, drained = split_clip(data, len(data))
    check(len(units) == FRAMES, "Expected one input per picture in this fixture")
    chunks = [1, 257, 65536]
    for size in chunks:
        check(split_clip(data, size) == (units, drained), f"Read size {size} changed access units or EOF")

    # Replay the exact same units across a wire counter wrap. The mapping uses
    # byte ranges and independently identified pictures, never the 16-bit ID.
    first_id = 65534
    capture = Capture()
    for i, unit in enumerate(units):
        send_video_frame(capture, ("127.0.0.1", 3334), first_id + i, unit)
    capture.verify(units, first_id)

    entries = json.loads(subprocess.check_output([
        "ffprobe", "-v", "error", "-select_streams", "v:0", "-show_entries",
        "packet=pos,size,data_hash:frame=pkt_pos,pkt_size,pict_type", "-show_data_hash", "sha256",
        "-of", "json", str(clip),
    ], timeout=30))["packets_and_frames"]
    json_file(directory / "positions.json", entries)
    packets = [row for row in entries if row["type"] == "packet"]
    frames = [row for row in entries if row["type"] == "frame"]
    # Bounded to the short fixtures above. Each file ends exactly at a complete
    # access unit. The last decode uses the original file, without a rewrite.
    with TemporaryDirectory(prefix="rm27-hevc-prefix-") as tmp:
        paths = []
        end = 0
        for i, unit in enumerate(units[:-1], 1):
            end += len(unit)
            path = Path(tmp) / f"{i}.hevc"
            path.write_bytes(data[:end])
            paths.append(path)
        prefixes, _ = run_probe(probe, env, directory, "prefixes", [*paths, clip], ["completed"] * len(units))
    mapping = match_pictures(units, hashes, packets, frames, prefixes, first_id)
    changed = sum(x["inputIndex"] != x["outputIndex"] for x in mapping)
    check(bool(changed) == reordered and any(x["pictureType"] == "B" for x in mapping) == reordered,
          "Fixture does not demonstrate the required ordering")
    json_file(directory / "frame-map.json", mapping)
    return dict(clip=clip.name, frames=len(mapping), changed=changed, chunks=chunks, drained=drained,
                bytes=len(data), replayPackets=len(capture.packets))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Debug")
    args = parser.parse_args()
    probe, env = probe_environment(args.configuration)
    directory = ROOT / "logs" / datetime.now().strftime("check-frame-map-%Y%m%d-%H%M%S-%f")
    directory.mkdir(parents=True)
    print(f"Frame map evidence: {directory}", flush=True)
    reordered = verify_clip(directory / "reordered", probe, env, True)
    ordinary = verify_clip(directory / "ordinary", probe, env, False)
    json_file(directory / "summary.json", dict(configuration=args.configuration, probe=str(probe),
                                                reordered=reordered, ordinary=ordinary, passed=True))
    print("PASS: byte ranges, prefix decodes, original pixels, read boundaries, EOF and wrapped packet IDs.")


if __name__ == "__main__":
    main()
