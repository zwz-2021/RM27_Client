"""Compare real simulated UDP receptions with handwritten fragment and byte peaks on one Qt window."""
import argparse
import asyncio
from datetime import datetime
import hashlib
import json
import struct
import sys
import traceback

from check_hevc_decode import ROOT, check, json_file
from check_simulated_replay_trace import fixture
from check_simulated_video_decode import stop_and_check
from live_udp import exclusive_udp, live_udp_port
from video_assembly_peaks import check_assembly_peaks
from video_delivery_samples import check_deliveries
from video_frame_latency import receptions
from video_input_samples import check_inputs
from video_trace_session import run_sessions


def packet(frame, part, length, payload):
    return struct.pack(">HHI", frame, part, length) + payload


def scenario(wire, outputs, peaks, *, invalid=0, timeout=0, conflict=0, limit=0, duplicate=0, late=0):
    size, parts, frames, total, count = peaks
    assembly = (f"本机模拟组帧 · 完整帧 {len(outputs)} · 丢帧 {timeout + conflict + limit}"
                f"（超时 {timeout} · 冲突 {conflict} · 超出预算 {limit}） · 重复分片 {duplicate} · 迟到分片 {late}"
                "\n在途 0 帧 · 缓存 0 字节（0 片）")
    return dict(wire=wire, outputs=outputs, assembly=assembly, packets=f"有效包 {len(wire) - invalid} · 丢弃 {invalid}",
                peaks=dict(frameBytes=size, frameFragments=parts, pendingFrames=frames,
                           bufferedBytes=total, bufferedFragments=count))


def scenarios():
    (a, b, c), (pa, pb, pc) = fixture(3, 112)
    check(all(32 < len(unit) < 1024 for unit in (a, b, c)), "Unexpected HEVC fixture size")
    # 65535 completes in reverse order with seven bytes of 0 outstanding.
    tail = packet(65535, 2, len(a), a[32:])
    overlap = [tail, tail, packet(0, 1, len(b), b[9:16]), packet(65535, 1, len(a), a[8:32]),
               packet(65535, 0, len(a), a[:8]), tail, packet(0, 0, len(b), b[:9]), packet(0, 2, len(b), b[16:])]
    # A contradictory duplicate and a late fragment must not raise either byte peak.
    overlap += [packet(1, 0, 1500, b"x"), packet(1, 0, 1500, b"y" * 1024), packet(1, 1, 1500, b"z")]
    # Eight one-byte prefixes, four more single bytes and a ninth frame that cannot enter.
    overlap += [packet(i, 0, 2097152, b"A") for i in range(2, 10)]
    overlap += [packet(i, 1, 2097152, b"B") for i in range(2, 6)]
    overlap += [packet(10, 0, 2097152, b"C" * 1392), b"\0"]
    # 首片没有规定起点。用两片标出实际缺号和超预算跨度，计入先到的一个字节。
    rejected = [
        packet(7, 0, 2, b"A"), packet(7, 2, 2, b"X"),
        packet(8, 0, 2097153, b"Y" * 1392),
        packet(9, 1, 8192, b"B"), packet(9, 4097, 8192, b"Z"),
    ]
    return {
        "empty": scenario([], [], (0, 0, 0, 0, 0)),
        "overlap": scenario(overlap, [(65535, a, pa), (0, b, pb)],
                            (max(len(a), len(b)), 3, 8, max(len(a) + 7, len(b)), 12),
                            invalid=1, timeout=8, conflict=1, limit=1, duplicate=1, late=2),
        "refused": scenario(rejected, [], (1, 1, 1, 1, 1), conflict=1, limit=2),
        "restart": scenario([packet(0, 0, len(c), c)], [(0, c, pc)], (len(c), 1, 1, len(c), 1)),
    }


async def send_scenario(window, target, name, case):
    await window.observe(name + " ready", connectionValue="^订阅就绪$", videoPreviewStatus="^等待模拟画面$")
    await window.action("diagnosticsTab")
    await window.observe(name + " initial", udpBindingLabel=rf"已绑定 127\.0\.0\.1:{target[1]}\b",
                         udpAssemblyLabel=r"完整帧 0 · 丢帧 0\b", udpCountersLabel=r"^有效包 0 · 丢弃 0\b")
    with live_udp_port() as source, exclusive_udp(source) as sender:
        for data in case["wire"]:
            check(sender.sendto(data, target) == len(data), "Short UDP send")
        expected = {"udpHeaderLabel": rf"来源 127\.0\.0\.1:{source}\b"} if case["wire"] else {}
        count = len(case["outputs"])
        await window.observe(name + " drained", udpCountersLabel="^" + case["packets"] + r"\b",
                             udpAssemblyLabel="^" + case["assembly"].replace("\n", r"\s+") + "$",
                             videoDecodeLabel=rf"已解码 {count} 帧", **expected)
        await stop_and_check(window, target[1])
    return dict(name=name, sourcePort=source, datagrams=[data.hex() for data in case["wire"]])


async def verify(directory, configuration, report):
    cases = scenarios()
    sent, port = await run_sessions(directory, configuration, cases, send_scenario, trace_video=True)
    log, = directory.glob("client-*.jsonl")
    rows = [json.loads(line) for line in log.read_bytes().splitlines()]
    report.update(releasedUdpPort=port, clientLog=log.name, clientBusinessPublishes=0, sessions={})
    for (name, case), group, wire in zip(cases.items(), receptions(rows, len(cases)), sent, strict=True):
        check(wire["name"] == name and [bytes.fromhex(s) for s in wire["datagrams"]] == case["wire"],
              f"Changed sender fixture for {name}")
        peaks = check_assembly_peaks(group, case["peaks"])
        check(group[1]["detail"] == case["assembly"] and group[3]["detail"] == case["packets"],
              f"Wrong final assembly or UDP counters for {name}")
        check_inputs(group, [[dict(index=i, frameId=frame, bytes=len(unit), sha256=hashlib.sha256(unit).hexdigest())
                              for i, (frame, unit, _) in enumerate(case["outputs"], 1)]])
        pictures, = check_deliveries(group)
        check([p["sha256"] for p in pictures] == [pixel for _, _, pixel in case["outputs"]],
              f"Unexpected decoded output for {name}")
        report["sessions"][name] = dict(packets=case["packets"], assembly=case["assembly"], assemblyPeaks=peaks,
                                        senderPortReleased=wire["sourcePort"])
        print(name, peaks, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Release", "Debug"), default="Debug")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-assembly-peaks-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print("Assembly peak evidence:", evidence, flush=True)
    summary = dict(configuration=args.configuration, passed=False)
    try:
        asyncio.run(verify(evidence, args.configuration, summary))
        summary["passed"] = True
        print("PASS: four independent assembly sessions in one Qt window.")
    except Exception:
        summary["error"] = traceback.format_exc()
        print(summary["error"], file=sys.stderr)
    json_file(evidence / "summary.json", summary)
    raise SystemExit(0 if summary["passed"] else 1)
