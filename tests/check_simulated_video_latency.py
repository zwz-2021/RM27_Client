"""Replay two known HEVC fixtures through the normal Qt client and measure local first delivery."""
import argparse
import asyncio
from datetime import datetime
import json
import sys
import traceback

from check_hevc_decode import FRAMES, ROOT, check, json_file, probe_environment
from check_hevc_frame_map import split_clip, verify_clip
from check_simulated_video_decode import stop_and_check
from check_udp_receive import exclusive_udp
from live_udp import live_udp_port
from simulator.server import video_datagrams
from video_assembly_peaks import check_serial_peaks
from video_frame_latency import measure_sessions, receptions
from video_input_samples import observe_sender
from video_trace_session import run_sessions


def fixtures(directory, configuration):
    probe, env = probe_environment(configuration)
    clips = {}
    for name in ("reordered", "ordinary"):
        folder = directory / name
        summary = verify_clip(folder, probe, env, name == "reordered")
        mapping = json.loads((folder / "frame-map.json").read_text(encoding="utf-8"))
        units, _ = split_clip((folder / summary["clip"]).read_bytes(), 65536)
        check(len(units) == len(mapping) == FRAMES, f"Incomplete {name} fixture")
        clips[name] = (mapping, units)
    for key in ("pixelSha256", "encodedSha256"):
        check(len({r[key] for mapping, _ in clips.values() for r in mapping}) == 2 * FRAMES,
              f"Receptions must be distinguishable by {key}")
    return clips


async def replay(window, target, name, units):
    port = target[1]
    await window.observe(name + " ready", connectionValue="^订阅就绪$", seatLabel="步兵（只读）",
                         videoPreviewStatus="^等待模拟画面$")
    await window.action("diagnosticsTab")
    await window.observe(name + " empty receiver", udpBindingLabel=rf"已绑定 127\.0\.0\.1:{port}\b",
                         udpAssemblyLabel=r"完整帧 0\b", videoDecodeLabel=r"已解码 0 帧")
    await window.action("overviewTab")
    # Use the exact bytes verified by the prefix decodes. Re-encoding here would
    # not prove which compressed pictures went through this UDP receiver.
    packets = 0
    with live_udp_port() as source, exclusive_udp(source) as sender, observe_sender(video_datagrams) as sent:
        for i, unit in enumerate(units):
            if i:
                await asyncio.sleep(1 / 60)
            parts, size = video_datagrams.send_video_frame(sender, target, 65534 + i, unit)
            check(size == len(unit) + parts * 8, "Wrong packet length")
            packets += parts
    await window.action("diagnosticsTab")
    await window.observe(name + " drained", udpCountersLabel=rf"^有效包 {packets} · 丢弃 0\b",
                         udpAssemblyLabel=rf"完整帧 {FRAMES} · 丢帧 0\b",
                         videoDecodeLabel=rf"(?s)等待输入.*已解码 {FRAMES} 帧.*1920×1080"
                                          r".*排队 0 帧 / 0 字节.*输入丢弃 0 帧")
    await stop_and_check(window, port)
    return sent


def verify(directory, configuration, report):
    clips = fixtures(directory, configuration)
    streams = {name: units for name, (_, units) in clips.items()}
    sent, port = asyncio.run(run_sessions(directory, configuration, streams, replay, trace_video=True))
    log, = directory.glob("client-*.jsonl")
    rows = [json.loads(line) for line in log.read_text(encoding="utf-8").splitlines()]
    results = measure_sessions(rows, [mapping for mapping, _ in clips.values()], sent)
    report.update(clientLog=log.name, clientBusinessPublishes=0, releasedUdpPort=port, sessions=[])
    for name, result, group in zip(clips, results, receptions(rows, len(clips)), strict=True):
        json_file(directory / name / "latency.json", result)
        counts = {key: sum(item["status"] == key for item in result)
                  for key in ("delivered", "undelivered", "unknown")}
        drained = any(r.get("outputIndex") == FRAMES and r["status"] == "delivered" for r in result)
        size = max(map(len, streams[name]))
        peaks = check_serial_peaks(group, size, (size + 1391) // 1392)
        report["sessions"].append(dict(clip=name, lastDelivered=drained, assemblyPeaks=peaks, **counts))
        print(name, counts, flush=True)
    for session in report["sessions"]:
        check(not session["unknown"] and session["delivered"] + session["undelivered"] == FRAMES,
              f"Unverified frames in {session['clip']}. See latency.json")
        check(session["lastDelivered"], "Last decoded picture never reached the Qt sink")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Release", "Debug"), default="Debug")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-simulated-latency-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print("Local assembly-to-sink evidence:", evidence, flush=True)
    summary = dict(configuration=args.configuration, passed=False, entry="scripts/run.ps1")
    try:
        verify(evidence, args.configuration, summary)
        summary["passed"] = True
        print("PASS: two independent maps, actual UDP wrap, restart, drain and per-picture Qt sink times.")
    except Exception:
        summary["error"] = traceback.format_exc()
        print(summary["error"], file=sys.stderr)
    json_file(evidence / "summary.json", summary)
    raise SystemExit(0 if summary["passed"] else 1)
