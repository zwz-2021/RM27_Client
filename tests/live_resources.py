"""Timed samples of the client already owned by a Windows Qt test driver."""
import asyncio
import json
import math
from pathlib import Path
from statistics import linear_regression
import time


INTERVAL = 5
MIB = 1024 * 1024


def require(condition, reason):
    if not condition:
        raise AssertionError(reason)


def schedule(seconds):
    if type(seconds) is not int or seconds < 30 or seconds % INTERVAL:
        raise ValueError(f"Duration must be at least 30 seconds and divisible by {INTERVAL}")
    return range(0, seconds + 1, INTERVAL)


async def measure(window, evidence, seconds, read_controls=None):
    """Take the process sample first. An interrupted check keeps only real observations."""
    times = schedule(seconds)
    rows = []
    with (evidence / "resources.jsonl").open("x", encoding="utf-8") as log:
        start = time.monotonic()
        for offset in times:
            deadline = start + offset
            while (remaining := deadline - time.monotonic()) > 0:
                await asyncio.sleep(remaining)
            requested = time.monotonic()
            sample = await window.action("processSample")
            at = time.monotonic()
            row = {**sample, "offset": offset, "at": at, "requestedAt": requested, "start": start}
            log.write(json.dumps(row) + "\n")
            log.flush()
            require(at < deadline + INTERVAL, f"Missed sample deadline at {offset} seconds")
            rows.append(row)
            if read_controls and offset < seconds:
                await read_controls(window, offset)
    return rows


def summarize(rows, receipt, executable, seconds):
    """Check attribution and completeness before estimating post-startup change."""
    times = schedule(seconds)
    require(len(rows) == len(times), f"Expected {len(times)} samples, got {len(rows)}")
    require(receipt["observation"] == "closed", "Missing shutdown receipt")
    pid = receipt["productPid"]
    require(type(pid) is int and pid > 0, "Missing product PID")
    start = rows[0]["start"]
    key = rows[0]["startedUtc"], rows[0]["hwnd"]
    require(isinstance(key[0], str) and key[0] and type(key[1]) is int and key[1] != 0,
            "Invalid client identity")
    for offset, row in zip(times, rows, strict=True):
        require(row["productPid"] == pid and key == (row["startedUtc"], row["hwnd"])
                and Path(row["executable"]).resolve() == executable.resolve(), "Unexpected process or window")
        require(row["start"] == start and row["offset"] == offset and math.isfinite(start)
                and start + offset <= row["requestedAt"] <= row["at"] < start + offset + INTERVAL,
                f"Missing, late or disordered observation at {offset} seconds")
        for field in ("privateBytes", "workingSetBytes", "peakWorkingSetBytes", "handles", "threads"):
            require(type(row[field]) is int and row[field] > 0, f"Invalid {field} at {offset} seconds")
        require(row["workingSetBytes"] <= row["peakWorkingSetBytes"], "Invalid peak working set")

    skip = min(120 // INTERVAL, (len(rows) - 1) // 3)
    late = rows[skip:]
    report = {"productPid": pid, "samples": len(rows), "seconds": seconds, "interval": INTERVAL,
              "warmupSeconds": late[0]["offset"], "postWarmupSamples": len(late),
              "longestSampleMs": round(1000 * max(r["at"] - r["requestedAt"] for r in rows), 3),
              "peakWorkingSetBytes": max(r["peakWorkingSetBytes"] for r in rows)}
    for field in ("privateBytes", "workingSetBytes", "handles", "threads"):
        post = [r[field] for r in late]
        report[field] = {"start": rows[0][field], "postWarmup": post[0], "end": post[-1],
                         "max": max(r[field] for r in rows), "postWarmupDelta": post[-1] - post[0]}
        if field in ("privateBytes", "workingSetBytes"):
            trend = linear_regression([r["at"] - start for r in late], post)
            report[field]["postWarmupMiBPerMinute"] = round(trend.slope * 60 / MIB, 4)
    return report
