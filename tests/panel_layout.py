"""AT-029/048/049/060. Measure text and actual captures on the Qt workbench."""
import asyncio
from itertools import combinations
from math import isclose
import os
from unittest.mock import patch

from check_mqtt_receive import QtProbe, require
from check_rune_receive import dump


def inside(child, parent):
    return child[0] >= parent[0] and child[1] >= parent[1] and child[2] <= parent[2] and child[3] <= parent[3]


def check_panel_capture(shape, name, robot, current, expected, *, panel, surface, seat="步兵"):
    """Check the same live readout before and during a whole-window screenshot."""
    def edges(rect):
        x, y, width, height = rect
        require(width > 0 and height > 0, f"{name}: empty readout rectangle {rect}")
        return x, y, x + width, y + height

    bounds = shape["bounds"]
    page, card = edges(bounds["overviewPage"]), edges(bounds[panel])
    require(shape["identity"] == f"ID {robot} · {seat}" and shape["round"] == f"局号 {current} / 3",
            f"{name}: wrong seat or round at capture: {shape}")
    require(shape["text"] == expected, f"{name}: readout changed before capture: {shape}, expected {expected}")
    require(inside(page, (0, 0, shape["width"], shape["height"])) and inside(card, page)
            and all(inside(edges(bounds[key]), card) for key in expected)
            and shape["viewport"] == bounds[surface], f"{name}: clipped {panel} readout: {shape}")


def check_layout(layout, scale, size, expected, captions):
    require(layout["saved"] and isclose(layout["scale"], scale, abs_tol=1e-5) and layout["size"] == list(size),
            f"wrong scale or capture size: {layout}")
    panel = layout["panel"]
    require(inside(panel, layout["viewport"]), f"panel clipped: {layout}")
    require(inside(panel, (0, 0, size[0] / scale, size[1] / scale)), f"panel outside window: {layout}")
    labels = layout["labels"]
    texts = {label["id"]: label["text"] for label in labels if label["id"]}
    require(texts == expected and len(labels) == len(expected) + len(captions), f"unexpected readouts: {labels}")
    require(sorted(label["text"] for label in labels if not label["id"]) == sorted(captions),
            f"missing captions: {labels}")
    for label in labels:
        x, y, right, bottom = label["bounds"]
        require(inside(label["bounds"], panel) and not label["truncated"] and label["lines"] == 1
                and 0 < label["width"] <= right - x + .5 and 0 < label["height"] <= bottom - y + .5,
                f"text clipped or missing: {label}, panel {panel}")
    for a, b in combinations(labels, 2):
        x, y, r, d = a["bounds"]
        left, top, right, bottom = b["bounds"]
        require(x >= right or y >= bottom or r <= left or d <= top, f"overlap: {a} and {b}")


async def capture(qt, panel, scale, size, expected, captions):
    key = panel + "Layout"
    await asyncio.to_thread(qt.perform, "show-" + panel, bool, "scroll")
    row = await asyncio.to_thread(qt.perform, "grab-" + panel, lambda r: key in r, "capture")
    check_layout(row[key], scale, size, expected, captions)
    return {"size": size, "image": f"{qt.output.name}.{row['commandSeq']}.png"}


async def verify_scales(exe, folder, panel, feed, exercise, *, seat="infantry", robots=(3, 103)):
    # QT_SCALE_FACTOR multiplies the desktop scale. Measure it in the same
    # Qt window first, then check the effective scale of every captured image.
    key = panel + "Layout"
    with patch.dict(os.environ, QT_SCALE_FACTOR="1"):
        async with feed(folder, robots[0], "native") as (port, _):
            with QtProbe(exe, folder, "native", port, robots[0], seat=seat, timeout_ms=4000) as qt:
                await asyncio.to_thread(qt.wait, lambda r: r["subscriptionsReady"], "ready")
                row = await asyncio.to_thread(qt.perform, "grab-" + panel, lambda r: key in r, "desktop scale")
                native = row[key]["scale"]
    for robot in robots:
        for scale in (1, 1.25, 1.5):
            with patch.dict(os.environ, QT_SCALE_FACTOR=str(scale / native)):
                captures = await exercise(exe, folder, robot, scale)
            dump(folder / f"{robot}-{scale}.json", captures)
