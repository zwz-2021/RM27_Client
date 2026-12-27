"""AT-018/025/046/047/057/060. Inspect actual Qt text and geometry at three effective display scales."""
import argparse
import asyncio
from datetime import datetime

from check_mqtt_receive import ROOT, QtProbe
from check_rune_receive import executable_for
from check_tech_core_motion_state_panel import (
    CONDITIONS, FIELDS, FULL, FULL_WIRE, LOGISTICS, MAX, MAX_WIRE, OMITTED, PRIOR_ALL, PRIOR_ONE,
    PRIOR_TWO, PRIOR_UNKNOWN, STATIC, TOPIC, ZERO, feed,
)
from panel_layout import capture, verify_scales


# Combine independent core, clock, logistics and Event 14/15 notifications (§2.2.7).
CASES = (
    (FULL_WIRE, FULL, "383b", "1 级", "1802", PRIOR_TWO, "未完成", "080f120137", "完成装配但结算时未检测到有能量单元"),
    ("08001000180020002800300038004000", ZERO, "38b401", "4 级", "1801", PRIOR_ONE, "未完成", "080f120130", "成功"),
    ("", OMITTED, "3878", "3 级", "1803", PRIOR_ALL, "未完成", "080f120135", "四级难度未满足完成协作时限"),
    ("", OMITTED, "3878", "3 级", "1804", PRIOR_ALL, "已完成", "080f120138", "缓冲期到期，装配流程强制结束"),
    (MAX_WIRE, MAX, "", "—", "1800", PRIOR_UNKNOWN, "未知", "080f120134", "重装战亡"),
)
# Ordered like CASES. Restrictions are independent of the eight core fields.
LIMITS = (
    ("已满足", "时间未到", "时间未到", "时间未到、上一级未完成"),
    ("已满足", "已满足", "上一级未完成", "上一级未完成"),
    ("已满足", "已满足", "已满足", "时间未到"),
    ("已满足", "已满足", "已满足", "时间未到、本局已完成，不能重复"),
    ("时间未知",) + ("时间未知、成功记录未知",) * 3,
)
CHANGES = (
    "不得超过 4 级。能量单元已放入，已选难度不得更改。",
    "可选上限未知。尚未放入，仍需核对其他条件。",
) + ("可选上限未知。放入状态未知，无法确认能否改档。",) * 3
CAPTIONS = ["科技核心运动状态", "最高可选难度", "核心位置", "能量单元放入", "能量单元平移", "能量单元旋转",
            "装配难度上限（仅按比赛用时）", "本局四级装配（仅限完成一次）", "上一级成功条件", "时间、前置与限次", "本局最近一次装配结果",
            "本局进入强制退出缓冲期通知", "对方核心状态", "装配总剩余", "步骤间隔剩余"]


async def publish_clock(send, wire):
    # Resizing a native window may delay a sample for longer than its one-second lifetime.
    while True:
        await send("GameStatus", wire)
        await asyncio.sleep(.2)


async def exercise(exe, folder, robot, scale):
    name = f"seat-{robot}-{scale}"
    captures = []
    sizes = ((640, 720), (720, 640), (900, 600), (1024, 720), (1280, 800),
             (round(1920 / scale), round(1080 / scale)))
    async with feed(folder, robot, name) as (port, send):
        with QtProbe(exe, folder, name, port, robot, seat="heavy", timeout_ms=4000) as qt:
            await asyncio.to_thread(qt.wait, lambda r: r["subscriptionsReady"] and r["techCoreVisible"], "core panel")
            entry = "未收到"
            for width, height in sizes:
                await asyncio.to_thread(qt.perform, f"resize {width} {height}", bool, "resize")
                size = (round(width * scale), round(height * scale))
                for case, limits, change in zip(CASES, LIMITS, CHANGES, strict=True):
                    wire, values, elapsed, limit, logistics, prerequisites, completion, event, result = case
                    await send(STATIC, f"20{robot:02x}2801")
                    await send(TOPIC, wire)
                    await send(LOGISTICS, logistics)
                    await send("Event", event)
                    # Exercise both receipt states without using an assembly outcome as a trigger.
                    if entry == "未收到" and len(captures) == 4:
                        await send("Event", "080e")
                        entry = "已收到"
                    token = len(captures) + 1
                    fields = dict(zip(FIELDS, values, strict=True), Freshness="已收到", TimeLimit=limit,
                                  LevelFourCompletion=completion, AssemblyResult=result, BufferEntry=entry, **CONDITIONS)
                    expected = {"techCore" + key: value for key, value in fields.items()}
                    expected["techCoreChangeLimits"] = f"改档限制 · {change}"
                    for level, state in enumerate(prerequisites, 1):
                        expected[f"techCorePrerequisite{level}"] = f"{level} 级 · {state}"
                        expected[f"techCoreLimits{level}"] = f"{level} 级 · {limits[level - 1]}"
                    async with asyncio.TaskGroup() as group:
                        clock = group.create_task(publish_clock(send, f"280430{token:02x}{elapsed}"))
                        try:
                            await asyncio.to_thread(qt.wait, lambda r: r["gameCountdown"] == str(token)
                                                    and r["techCoreMotionState"] is not None
                                                    and LOGISTICS in r["topics"]
                                                    and not {STATIC, TOPIC, LOGISTICS, "GameStatus"}.intersection(r["staleTopics"]),
                                                    "fresh identity, core, logistics and clock")
                            captures.append(await capture(qt, "techCore", scale, size, expected, CAPTIONS))
                        finally:
                            clock.cancel()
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
    print("PASS: both heavy seats, three scales, six sizes and five sets of conditional readings.")
