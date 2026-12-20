"""AT-020. Read the dynamic card in captured Qt windows at common desktop scales."""
import argparse
import asyncio
from datetime import datetime
from math import isclose

from check_fire_rate_reading import CASES, PREFIX, SUFFIX, STATIC, TOPIC, check_reading
from check_mqtt_receive import ROOT, QtProbe, require
from check_performance_panel import feed
from check_rune_receive import dump, executable_for
from panel_layout import inside, verify_scales


def check_card(layout, expected, scale, size):
    require(layout["saved"] and layout["size"] == list(size)
            and isclose(layout["scale"], scale, abs_tol=1e-5), f"wrong screenshot size or scale: {layout}")
    panel = layout["panel"]
    require(inside(panel, layout["viewport"]), f"dynamic card outside viewport: {layout}")
    labels = sorted(layout["labels"], key=lambda item: item["bounds"][1])
    require([item["id"] for item in labels] == ["", "healthValue", "dynamicSummary"]
            and labels[0]["text"] == "当前机器人血量 · 已收到" and labels[1]["text"] == "137"
            and labels[2]["text"] == expected, f"incorrect dynamic labels: {labels}")
    previous = panel[1]
    for item in labels:
        left, top, right, bottom = item["bounds"]
        require(inside(item["bounds"], panel) and not item["truncated"] and top >= previous
                and 0 < item["width"] <= right - left + .5 and 0 < item["height"] <= bottom - top + .5,
                f"clipped or overlapping label: {item}, {panel}")
        previous = bottom


async def exercise(exe, folder, robot, scale):
    name = f"seat-{robot}-{scale}"
    captures = []
    async with feed(folder, robot, name) as (port, send):
        with QtProbe(exe, folder, name, port, robot, seat="infantry", timeout_ms=4000) as qt:
            await asyncio.to_thread(qt.wait, lambda r: r["subscriptionsReady"], "ready")
            # Check both sides of the overview grid's one-to-two column transition.
            for width, height in ((640, 480), (900, 600), (944, 600), (960, 600), (1280, 800),
                                  (round(1920 / scale), round(1080 / scale))):
                size = (round(width * scale), round(height * scale))
                await asyncio.to_thread(qt.perform, f"resize {width} {height}", bool, "resize")
                # A resize command returns before the next frame. Wait for that frame
                # at the requested pixel size before starting the one-second sample clock.
                resized = await asyncio.to_thread(qt.perform, "grab-dynamic", lambda r: "dynamicLayout" in r,
                                                  "first frame after resize")
                require(resized["dynamicLayout"]["size"] == list(size), "Qt did not apply the requested size")
                for field, text in (CASES[0], CASES[5], CASES[7]):
                    await send(STATIC, f"20{robot:02x}2803")
                    await send(TOPIC, PREFIX + field + SUFFIX)
                    await asyncio.to_thread(qt.wait, lambda r: f"上次弹丸射速 {text}  ·" in r["qmlDynamic"],
                                            "fresh fire rate")
                    await asyncio.to_thread(qt.perform, "show-dynamic", bool, "scroll to dynamic card")
                    row = await asyncio.to_thread(qt.perform, "grab-dynamic", lambda r: "dynamicLayout" in r,
                                                  "capture dynamic card")
                    check_reading(row, field, text)
                    check_card(row["dynamicLayout"], row["qmlDynamic"], scale, size)
                    captures.append({"image": f"{qt.output.name}.{row['commandSeq']}.png",
                                     "size": size, "scale": scale, "text": text})
            await asyncio.to_thread(qt.stop)
    return captures


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Release", "Debug"), default="Release")
    config = parser.parse_args().configuration
    folder = ROOT / "logs" / datetime.now().strftime("check-fire-rate-layout-%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(f"Fire rate layout evidence: {folder}", flush=True)
    asyncio.run(verify_scales(executable_for(config), folder, "dynamic", feed, exercise))
    dump(folder / "summary.json", {"passed": True, "configuration": config, "seats": [3, 103],
                                   "scales": [1, 1.25, 1.5], "sizes": 6, "rates": 3})
    print("PASS: dynamic card, two infantry seats, three scales, six sizes and three fire rates.")
