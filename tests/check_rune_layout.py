"""AT-048/060. Inspect the actual workbench, its text bounds and captured pixels at three scales."""
import argparse
import asyncio
from datetime import datetime
from check_mqtt_receive import ROOT, QtProbe
from check_rune_panel import IDENTITIES, LARGE, feed
from check_rune_receive import executable_for
from panel_layout import capture, verify_scales
from rune_pending import PROGRESS, TOPIC

# Maximum uint32 in both fields, most negative finite float32.
LONG = "08ffffffff0f10ffffffff0f1dffff7fff"
CASES = ((LONG, ["未知（4294967295）", "4294967295 个 · 超出范围", "原值 -3.4028235e+38 · 待核对"]),
         (PROGRESS, ["正在激活 · 大机关", "4 个", "7.25 环"]))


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
                    texts = dict(zip(("runeFreshness", "runeStatus", "runeArms", "runeAverage"), ("已收到", *expected)))
                    captions = ["本方能量机关", "状态", "已激活灯臂", "平均环数"]
                    captures.append(await capture(qt, "rune", scale, size, texts, captions))
    return captures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-rune-layout-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"Rune layout evidence: {evidence}", flush=True)
    asyncio.run(verify_scales(executable_for(args.configuration), evidence, "rune", feed, exercise))
    print("PASS: two seats, three scales, six client sizes and two sets of values.")
