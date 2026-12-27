"""AT-011/014/049/060. Check commander readouts against actual Qt label and viewport bounds."""
import argparse
import asyncio
from datetime import datetime

from check_mqtt_receive import ROOT, QtProbe
from check_rune_receive import executable_for
from check_sentry_status_panel import feed
from check_sentry_status_receive import STATIC, TOPIC
from panel_layout import capture, verify_scales


CASES = (
    ("08ffffffff0f10011801", 4294967295, "未知值 4294967295", "是", "是"),
    ("080310001801", 3, "移动", "否", "是"),
    ("", None, "未提供", "未提供", "未提供"),
    ("08001800", 0, "未知值 0", "未提供", "否"),
)


async def exercise(exe, folder, robot, scale):
    name = f"seat-{robot}-{scale}"
    captures = []
    async with feed(folder, robot, name) as (port, send):
        with QtProbe(exe, folder, name, port, robot, seat="commander", timeout_ms=4000) as qt:
            await asyncio.to_thread(qt.wait, lambda r: r["subscriptionsReady"] and r["sentryVisible"], "ready")
            for width, height in ((640, 480), (720, 540), (900, 600), (1024, 720), (1280, 800),
                                  (round(1920 / scale), round(1080 / scale))):
                size = (round(width * scale), round(height * scale))
                await asyncio.to_thread(qt.perform, f"resize {width} {height}", bool, "resize")
                for wire, code, posture, weakened, powered in CASES:
                    await send(STATIC, f"20{robot:02x}2806")
                    await send(TOPIC, wire)
                    await asyncio.to_thread(qt.wait, lambda r: r["sentryStatus"] is not None
                                            and r["sentryStatus"].get("posture_id") == code, "sentry report")
                    texts = {"sentryFreshness": "已收到", "sentryPosture": posture,
                             "sentryWeakened": weakened, "sentryPowered": powered,
                             "sentrySelectionWindow": "哨兵控制方式选择 · 时段未知"}
                    captures.append(await capture(qt, "sentry", scale, size, texts, ["哨兵姿态", "当前姿态", "弱化", "强化"]))
    return captures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-sentry-status-layout-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"Sentry layout evidence: {evidence}", flush=True)
    asyncio.run(verify_scales(executable_for(args.configuration), evidence, "sentry", feed, exercise,
                              seat="commander", robots=(6, 106)))
    print("PASS: two commanders, three scales, six sizes and four sets of values.")
