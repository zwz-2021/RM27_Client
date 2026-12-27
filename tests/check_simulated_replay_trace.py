"""Check bounded, opt-in replay logs against independent YUV planes on the normal Qt window."""
import argparse
import asyncio
from datetime import datetime
import hashlib
import json
import re
import subprocess
import sys
import time
import traceback

from check_hevc_decode import ROOT, check, json_file
from check_hevc_frame_map import split_clip
from check_link_snapshot import save_snapshot
from check_simulated_video_decode import stop_and_check
from check_udp_receive import exclusive_udp
from live_udp import live_udp_port
from simulator.server.video_datagrams import send_video_frame
from video_assembly_peaks import EVENT, check_serial_peaks
from video_delivery_samples import check_complete_decode, check_deliveries
from video_frame_latency import receptions
from video_input_samples import check_inputs
from video_replay_samples import BATCH, LIMIT, read_replay
from video_trace_session import run_sessions


def fixture(count, v):
    # Distinguish every ordinal, including the two sides of the limit and a restart.
    planes = [bytes([24 + i % 200]) * 1024 + bytes([80 + i // 200]) * 256 + bytes([v]) * 256
              for i in range(count)]
    expected = [hashlib.sha256(frame).hexdigest() for frame in planes]
    stream = subprocess.run([
        "ffmpeg", "-v", "error", "-nostdin", "-f", "rawvideo", "-pixel_format", "yuv420p",
        "-video_size", "32x32", "-framerate", "60", "-i", "pipe:0", "-c:v", "libx265",
        "-x265-params", "lossless=1:keyint=1:repeat-headers=1:info=0:log-level=error:pools=none:frame-threads=1",
        "-f", "hevc", "pipe:1"], input=b"".join(planes), stdout=subprocess.PIPE, check=True, timeout=30)
    units, _ = split_clip(stream.stdout, 4096)
    check(len(units) == count == len(set(expected)), "Fixture lost or duplicated an access unit")
    return units, expected


async def wait_for_capacity(window, sent):
    # Limit submission bursts, independently of how fast this machine decodes.
    # Allow for the decoder's delayed pictures before the final drain.
    deadline = time.monotonic() + 12
    while True:
        label = (await window.action("snapshot")).get("videoDecodeLabel") or ""
        match = re.search(r"已解码 (\d+) 帧.*输入丢弃 (\d+) 帧", label)
        if match:
            check(int(match[2]) == 0, f"Unexpected decoder rejection at {sent}: {label}")
            if int(match[1]) >= sent - 5:
                return
        check(time.monotonic() < deadline, f"No room for another test burst at {sent}: {label}")
        await asyncio.sleep(0.04)


async def send_bursts(window, target, name, units):
    await window.observe(name + " ready", connectionValue="^订阅就绪$", videoPreviewStatus="^等待模拟画面$")
    await window.action("diagnosticsTab")
    await window.observe(name + " empty", udpBindingLabel=rf"已绑定 127\.0\.0\.1:{target[1]}\b",
                         udpAssemblyLabel=r"完整帧 0\b", videoDecodeLabel=r"已解码 0 帧")
    sent = []
    with live_udp_port() as source, exclusive_udp(source) as sender:
        for i, unit in enumerate(units):
            if i and i % 24 == 0:
                await wait_for_capacity(window, i)
            wire = (65534 + i) % 65536
            parts, size = send_video_frame(sender, target, wire, unit)
            check(parts == 1 and size == len(unit) + 8, "Expected one complete small input per datagram")
            sent.append(dict(index=i + 1, bytes=len(unit), frameId=wire, sha256=hashlib.sha256(unit).hexdigest()))
    count = len(sent)
    await window.observe(name + " drained", udpCountersLabel=rf"^有效包 {count} · 丢弃 0\b",
                         udpAssemblyLabel=rf"完整帧 {count} · 丢帧 0\b",
                         videoDecodeLabel=rf"等待输入.*已解码 {count} 帧.*32×32.*排队 0 帧 / 0 字节.*输入丢弃 0 帧")
    folder = window.evidence
    title = json.loads((folder / "infantry.json").read_bytes())["window"]["title"]
    snapshot = await save_snapshot(window, folder, title, name + "-snapshot")
    check(snapshot["decode"]["decoded_frames_total"] == str(count), "Snapshot is from another reception")
    raw = (folder / "link-snapshot.json").read_bytes()
    check(not any(key in raw for key in (b"sha256", b"presentedNs", b"assembledNs", b"replay_",
                                         b"longest", b"lastNs", b"fromOutput", b"toOutput", b"timeline_", b"offsets",
                                         b"omittedInputs", b"omittedPictures", b"omittedTail", b"omittedPrefix",
                                         b"pendingReplaced", b"assembly_peaks", b"frameFragments")), "Trace data leaked into the snapshot")
    await stop_and_check(window, target[1])
    return sent


def verify_session(rows, sent, expected, mode):
    events = [row["event"] for row in rows]
    check(not any(event.startswith("video.timeline_") for event in events), "Unexpected timeline")
    if mode != "replay":
        check(not any(event.startswith("video.replay_") for event in events), "Unexpected extended trace")
    if mode == "off":
        check(not set(events).intersection({EVENT, "video.input_samples", "video.decode_frame", "video.decode_queue",
                                            "video.display_timing"}), "Disabled trace emitted samples")
        return dict(sent=len(sent), sampled=0)
    peaks = check_serial_peaks(rows, max(row["bytes"] for row in sent), 1)
    queue, = [json.loads(row["detail"]) for row in rows if row["event"] == "video.decode_queue"]
    check_complete_decode(queue, len(sent), max(item["bytes"] for item in sent))
    timing, = [json.loads(row["detail"]) for row in rows if row["event"] == "video.display_timing"]
    if mode == "replay":
        inputs, pictures, counts = read_replay(rows, sent)
    else:
        check(set(timing) == {"intervals", "elapsedNs", "over100ms", "maxGapMs"}, "Extended prefix timing")
        check_inputs(rows, [sent[:BATCH]])
        pictures, = check_deliveries(rows)
        inputs, = [json.loads(row["detail"]) for row in rows if row["event"] == "video.input_samples"]
        counts = {}
    size = min(len(sent), LIMIT if mode == "replay" else BATCH)
    check(len(pictures) == len(inputs) == size, "Incomplete or unbounded trace")
    for i, (item, frame) in enumerate(zip(inputs, pictures, strict=True)):
        check((frame["width"], frame["height"], frame["sha256"]) == (32, 32, expected[i]),
              f"Wrong original planes at picture {i + 1}")
        check(frame["presentedNs"] is None or frame["presentedNs"] >= item["assembledNs"],
              "Intra picture reached the sink before assembly")
    tail = [item["presentedNs"] for item in pictures[BATCH:]]
    if mode == "replay" and len(sent) > LIMIT:
        check(None in tail and any(t is not None for t in tail), "Expected both delivered and replaced tail pictures")
    return dict(sent=len(sent), sampled=size, trace=counts, queue=queue, timing=timing, assemblyPeaks=peaks,
                tailDelivered=len(tail) - tail.count(None), tailUndelivered=tail.count(None))


async def verify(directory, configuration, report):
    large, ref = fixture(LIMIT + 193, 112)
    fresh, again = fixture(65, 144)
    for mode in ("replay", "prefix", "off"):
        folder = directory / mode
        folder.mkdir()
        streams = {"overflow": large, "reopen": fresh} if mode == "replay" else {"control": fresh}
        oracles = [ref, again] if mode == "replay" else [again]
        sent, port = await run_sessions(folder, configuration, streams, send_bursts,
                                        trace_video=mode == "prefix", trace_replay=mode == "replay")
        log, = folder.glob("client-*.jsonl")
        lines = log.read_bytes().splitlines(keepends=True)
        rows = [json.loads(line) for line in lines]
        groups = receptions(rows, len(streams))
        sessions = [verify_session(group, wire, hashes, mode)
                    for group, wire, hashes in zip(groups, sent, oracles, strict=True)]
        lengths = [len(line) for row, line in zip(rows, lines) if row["event"].startswith("video.replay_")]
        check(max(lengths, default=0) <= 8192, "Replay log line exceeded 8 KiB")
        check(log.stat().st_size <= 2 * 1024 * 1024, "Client log exceeded 2 MiB")
        report[mode] = dict(sessions=sessions, extensionRecords=len(lengths), maxLineBytes=max(lengths, default=0),
                            extensionBytes=sum(lengths), releasedUdpPort=port, clientBusinessPublishes=0)
        print(mode, [entry["sampled"] for entry in sessions], "samples,", sum(lengths), "extension bytes", flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Release", "Debug"), default="Debug")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-replay-trace-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print("Replay trace evidence:", evidence, flush=True)
    summary = dict(configuration=args.configuration, passed=False)
    try:
        asyncio.run(verify(evidence, args.configuration, summary))
        summary["passed"] = True
        print("PASS: bounded replay, overflow, restart, prefix, disabled trace and snapshots.")
    except Exception:
        summary["error"] = traceback.format_exc()
        print(summary["error"], file=sys.stderr)
    json_file(evidence / "summary.json", summary)
    raise SystemExit(0 if summary["passed"] else 1)
