"""Match packets, input tags and decoded pixels without assuming distinct or in-order pictures."""
import argparse
from datetime import datetime
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import traceback

from check_hevc_decode import ROOT, check, compare_frames, json_file, nal_units, probe_environment, run_probe
from check_hevc_frame_map import verify_clip
from hevc_recording_map import recording_map


def compare_mapping(mapping, reference):
    # The independent short-fixture table assigns a synthetic network ID.
    check(mapping == [{k: v for k, v in row.items() if k != "replayFrameId"} for row in reference],
          "Range, ordering or pixels differ from the independent prefix decodes")


def describe(mapping, digest):
    return dict(sha256=digest, frames=len(mapping), bytes=sum(r["size"] for r in mapping),
                reordered=sum(r["inputIndex"] != r["outputIndex"] for r in mapping),
                repeatedPixels=len(mapping) - len({r["pixelSha256"] for r in mapping}),
                repeatedInputs=len(mapping) - len({r["encodedSha256"] for r in mapping}))


def verify_damaged(clip, reference):
    data = clip.read_bytes()
    start = next(pos for kind, pos, _ in nal_units(data) if kind < 32)
    tail = next(pos for kind, pos, _ in nal_units(data[reference[-1]["offset"]:]) if kind < 32)
    cases = {"truncated": data[:start + 3],
             "missingReference": data[:reference[1]["offset"]] + data[reference[2]["offset"]:],
             "damagedTail": data[:reference[-1]["offset"] + tail + 3]}
    rejected = []
    for name, damaged in cases.items():
        with TemporaryDirectory(prefix="rm27-damaged-") as tmp:
            path = Path(tmp) / "damaged.hevc"
            path.write_bytes(damaged)
            try:
                mapping, _ = recording_map(path, path.parent)
            except AssertionError as error:
                # The same tools must work on the intact stream first.
                rejected.append(dict(case=name, reason=str(error)[:300]))
            else:
                # A missing access unit may leave a perfectly decodable shorter
                # file. Only the independent original can diagnose this case.
                check(len(mapping) != len(reference), f"{name}: corrupt stream went undiagnosed")
                rejected.append(dict(case=name, reason="Frame count differs from independent reference"))
    return rejected


def verify_repeated(folder, clip, reference):
    # Repeat the entire B-frame stream: two byte-identical access units must
    # retain their distinct positions even for byte-identical output pictures.
    folder.mkdir()
    repeated = folder / "twice.hevc"
    data = clip.read_bytes()
    repeated.write_bytes(data * 2)
    second = [dict(row, offset=row["offset"] + len(data), inputIndex=row["inputIndex"] + len(reference),
                   outputIndex=row["outputIndex"] + len(reference)) for row in reference]
    mapping, digest = recording_map(repeated, folder)
    compare_mapping(mapping, reference + second)
    return describe(mapping, digest)


def verify(directory, probe, env, recording, report):
    for name in ("ordinary", "reordered"):
        folder = directory / name
        info = verify_clip(folder, probe, env, name == "reordered")
        clip = folder / info["clip"]
        reference = json.loads((folder / "frame-map.json").read_bytes())
        mapping, digest = recording_map(clip, folder)
        compare_mapping(mapping, reference)
        report[name] = describe(mapping, digest)
        if name == "reordered":
            report["damaged"] = verify_damaged(clip, reference)
            report["repeated"] = verify_repeated(directory / "repeated", clip, reference)

    if recording is not None:
        folder = directory / "recording"
        folder.mkdir()
        print("Checking recording through EOF...", flush=True)
        mapping, digest = recording_map(recording, folder)
        # Verify all original, untagged pictures through the product's decoder.
        runs, _ = run_probe(probe, env, folder, "original", [recording], ["completed"], timeout=150)
        compare_frames(runs[0], [row["pixelSha256"] for row in sorted(mapping, key=lambda r: r["outputIndex"])])
        report["recording"] = describe(mapping, digest)
        print(report["recording"], flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Release", "Debug"), default="Debug")
    parser.add_argument("--recording", type=Path, help="Optional local raw 1080p60 Annex B HEVC recording")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-recording-map-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print("Recording map evidence:", evidence, flush=True)
    summary = dict(configuration=args.configuration, passed=False)
    try:
        verify(evidence, *probe_environment(args.configuration), args.recording, summary)
        summary["passed"] = True
        print("PASS: original packet ranges, tagged pictures, independent pixels and final drain.")
    except Exception:
        summary["error"] = traceback.format_exc()
        print(summary["error"], file=sys.stderr)
    json_file(evidence / "summary.json", summary)
    raise SystemExit(0 if summary["passed"] else 1)
