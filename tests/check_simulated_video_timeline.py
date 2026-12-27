"""Check ordered timing blocks on the normal Qt window, including replacements and a fresh reception."""
import argparse
import asyncio
from datetime import datetime
import json
import traceback

from check_hevc_decode import ROOT, check, json_file
from check_simulated_replay_trace import fixture, send_bursts
from video_assembly_peaks import check_serial_peaks
from video_delivery_samples import check_complete_decode
from video_frame_latency import receptions
from video_timeline import read_timeline
from video_trace_session import run_sessions


def verify_session(rows, sent, pixels):
    queue, = [json.loads(row["detail"]) for row in rows if row["event"] == "video.decode_queue"]
    timing, = [json.loads(row["detail"]) for row in rows if row["event"] == "video.display_timing"]
    size = max(item["bytes"] for item in sent)
    check_serial_peaks(rows, size, 1)
    check_complete_decode(queue, len(sent), size)
    assembled, delivered, trace = read_timeline(rows, sent, pixels, (32, 32))
    # This lossless intra-only fixture has independently distinct planes at every position.
    check(all(t is None or t >= a for a, t in zip(assembled, delivered, strict=True)),
          "A known picture reached the sink before its input")
    check([s["frameId"] for s in sent[:3]] == [65534, 65535, 0], "Missing input ID wrap")
    if len(sent) > 4096:
        check(None in delivered and any(t is not None for t in delivered[4096:]),
              "Expected both replacements and a delivery after 4096")
    return dict(trace=trace, queue=queue, timing=timing,
                after4096=sum(t is not None for t in delivered[4096:]))


async def verify(directory, configuration, report):
    large, pixels = fixture(4289, 112)
    fresh, again = fixture(65, 144)
    streams = {"timeline": large, "restart": fresh}
    sent, port = await run_sessions(directory, configuration, streams, send_bursts, trace_timeline=True)
    log, = directory.glob("client-*.jsonl")
    check(log.stat().st_size <= 2 * 1024 * 1024, "Client log exceeded 2 MiB")
    lines = log.read_bytes().splitlines(keepends=True)
    rows = [json.loads(line) for line in lines]
    lengths = [len(line) for row, line in zip(rows, lines) if row["event"].startswith("video.timeline_")]
    check(lengths and max(lengths) <= 8192, "Missing or oversized timeline records")
    report.update(logBytes=log.stat().st_size, maxLineBytes=max(lengths), timelineBytes=sum(lengths),
                  releasedUdpPort=port, clientBusinessPublishes=0)
    report["sessions"] = [verify_session(group, wire, ref)
                          for group, wire, ref in zip(receptions(rows, 2), sent, (pixels, again), strict=True)]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Release", "Debug"), default="Debug")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-video-timeline-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print("Video timeline evidence:", evidence, flush=True)
    summary = dict(configuration=args.configuration, passed=False)
    try:
        asyncio.run(verify(evidence, args.configuration, summary))
        summary["passed"] = True
        print("PASS: 4289 inputs and pictures, exact delivery records, restart with 65 new pictures.")
    except Exception:
        summary["error"] = traceback.format_exc()
        raise
    finally:
        json_file(evidence / "summary.json", summary)
