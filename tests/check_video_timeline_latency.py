"""Read-only recomputation of assembly-to-Qt times from a saved --check-timeline run."""
import argparse
import json
from pathlib import Path

from live_resources import MIB
from video_decoder_reference import bounded
from video_timeline_latency import measure, read_map, read_run, same


def recheck(directory):
    report = json.loads(bounded(directory / "summary.json", MIB))
    frames, sent, group = read_run(directory, report)
    mapping = read_map(directory, frames)
    result, stats, window, counts = measure(group, sent, mapping, report["displayWhileReceiving"])
    same(json.loads(bounded(directory / "full-latency.json", len(frames) * 512)), result, "per-input latency")
    same(report["verifiedDisplayWindow"], window, "delivery window")
    same(report["fullLatency"], stats, "latency statistics")
    for key, value in counts.items():
        same(report["continuous"][key], value, key)
    return stats


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--replay", type=Path, required=True, help="One complete continuous timeline evidence folder")
    stats = recheck(parser.parse_args().replay)
    print("Recomputed local assembly-to-Qt times only. See the original report for other checks.")
    print(json.dumps(stats, sort_keys=True))
    raise SystemExit(0 if stats["passed"] else 1)
