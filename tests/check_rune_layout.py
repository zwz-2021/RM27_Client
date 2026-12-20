"""AT-048/060. Inspect the actual workbench, its text bounds and captured pixels at three scales."""
import argparse
import asyncio
from datetime import datetime
from itertools import combinations
from math import isclose
import os
from unittest.mock import patch

from check_mqtt_receive import ROOT, QtProbe, require
from check_rune_panel import IDENTITIES, LARGE, feed
from check_rune_receive import dump, executable_for
from rune_pending import PROGRESS, TOPIC

# Maximum uint32 in both fields, most negative finite float32.
LONG = "08ffffffff0f10ffffffff0f1dffff7fff"
CASES = ((LONG, ["未知（4294967295）", "4294967295 个 · 超出范围", "原值 -3.4028235e+38 · 待核对"]),
         (PROGRESS, ["正在激活 · 大机关", "4 个", "7.25 环"]))


def inside(child, parent):
    return child[0] >= parent[0] and child[1] >= parent[1] and child[2] <= parent[2] and child[3] <= parent[3]


def check(layout, scale, size, expected):
    require(layout["saved"] and isclose(layout["scale"], scale, abs_tol=1e-5) and layout["size"] == list(size),
            f"wrong scale or capture size: {layout}")
    panel = layout["panel"]
    require(inside(panel, layout["viewport"]), f"panel clipped: {layout}")
    labels = layout["labels"]
    texts = {label["id"]: label["text"] for label in labels if label["id"]}
    require(texts == dict(zip(("runeFreshness", "runeStatus", "runeArms", "runeAverage"),
                              ("已收到", *expected))), f"unexpected readouts: {texts}")
    require(sorted(label["text"] for label in labels if not label["id"])
            == sorted(["本方能量机关", "状态", "已激活灯臂", "平均环数"]), f"missing captions: {labels}")
    for label in labels:
        x, y, right, bottom = label["bounds"]
        require(inside(label["bounds"], panel) and not label["truncated"] and label["lines"] == 1
                and 0 < label["width"] <= right - x + .5 and 0 < label["height"] <= bottom - y + .5,
                f"text clipped or missing: {label}, panel {panel}")
    for a, b in combinations(labels, 2):
        x, y, r, d = a["bounds"]
        left, top, right, bottom = b["bounds"]
        require(x >= right or y >= bottom or r <= left or d <= top, f"overlap: {a} and {b}")


async def exercise(exe, folder, robot, scale):
    name = f"seat-{robot}-{scale}"
    captures = []
    async with feed(folder, robot, name) as (port, send):
        with QtProbe(exe, folder, name, port, robot, seat="infantry", timeout_ms=4000) as qt:
            await asyncio.to_thread(qt.wait, lambda row: row["subscriptionsReady"], "ready")
            for width, height in ((640, 480), (900, 600), (1076, 600), (1080, 600), (1280, 800),
                                  (round(1920 / scale), round(1080 / scale))):
                size = (round(width * scale), round(height * scale))
                await asyncio.to_thread(qt.perform, f"resize {width} {height}", bool, "resize")
                for wire, expected in CASES:
                    await send("RobotStaticStatus", IDENTITIES[robot])
                    await send("GameStatus", LARGE)
                    await send(TOPIC, wire)
                    status = 2 if wire == PROGRESS else 4294967295
                    await asyncio.to_thread(qt.wait, lambda r: (r["rune"] or {}).get("rune_status") == status, "sample")
                    await asyncio.to_thread(qt.perform, "show-rune", bool, "scroll")
                    row = await asyncio.to_thread(qt.perform, "grab-rune", lambda r: "runeLayout" in r, "capture")
                    layout = row["runeLayout"]
                    check(layout, scale, size, expected)
                    captures.append({"size": size, "image": f"{qt.output.name}.{row['commandSeq']}.png"})
    return captures


async def verify(exe, folder):
    # QT_SCALE_FACTOR multiplies the desktop scale. Measure it in the same
    # Qt window first, then check the effective scale of every captured image.
    with patch.dict(os.environ, QT_SCALE_FACTOR="1"):
        async with feed(folder, 3, "native") as (port, _):
            with QtProbe(exe, folder, "native", port, 3, seat="infantry", timeout_ms=4000) as qt:
                await asyncio.to_thread(qt.wait, lambda r: r["subscriptionsReady"], "ready")
                row = await asyncio.to_thread(qt.perform, "grab-rune", lambda r: "runeLayout" in r, "desktop scale")
                native = row["runeLayout"]["scale"]
    for robot in IDENTITIES:
        for scale in (1, 1.25, 1.5):
            with patch.dict(os.environ, QT_SCALE_FACTOR=str(scale / native)):
                captures = await exercise(exe, folder, robot, scale)
            dump(folder / f"{robot}-{scale}.json", captures)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-rune-layout-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"Rune layout evidence: {evidence}", flush=True)
    asyncio.run(verify(executable_for(args.configuration), evidence))
    print("PASS: two seats, three scales, six client sizes and two sets of values.")
