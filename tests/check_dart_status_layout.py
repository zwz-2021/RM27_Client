"""AT-011/014/016/051/060. Measure dart reports and rule-based grants in the commander window."""
import argparse
import asyncio
from datetime import datetime
from functools import partial

from check_dart_status_receive import TOPIC, UNKNOWN
from check_mqtt_receive import ROOT, QtProbe
from check_rune_receive import executable_for
from check_sentry_status_panel import feed
from check_sentry_status_receive import STATIC
from panel_layout import capture, verify_scales


dart_feed = partial(feed, topic=TOPIC)
CASES = (
    ("08ffffffff0f10ffffffff0f", UNKNOWN, "未知值 4294967295", "未知值 4294967295", "", "累计产生未知"),
    ("08041001", {"target_id": 4, "open": 1}, "基地随机移动目标", "开启中", "3800", "累计产生 0 次"),
    ("", {}, "未提供", "未提供", "381e", "累计产生 1 次"),
    ("08001000", {"target_id": 0, "open": 0}, "未知值 0", "关闭", "38f001", "累计产生 2 次"),
)


async def exercise(exe, folder, robot, scale):
    name = f"seat-{robot}-{scale}"
    captures = []
    sizes = ((640, 480), (720, 540), (900, 600), (1024, 720), (1280, 800),
             (round(1920 / scale), round(1080 / scale)))
    async with dart_feed(folder, robot, name) as (port, send):
        with QtProbe(exe, folder, name, port, robot, seat="commander", timeout_ms=4000) as qt:
            await asyncio.to_thread(qt.wait, lambda r: r["subscriptionsReady"] and r["dartVisible"], "ready")
            for width, height in sizes:
                size = (round(width * scale), round(height * scale))
                await asyncio.to_thread(qt.perform, f"resize {width} {height}", bool, "resize")
                for wire, expected, target, gate, elapsed, grants in CASES:
                    await send(STATIC, f"20{robot:02x}2806")
                    await send(TOPIC, wire)
                    # Distinguish each new GameStatus from the previous capture.
                    token = len(captures) + 1
                    await send("GameStatus", f"280430{token:02x}{elapsed}")
                    await asyncio.to_thread(qt.wait, lambda r: r["dartStatus"] == expected
                                            and r["gameCountdown"] == str(token)
                                            and TOPIC not in r["staleTopics"], "dart report and clock")
                    texts = {"dartFreshness": "已收到", "dartTarget": target, "dartGate": gate,
                             "dartGenerated": grants, "dartRemaining": "实际剩余未知"}
                    captions = ["飞镖状态", "当前目标", "闸门状态", "开闸机会"]
                    captures.append(await capture(qt, "dart", scale, size, texts, captions))
    return captures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-dart-status-layout-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"Dart layout evidence: {evidence}", flush=True)
    asyncio.run(verify_scales(executable_for(args.configuration), evidence, "dart", dart_feed, exercise,
                              seat="commander", robots=(6, 106)))
    print("PASS: two commanders, three scales, six sizes and four target/gate/clock combinations.")
