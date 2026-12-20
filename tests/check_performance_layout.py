"""AT-029/060. Inspect infantry performance labels in real Qt window captures."""
import argparse
import asyncio
from datetime import datetime

from check_mqtt_receive import ROOT, QtProbe
from check_performance_panel import feed
from check_performance_receive import TOPIC
from check_rune_receive import executable_for
from panel_layout import capture, verify_scales


CASES = (
    ("08ffffffff0f10ffffffff0f", 4294967295, "未知值 4294967295", "未知值 4294967295"),
    ("080110021800", 1, "功率优先", "冷却优先"),
    ("1000", None, "未知值 0", "未提供"),
)


async def exercise(exe, folder, robot, scale):
    name = f"seat-{robot}-{scale}"
    captures = []
    async with feed(folder, robot, name) as (port, send):
        with QtProbe(exe, folder, name, port, robot, seat="infantry", timeout_ms=4000) as qt:
            await asyncio.to_thread(qt.wait, lambda row: row["subscriptionsReady"], "ready")
            for width, height in ((640, 480), (696, 600), (716, 600), (900, 600), (1280, 800),
                                  (round(1920 / scale), round(1080 / scale))):
                size = (round(width * scale), round(height * scale))
                await asyncio.to_thread(qt.perform, f"resize {width} {height}", bool, "resize")
                for wire, shooter_code, chassis, shooter in CASES:
                    await send("RobotStaticStatus", f"20{robot:02x}280330023801")
                    await send(TOPIC, wire)
                    await asyncio.to_thread(qt.wait, lambda r: r["performanceSelection"] is not None
                                            and r["performanceSelection"].get("shooter") == shooter_code, "selection")
                    texts = {"performanceFreshness": "已收到", "performanceChassis": chassis,
                             "performanceShooter": shooter}
                    captions = ["性能选择同步", "底盘性能", "发射性能"]
                    captures.append(await capture(qt, "performance", scale, size, texts, captions))
    return captures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-performance-layout-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"Performance layout evidence: {evidence}", flush=True)
    asyncio.run(verify_scales(executable_for(args.configuration), evidence, "performance", feed, exercise))
    print("PASS: two seats, three scales, six sizes and three pairs of performance values.")
