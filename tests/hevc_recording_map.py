"""Cross-check finite 1080p60 Annex B inputs using packet positions and independent input tags."""
from functools import partial
import hashlib
import json
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory

from check_hevc_decode import HEIGHT, WIDTH, check, json_file
from check_hevc_frame_map import number
from simulator.server.hevc_annexb import HevcAnnexBFrameExtractor


def encoded_units(path):
    """Stream the same access units as the simulator. Keep only byte ranges and hashes."""
    extractor = HevcAnnexBFrameExtractor()
    digest = hashlib.sha256()
    units = []
    offset = 0

    def record(unit):
        nonlocal offset
        check(0 < len(unit) <= 2 * 1024 * 1024, f"Input at {offset} outside the assembly budget")
        units.append(dict(offset=offset, size=len(unit), encodedSha256=hashlib.sha256(unit).hexdigest()))
        offset += len(unit)

    with path.open("rb") as stream:
        while data := stream.read(65536):
            digest.update(data)
            for unit in extractor.push(data):
                record(unit)
        tail = extractor.flush()
        check(tail and not extractor.flush(), "Missing or repeated final access unit")
        for unit in tail:
            record(unit)
        check(offset == stream.tell(), "Extractor lost or added bytes")
    return units, digest.hexdigest()


def read_frame_hashes(text):
    """Raw pixels in presentation order, with no frame-rate conversion."""
    lines = text.splitlines()
    check("#hash: SHA256" in lines and f"#dimensions 0: {WIDTH}x{HEIGHT}" in lines
          and "#codec_id 0: rawvideo" in lines, "Unexpected framehash format")
    hashes = []
    for line in lines:
        if line.startswith("#"):
            continue
        fields = [s.strip() for s in line.split(",")]
        i = str(len(hashes))
        check(len(fields) == 6 and fields[:5] == ["0", i, i, "1", str(WIDTH * HEIGHT * 3 // 2)]
              and re.fullmatch("[0-9a-f]{64}", fields[5]), f"Broken pixel record at output {i}")
        hashes.append(fields[5])
    check(hashes, "No decoded raw pictures")
    return hashes


def match_recording(units, packets, frames, tagged_packets, tags, hashes):
    """Agree on position, original bytes, and the unique packet tag carried through reordering."""
    n = len(units)
    check(n > 0 and all(len(rows) == n for rows in (packets, frames, tagged_packets, tags, hashes)),
          "Missing or extra input, packet, output or tag")
    by_tag = {}
    previous_tag = -1
    offset = 0
    for i, (unit, packet, labeled) in enumerate(zip(units, packets, tagged_packets), 1):
        check(unit["offset"] == offset and number(packet, "pos") == offset
              and number(packet, "size") == number(labeled, "size") == unit["size"] > 0
              and packet.get("data_hash") == labeled.get("data_hash") == "SHA256:" + unit["encodedSha256"],
              f"Input {i} differs from original or tagged packet")
        tag = number(labeled, "pts")
        check(tag > previous_tag, "Duplicate or reversed packet tag")
        by_tag[tag] = i
        previous_tag = tag
        offset += unit["size"]
    mapping = [None] * n
    for output, (frame, line, pixels) in enumerate(zip(frames, tags, hashes), 1):
        fields = line.split()
        check(len(fields) == 2 and fields[0] == str(output - 1) and fields[1].isascii() and fields[1].isdigit(),
              f"Missing or invalid tag for output {output}")
        index = by_tag.pop(int(fields[1]), None)
        check(index is not None, f"Unknown or reused packet at output {output}")
        unit = units[index - 1]
        check(number(frame, "pkt_pos") == unit["offset"] and number(frame, "pkt_size") == unit["size"],
              f"Input tag and byte range disagree at output {output}")
        check((frame.get("width"), frame.get("height"), frame.get("pix_fmt")) == (WIDTH, HEIGHT, "yuv420p")
              and frame.get("pict_type") in ("I", "P", "B") and re.fullmatch("[0-9a-f]{64}", pixels),
              f"Unsupported picture at output {output}")
        mapping[index - 1] = dict(unit, inputIndex=index, outputIndex=output, pictureType=frame["pict_type"],
                                  pixelSha256=pixels)
    check(not by_tag, "Some inputs have no matching picture")
    return mapping


def run_tool(args, *, timeout=300):
    # Even a zero exit status can accompany a corrupt slice or missing reference.
    proc = subprocess.run([args[0], "-v", "error", *args[1:]], capture_output=True, timeout=timeout)
    check(proc.returncode == 0 and not proc.stderr.strip(),
          f"{args[0]} reported {proc.returncode}: {proc.stderr[:1000].decode(errors='replace')}")
    return proc.stdout.decode("utf-8")


def recording_map(clip, directory, *, timeout=300):
    """Analyze a completed local recording, after capturing it. No re-encode or original timestamps."""
    run_step = partial(run_tool, timeout=timeout)
    units, digest = encoded_units(clip)
    args = ["ffprobe", "-threads", "2", "-err_detect", "explode", "-select_streams", "v:0",
            "-show_data_hash", "sha256", "-of", "json", "-show_entries"]
    source = json.loads(run_step([*args, "packet=pos,size,data_hash:frame=pkt_pos,pkt_size,pict_type,width,height,"
                                  "pix_fmt:stream=codec_name,r_frame_rate", "-f", "hevc", str(clip)]))
    json_file(directory / "source-positions.json", source)
    stream, = source["streams"]
    check(stream["codec_name"] == "hevc" and stream["r_frame_rate"] == "60/1", "Expected 60 fps HEVC")
    entries = source["packets_and_frames"]
    packets = [e for e in entries if e["type"] == "packet"]
    frames = [e for e in entries if e["type"] == "frame"]

    with TemporaryDirectory(prefix="rm27-packet-tags-") as tmp:
        tagged = Path(tmp) / "tagged.nut"
        # Assign separated, increasing PTS labels to the copied packets. Read back
        # their actual values below. These labels are never used as measurements.
        run_step(["ffmpeg", "-nostdin", "-xerror", "-f", "hevc", "-i", str(clip), "-map", "0:v:0",
                  "-c:v", "copy", "-bsf:v", "setts=pts=N*20000:dts=N*20000:duration=20000", "-f", "nut", str(tagged)])
        labeled = json.loads(run_step([*args, "packet=pts,size,data_hash", str(tagged)]))["packets"]
        json_file(directory / "tagged-packets.json", labeled)
        # ptsi in the encoder statistics is the input tag, before setpts. Give
        # the raw output a clean sequence without duplicating or dropping pixels.
        stats = directory / "decoded-tags.txt"
        raw = run_step(["ffmpeg", "-nostdin", "-xerror", "-threads", "2", "-err_detect", "explode",
                        "-i", str(tagged), "-map", "0:v:0", "-vf", "settb=1/60,setpts=N", "-fps_mode", "passthrough",
                        "-stats_enc_pre", str(stats), "-stats_enc_pre_fmt", "{n} {ptsi}", "-pix_fmt", "yuv420p",
                        "-f", "framehash", "-hash", "sha256", "-"])
        (directory / "decoded-pixels.txt").write_text(raw, encoding="utf-8")
        tags = stats.read_text(encoding="ascii").splitlines()
    mapping = match_recording(units, packets, frames, labeled, tags, read_frame_hashes(raw))
    json_file(directory / "recording-map.json", mapping)
    return mapping, digest
