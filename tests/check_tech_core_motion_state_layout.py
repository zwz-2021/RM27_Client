"""AT-047/057/060. Inspect actual Qt text and geometry at three effective display scales."""
import argparse
import asyncio
from datetime import datetime

from check_mqtt_receive import ROOT, QtProbe
from check_rune_receive import executable_for
from check_tech_core_motion_state_panel import (
    CONDITIONS, FIELDS, FULL, FULL_WIRE, MAX, MAX_WIRE, OMITTED, STATIC, TOPIC, ZERO, feed,
)
from panel_layout import capture, verify_scales


CASES = ((FULL_WIRE, FULL), ("08001000180020002800300038004000", ZERO), ("", OMITTED), (MAX_WIRE, MAX))
CAPTIONS = ["科技核心运动状态", "最高可选难度", "核心位置", "能量单元放入", "能量单元平移", "能量单元旋转",
            "对方核心状态", "装配总剩余", "步骤间隔剩余"]


async def exercise(exe, folder, robot, scale):
    name = f"seat-{robot}-{scale}"
    captures = []
    sizes = ((640, 720), (720, 640), (900, 600), (1024, 720), (1280, 800),
             (round(1920 / scale), round(1080 / scale)))
    async with feed(folder, robot, name) as (port, send):
        with QtProbe(exe, folder, name, port, robot, seat="heavy", timeout_ms=4000) as qt:
            await asyncio.to_thread(qt.wait, lambda r: r["subscriptionsReady"] and r["techCoreVisible"], "core panel")
            for width, height in sizes:
                await asyncio.to_thread(qt.perform, f"resize {width} {height}", bool, "resize")
                size = (round(width * scale), round(height * scale))
                for wire, values in CASES:
                    await send(STATIC, f"20{robot:02x}2801")
                    await send(TOPIC, wire)
                    token = len(captures) + 1
                    await send("GameStatus", f"280430{token:02x}")
                    await asyncio.to_thread(qt.wait, lambda r: r["gameCountdown"] == str(token)
                                            and r["techCoreMotionState"] is not None
                                            and TOPIC not in r["staleTopics"], "fresh core sample")
                    fields = dict(zip(FIELDS, values, strict=True), Freshness="已收到", **CONDITIONS)
                    expected = {"techCore" + key: value for key, value in fields.items()}
                    captures.append(await capture(qt, "techCore", scale, size, expected, CAPTIONS))
    return captures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    directory = ROOT / "logs" / datetime.now().strftime("check-tech-core-motion-state-layout-%Y%m%d-%H%M%S-%f")
    directory.mkdir(parents=True)
    print(f"Tech core layout evidence: {directory}", flush=True)
    asyncio.run(verify_scales(executable_for(args.configuration), directory, "techCore", feed, exercise,
                              seat="heavy", robots=(1, 101)))
    print("PASS: both heavy seats, three scales, six sizes and four sets of conditional readings.")
