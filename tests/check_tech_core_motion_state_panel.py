"""AT-008/011/013/014/015/016/018/046/047/057/060. Core readings in the normal red and blue heavy windows."""
import argparse
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from functools import partial
import json
import re
import uuid

from amqtt.broker import Broker

from check_mqtt_receive import HEAVY_TOPICS, require
from check_rune_receive import dump
from check_sentry_status_receive import SentryLog, check_packets
from check_udp_receive import exclusive_udp, open_window
from simulator_publications import run_publication_check
from static_limits import check_closed
from tech_core_motion_state_pending import FULL_WIRE, STATIC, TOPIC


# Communication §2.2.22 in wire order. P-004 specifies seconds for both durations.
FIELDS = ("Difficulty", "Position", "Putin", "Move", "Rotate", "Enemy", "Total", "Step")
CONDITIONS = {
    "BufferRule": "已收到不代表仍在缓冲期。",
    "TimeRule": "升到下一级须先完成上一级。时间上限和完成记录不代表可选难度或操作许可。",
    "Conditions": "以下三项的适用性待核实",
    "EnemyRule": "仅己方四级装配可用时有效",
    "TotalRule": "仅己方正在四级装配时有效",
    "StepRule": "仅己方正在四级装配或处于战亡临时激活缓冲期时有效",
}
EMPTY = ("—",) * 8
OMITTED = ("未提供",) * 8
FULL = ("4 级", "3 · 已到达对应位姿", "1 · 已放入", "0 · 未平移", "1 · 已旋转",
        "2 · 正在装配四级", "45 秒", "15 秒")
ZERO = ("未知值 0", "未知值 0", "0 · 未放入", "0 · 未平移", "0 · 未旋转", "0 · 当前未在装配", "0 秒", "0 秒")
MAX = ("未知值 4294967295",) * 6 + ("4294967295 秒",) * 2
MAX_WIRE = ("08ffffffff0f10ffffffff0f18ffffffff0f20ffffffff0f"
            "28ffffffff0f30ffffffff0f38ffffffff0f40ffffffff0f")
BAD = "0801100138004080808080104000"  # Overflow in field 8 followed by a legal zero.
EVENTS = (("Event", "080e"), ("Event", "080f120138"))  # Buffer entry, then assembly result 8.

# Rule §5.4.3. Order is target level 1 through 4, not the level currently reported.
LOGISTICS = "GlobalLogisticsStatus"
BAD_LOGISTICS = "1a001804"  # Wrong wire type for §2.2.5 field 3, then a legal 4.
PRIOR_HIDDEN = ("—",) * 4
PRIOR_UNKNOWN = ("无前置", "未知", "未知", "未知")
PRIOR_ONE = ("无前置", "已满足", "未达到", "未达到")
PRIOR_TWO = ("无前置", "已满足", "已满足", "未达到")
PRIOR_ALL = ("无前置", "已满足", "已满足", "已满足")


@asynccontextmanager
async def feed(folder, robot, name, port=0):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": f"127.0.0.1:{port}"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{SentryLog.__module__}.SentryLog": {}}})
    rows = broker.plugins_manager.get_plugin("SentryLog").packets
    sent = {TOPIC: [], LOGISTICS: []}

    async def send(topic, wire):
        payload = bytes.fromhex(wire)
        await broker.internal_message_broadcast(topic, payload, qos=0)
        if topic in sent:
            sent[topic].append((payload.hex(), 0))

    await broker.start()
    try:
        yield broker._servers["default"].instance.sockets[0].getsockname()[1], send
    finally:
        await broker.shutdown()
        dump(folder / f"{name}-packets.json", rows)
    checks = check_packets(rows, robot, HEAVY_TOPICS, [sent[TOPIC]], topic=TOPIC)
    check_packets(rows, robot, HEAVY_TOPICS, [sent[LOGISTICS]], topic=LOGISTICS)
    dump(folder / f"{name}-checks.json", checks)


async def panel(window, label, values=EMPTY, freshness="未收到", *, connection="订阅就绪", time_limit=None,
                prerequisites=None, completion=None, **other):
    receipt = "未收到" if freshness in ("缺少编号", "身份不符", "身份已过期") else freshness
    text = dict(zip(FIELDS, values, strict=True), Freshness=freshness, **CONDITIONS)
    if completion is not None:
        text["LevelFourCompletion"] = completion
    if prerequisites is not None:
        for level, state in zip(range(1, 5), prerequisites, strict=True):
            text[f"Prerequisite{level}"] = f"{level} 级 · {state}"
    expected = {"techCore" + key: "^" + re.escape(value) + "$" for key, value in text.items()}
    expected["techCoreTimeLimit"] = r"^(?:—|[1-4] 级)$" if time_limit is None else "^" + re.escape(time_limit) + "$"
    return await window.observe(label, snapshot_action="techCoreSnapshot", connectionValue=f"^{connection}$",
                                seatLabel="^本地席位 · 重装（只读）$", TechCoreMotionStateSyncStatus=f"^{receipt}$",
                                **expected, **other)


@asynccontextmanager
async def live(window, robot, send):
    # Refresh identity, core and logistics independently at 1 Hz while UI Automation reads the window.
    changes = asyncio.Queue()
    countdown = 120
    loop = asyncio.get_running_loop()
    last_logistics = None

    async def transmit():
        nonlocal last_logistics
        step = await changes.get()
        while step is not None:
            periodic, once, clock, submitted = step
            for topic, wire in periodic + once:
                if topic == LOGISTICS:
                    last_logistics = loop.time()
                await send(topic, wire)
            for _ in range(5):
                if clock is not None:
                    await send("GameStatus", clock)
                submitted.set()
                await asyncio.sleep(.2)
            step = (periodic, (), clock, submitted) if changes.empty() else changes.get_nowait()

    async def observe(label, wire=None, values=EMPTY, *, owner=robot, role=1, current_round=1,
                      freshness=None, once=(), elapsed="38c801", time_limit="4 级", paused=False,
                      logistics=None, prerequisites=PRIOR_UNKNOWN, completion="未知", before_expiry=False, **other):
        nonlocal countdown
        countdown -= 1
        periodic = []
        if owner is not None:
            identity = "" if owner == "missing" else f"20{owner:02x}"
            periodic.append((STATIC, identity + f"28{role:02x}"))
        if wire is not None:
            periodic.append((TOPIC, wire))
        if logistics is not None:
            periodic.append((LOGISTICS, logistics))
        # A new clock after the inputs excludes snapshots taken before a rejected report arrived.
        # A missing field sends a new packet. None stops the clock but preserves other periodic feeds.
        clock = None if elapsed is None else f"08{current_round:02x}1003280430{countdown:02x}{elapsed}40{int(paused):02x}"
        summary = (rf"(?s)^局号 {current_round} / 3\s.*剩余 {countdown} 秒.*暂停 {'是' if paused else '否'}"
                   if clock is not None else "^数据已过期")
        submitted = asyncio.Event()
        changes.put_nowait((tuple(periodic), once, clock, submitted))
        await asyncio.wait_for(submitted.wait(), 5)
        view = await panel(window, label, values, freshness or ("未收到" if values == EMPTY else "已收到"),
                           identityValue=f"^ID {robot} · 重装$" if owner == robot else "^—$",
                           prerequisites=prerequisites if owner == robot else PRIOR_HIDDEN,
                           completion=completion if owner == robot else "—",
                           gameSummary=summary, time_limit=time_limit if owner == robot else "—", **other)
        if before_expiry:
            # A slow UI poll must not mistake natural expiry for a round reset.
            require(last_logistics is not None and loop.time() - last_logistics < 3,
                    f"{label}: could not confirm clearing before logistics expired")
        return view

    async with asyncio.TaskGroup() as group:
        group.create_task(transmit())
        try:
            yield observe
        finally:
            changes.put_nowait(None)


async def exercise(window, robot, send):
    await panel(window, "subscribed without identity", time_limit="—", prerequisites=PRIOR_HIDDEN, completion="—",
                identityValue="^—$")
    await send(TOPIC, FULL_WIRE)
    await send(LOGISTICS, "1803")
    async with live(window, robot, send) as observe:
        await observe("identity cannot revive an earlier report")
        await observe("all eight fields", FULL_WIRE, FULL, EventStatus="^未收到$",
                      heavyControlLabel="第 1 局比赛中.*发送未开放", actionFeedbackLabel="^$")
        await window.action("captureHeavy")
        require((window.evidence / "heavy.png").stat().st_size > 0, "missing heavy window capture")
        await window.action("competitionActionButton")
        await panel(window, "read-only button", FULL, "已收到", time_limit="4 级",
                    prerequisites=PRIOR_UNKNOWN, completion="未知", actionFeedbackLabel="重装席.*尚未开放")
        # Table 5-11. The same core report still says 4, even as the time condition retreats.
        await observe("pause at minute three", FULL_WIRE, FULL, elapsed="38b401", paused=True)
        await observe("paused correction to 59 seconds", FULL_WIRE, FULL, elapsed="383b", time_limit="1 级", paused=True)
        await observe("minute one", FULL_WIRE, FULL, elapsed="383c", time_limit="2 级")
        await observe("missing elapsed despite countdown", FULL_WIRE, FULL, elapsed="", time_limit="—")
        await observe("minute two", FULL_WIRE, FULL, elapsed="3878", time_limit="3 级",
                      logistics="1801", prerequisites=PRIOR_ONE, completion="未完成")
        await observe("clock alone falls silent", FULL_WIRE, FULL, elapsed=None, time_limit="—",
                      logistics="1801", prerequisites=PRIOR_ONE, completion="未完成")
        await observe("clock restored", FULL_WIRE, FULL,
                      logistics="1801", prerequisites=PRIOR_ONE, completion="未完成")
        await observe("no local countdown or applicability from logistics and events", values=FULL,
                      logistics="1802", prerequisites=PRIOR_TWO, completion="未完成", once=EVENTS, EventStatus="^已收到$")
        await observe("ID takes precedence over conflicting type", "08011001180020012800300138004000",
                      ("1 级", "1 · 初始位置", "0 · 未放入", "1 · 已平移", "0 · 未旋转",
                       "1 · 正在装配非四级", "0 秒", "0 秒"), role=3,
                      logistics="1803", prerequisites=PRIOR_ALL, completion="未完成")
        # Table 5-12. Change only the completion record. The clock stays at level 4, the core at 2.
        partial_core = ("2 级", "2 · 运动中") + OMITTED[2:]
        for label, packet, record in (("motion replaces earlier fields", "1803", "未完成"),
                                      ("level four completed", "1804", "已完成"),
                                      ("level four corrected to three", "1803", "未完成")):
            await observe(label, "08021002", partial_core, logistics=packet, prerequisites=PRIOR_ALL,
                          completion=record)
        await observe("only total time", "3800", OMITTED[:6] + ("0 秒", "未提供"),
                      logistics="1801", prerequisites=PRIOR_ONE, completion="未完成")
        await observe("only step time", "4000", OMITTED[:7] + ("0 秒",), logistics="1800")
        await observe("zero in every field", "08001000180020002800300038004000", ZERO,
                      logistics="1802", prerequisites=PRIOR_TWO, completion="未完成")
        await observe("maximum unsigned readings", MAX_WIRE, MAX, logistics="18ffffffff0f")
        await observe("level 260 is not level four", FULL_WIRE, FULL, logistics="188402")
        await observe("empty report", "", OMITTED, logistics="1804", prerequisites=PRIOR_ALL, completion="已完成")
        await observe("repeated difficulty and unknown field", "080408034801", ("3 级",) + OMITTED[1:],
                      logistics="0801")  # Current coins, no tech level.
        await observe("level two before malformed logistics", FULL_WIRE, FULL,
                      logistics="1802", prerequisites=PRIOR_TWO, completion="未完成")
        await observe("reject entire malformed logistics", FULL_WIRE, FULL, logistics=BAD_LOGISTICS,
                      prerequisites=PRIOR_TWO, completion="未完成", diagnosticLabel=LOGISTICS + ".*坏包")
        await observe("malformed logistics cannot renew prior success", FULL_WIRE, FULL, logistics=BAD_LOGISTICS)
        await observe("new success after malformed logistics", FULL_WIRE, FULL,
                      logistics="1804", prerequisites=PRIOR_ALL, completion="已完成")
        await observe("logistics alone falls silent", FULL_WIRE, FULL)
        await observe("fresh before malformed reports", FULL_WIRE, FULL)
        await observe("reject entire malformed report", BAD, FULL, diagnosticLabel=TOPIC + ".*坏包")
        await observe("bad reports cannot renew readings", BAD, freshness="已过期")
        await observe("recovery after malformed reports", FULL_WIRE, FULL,
                      logistics="1804", prerequisites=PRIOR_ALL, completion="已完成")
        await observe("core alone falls silent", freshness="已过期", EventStatus="^已收到$",
                      logistics="1804", prerequisites=PRIOR_ALL, completion="已完成")
        await observe("recovery after silence", "3800", OMITTED[:6] + ("0 秒", "未提供"),
                      logistics="1802", prerequisites=PRIOR_TWO, completion="未完成")
        await observe("type without ID", FULL_WIRE, owner="missing", freshness="缺少编号", logistics="1803")
        await observe("fresh identity alone cannot restore readings")
        await observe("fresh before wrong team", FULL_WIRE, FULL,
                      logistics="1804", prerequisites=PRIOR_ALL, completion="已完成")
        await observe("other team's ID", MAX_WIRE, owner=102 - robot, freshness="身份不符", logistics="1801")
        await observe("matching identity after wrong team")
        await observe("rebind before identity loss", FULL_WIRE, FULL,
                      logistics="1804", prerequisites=PRIOR_ALL, completion="已完成")
        await observe("identity expires despite reports", FULL_WIRE, owner=None, freshness="身份已过期")
        await observe("identity renewal cannot revive expired data")
        await observe("fresh before round change", FULL_WIRE, FULL,
                      logistics="1804", prerequisites=PRIOR_ALL, completion="已完成")
        await observe("new round clears core and resets time", current_round=2, elapsed="3800",
                      time_limit="1 级", before_expiry=True)
        await observe("logistics without core in new round", current_round=2,
                      logistics="1804", prerequisites=PRIOR_ALL, completion="已完成")
        await observe("rollback clears logistics", before_expiry=True)
        await observe("return to next round", current_round=2)
        await observe("fresh before disconnect", MAX_WIRE, MAX, current_round=2,
                      logistics="1804", prerequisites=PRIOR_ALL, completion="已完成")


async def recovery(window, robot, resumed):
    async with live(window, robot, resumed) as observe:
        await observe("identity after reconnect", current_round=2)
        await observe("fresh independent replacement", FULL_WIRE, FULL, current_round=2,
                      logistics="1804", prerequisites=PRIOR_ALL, completion="已完成", actionFeedbackLabel="^$")
        await window.action("actionShortcut")
        await panel(window, "F6 remains read-only", FULL, "已收到", time_limit="4 级",
                    prerequisites=PRIOR_ALL, completion="已完成", actionFeedbackLabel="重装席.*尚未开放")


async def check_seat(configuration, folder, robot, *, exercise=exercise, recovery=recovery, hidden=panel):
    folder.mkdir()
    config = folder / "heavy.json"
    title = "RM27 tech core " + uuid.uuid4().hex
    async with AsyncExitStack() as initial:
        reservation = initial.enter_context(exclusive_udp(0))
        udp = reservation.getsockname()[1]
        port, send = await initial.enter_async_context(feed(folder, robot, "initial"))
        dump(config, {"mode": "simulation", "seat": "heavy", "window": {"title": title},
                      "mqtt": {"host": "127.0.0.1", "port": port, "robotId": robot},
                      "video": {"bindAddress": "127.0.0.1", "port": udp}})
        original = config.read_bytes()
        async with open_window(config, title, configuration) as window:
            await exercise(window, robot, send)
            await initial.aclose()
            await hidden(window, "disconnect clears readings", connection="等待重连", time_limit="—",
                         prerequisites=PRIOR_HIDDEN, completion="—")
            async with feed(folder, robot, "recovery", port) as (_, resumed):
                await hidden(window, "resubscription cannot restore readings", time_limit="—",
                             prerequisites=PRIOR_HIDDEN, completion="—", actionFeedbackLabel="^$")
                await recovery(window, robot, resumed)
                await window.action("stopButton")
                await hidden(window, "stop clears readings", connection="已停止", time_limit="—",
                             prerequisites=PRIOR_HIDDEN, completion="—")
    require(config.read_bytes() == original, "read-only heavy configuration changed")
    check_closed(port)
    closed = json.loads((folder / "closed.json").read_text(encoding="utf-8"))
    checks = [json.loads((folder / f"{name}-checks.json").read_text(encoding="utf-8"))
              for name in ("initial", "recovery")]
    return {"closedProductPid": closed["productPid"], "releasedMqttPort": port,
            "observations": len((folder / "window.jsonl").read_text(encoding="utf-8").splitlines()),
            "delivered": sum(item["delivered"] for item in checks), "clientBusinessPublishes": 0}


async def verify(folder, *, configuration):
    seats = {}
    for robot in (1, 101):
        path = folder / str(robot)
        seats[str(robot)] = await check_seat(configuration, path, robot)
        packets = json.loads((path / "initial-packets.json").read_text(encoding="utf-8"))
        delivered = [r for r in packets if r["kind"] == "broker-publish"]
        require([r["hex"] for r in delivered if r["topic"] == "Event"] == [wire for _, wire in EVENTS],
                "missing or duplicated heavy events")
        require(sum(r["topic"] == TOPIC and r["hex"] == BAD for r in delivered) >= 2,
                "malformed reports did not continue through expiry")
        require(sum(r["topic"] == LOGISTICS and r["hex"] == BAD_LOGISTICS for r in delivered) >= 2,
                "malformed logistics did not continue through expiry")
    return {"passed": True, "configuration": configuration, "seats": seats, "clientBusinessPublishes": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    run_publication_check("AT-008/011/013/014/015/016/018/046/047/057/060", "tech-core-motion-state-panel",
                          partial(verify, **vars(parser.parse_args())))
