"""AT-011/014/050/060. Verify the complete receipt panel in the visible Qt viewport."""
import argparse
import asyncio
from datetime import datetime
from functools import partial

from check_mqtt_receive import ROOT, QtProbe
from check_rune_receive import executable_for
from check_sentry_ctrl_result_panel import EMPTY, NOTE, SUCCESS, TOPIC
from check_sentry_status_panel import feed
from check_sentry_status_receive import STATIC
from panel_layout import capture, verify_scales


result_feed = partial(feed, topic=TOPIC)
WIDE = (("0802", "2 · 未定义指令", "未提供 · 未知"),
        ("08061000", "6 · 确认花费金币复活", "0 · 成功"),
        SUCCESS,
        ("080c108001", "12 · 强化移动姿态", "128 · 失败"),
        ("08ffffffff0f10ffffffff0f", "4294967295 · 未知指令", "4294967295 · 失败"))


async def exercise(exe, folder, robot, scale):
    name = f"seat-{robot}-{scale}"
    captures = []
    sizes = ((640, 480), (720, 540), (900, 600), (1024, 720), (1280, 800),
             (round(1920 / scale), round(1080 / scale)))
    async with result_feed(folder, robot, name) as (port, send):
        with QtProbe(exe, folder, name, port, robot, seat="commander", timeout_ms=4000) as qt:
            await asyncio.to_thread(qt.wait, lambda r: r["subscriptionsReady"] and r["sentryResultVisible"], "ready")
            for turn, (width, height) in enumerate(sizes, 1):
                size = (round(width * scale), round(height * scale))
                await asyncio.to_thread(qt.perform, f"resize {width} {height}", bool, "resize")
                history = []
                for step, (reports, status) in enumerate((((), "未收到"), ((EMPTY,), "已收到"),
                                                          (WIDE, "已收到"), ((), "身份不符"))):
                    if status == "身份不符":
                        history.clear()
                        await send(STATIC, f"20{112 - robot:02x}2806")
                    else:
                        await send(STATIC, f"20{robot:02x}2806")
                    for wire, _, _ in reports:
                        await send(TOPIC, wire)
                    history.extend(reports)
                    clock = 4 * turn + step
                    await send("GameStatus", f"08011003280430{clock:02x}")
                    await asyncio.to_thread(qt.wait, lambda r: r["gameCountdown"] == str(clock)
                                            and r["sentryResultCount"] == len(history), "result count")
                    texts = {"sentryResultFreshness": status, "sentryResultCount": f"共 {len(history)} 份",
                             "sentryResultNote": NOTE}
                    captions = ["哨兵干预结果"]
                    if history:
                        captions.extend(["指令号与操作", "结果码与含义"])
                    for index, (_, command, code) in enumerate(reversed(history[-5:])):
                        texts[f"sentryResultCommand{index}"] = command
                        texts[f"sentryResultCode{index}"] = code
                    captures.append(await capture(qt, "sentryResult", scale, size, texts, captions))
    return captures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-sentry-ctrl-result-layout-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"Sentry result layout evidence: {evidence}", flush=True)
    asyncio.run(verify_scales(executable_for(args.configuration), evidence, "sentryResult", result_feed, exercise,
                              seat="commander", robots=(6, 106)))
    print("PASS: two commanders, three scales, six sizes and four receipt histories.")
