"""AT-008/011/014/015/016/051/057/060. Read-only dart status in both commander windows."""
import argparse
import asyncio
from contextlib import asynccontextmanager
from functools import partial
import json

from check_dart_status_receive import RESULT, TOPIC
from check_mqtt_receive import require
from check_sentry_status_panel import check_seat
from check_sentry_status_receive import FULL, STATIC, TOPIC as POSTURE
from simulator_publications import run_publication_check


EMPTY = ("—", "—")
CLOSED = ("前哨站", "关闭")
OPEN = ("基地末端移动目标", "已开启")
BAD = "080510"  # A different target followed by a truncated gate value.
HIT, GATE = "08091203312c35", "080a"
SENTRY = dict(sentryFreshness="^已收到$", sentryPosture="^移动$",
              SentryStatusSyncStatus="^已收到$", SentryCtrlResultStatus="^已收到$")

# Rules §5.7.3 and §6.6. Each fixture supplies GameStatus field 5, fields 7/8
# and the expected cumulative count. Field 6 is an independent progress marker.
MATCH = ("2804", "38c801", 1)  # 200 seconds
CLOCK_CASES = (
    ("first grant at 30", "2804", "381e", 1),
    ("still one at 31", "2804", "381f", 1),
    ("paused at 239", "2804", "38ef014001", 1),
    ("corrected to 240 while paused", "2804", "38f0014001", 2),
    ("resumed at 241", "2804", "38f1014000", 2),
    ("referee rewinds to 29", "2804", "381d", 0),
    ("last match second", "2804", "38a303", 2),
    ("elapsed 420 is out of range", "2804", "38a403", None),
    ("negative elapsed", "2804", "38ffffffffffffffffff01", None),
    ("missing elapsed", "2804", "", None),
    ("missing stage", "", "38f001", None),
    ("settlement", "2805", "38f001", None),
)


def grants(generated=None):
    count = "累计产生未知" if generated is None else f"累计产生 {generated} 次"
    return dict(dartGenerated=f"^{count}$", dartRemaining="^实际剩余未知$")


async def panel(window, label, values=EMPTY, freshness="未收到", connection="订阅就绪", **other):
    receipt = "未收到" if freshness in ("缺少编号", "身份不符", "身份已过期") else freshness
    return await window.observe(label, snapshot_action="dartSnapshot", connectionValue=f"^{connection}$",
                                dartFreshness=f"^{freshness}$", DartSelectTargetStatusSyncStatus=f"^{receipt}$",
                                dartTarget=f"^{values[0]}$", dartGate=f"^{values[1]}$", **other)


@asynccontextmanager
async def live(window, robot, send):
    # Keep GameStatus at 5 Hz and the other periodic samples at 1 Hz during
    # UI Automation. Events and control results are sent once.
    changes = asyncio.Queue()
    countdown = 120

    async def transmit():
        step = await changes.get()
        while step is not None:
            periodic, once, clock, submitted = step
            for topic, wire in periodic + once:
                await send(topic, wire)
            for _ in range(5):
                if clock is not None:
                    await send("GameStatus", clock)
                submitted.set()
                await asyncio.sleep(0.2)
            step = (periodic, (), clock, submitted) if changes.empty() else changes.get_nowait()

    async def observe(label, wire=None, values=EMPTY, *, owner=robot, freshness=None, current_round=1,
                      sentry=False, once=(), game=MATCH, **other):
        nonlocal countdown
        countdown -= 1
        periodic = []
        if owner is not None:
            periodic.append((STATIC, "2806" if owner == "missing" else f"20{owner:02x}2806"))
        if wire is not None:
            periodic.append((TOPIC, wire))
        if sentry:
            periodic.append((POSTURE, FULL))
            other.update(SENTRY)
        # A unique later countdown distinguishes rejected input from a snapshot
        # taken before the client had a chance to process it.
        if game is None:
            clock, generated, summary = None, None, "^数据已过期"
        else:
            stage, elapsed, generated = game
            clock = f"08{current_round:02x}1003{stage}30{countdown:02x}{elapsed}"
            summary = rf"(?s)^局号 {current_round} / 3\s.*剩余 {countdown} 秒"
        submitted = asyncio.Event()
        changes.put_nowait((tuple(periodic), once, clock, submitted))
        await asyncio.wait_for(submitted.wait(), 5)
        return await panel(window, label, values, freshness or ("未收到" if values == EMPTY else "已收到"),
                           identityValue=f"^ID {robot} · 空中$" if owner == robot else "^—$",
                           gameSummary=summary, **grants(generated if owner == robot else None), **other)

    async with asyncio.TaskGroup() as group:
        group.create_task(transmit())
        try:
            yield observe
        finally:
            changes.put_nowait(None)


async def exercise(window, robot, send):
    await panel(window, "subscribed without identity", identityValue="^—$", **grants())
    await send(TOPIC, "08051002")
    async with live(window, robot, send) as observe:
        await observe("identity cannot revive an earlier report", game=("2804", "3800", 0))
        await observe("outpost and explicit closed gate", "08011000", CLOSED,
                      game=("2804", "381d", 0),
                      SentryStatusSyncStatus="^未收到$", SentryCtrlResultStatus="^未收到$",
                      EventStatus="^未收到$")
        # Hold target and gate constant while varying the official clock.
        for label, stage, elapsed, expected in CLOCK_CASES:
            await observe(label, "08011000", CLOSED, game=(stage, elapsed, expected))
        # Commanders see the topic receipt, not the infantry event history.
        # Verify each original event at the broker and follow it with a unique clock.
        await observe("hit and sentry data cannot change dart status", values=CLOSED, sentry=True,
                      once=((RESULT, "08071000"), ("Event", HIT)), EventStatus="^已收到$")
        await observe("fixed base and opening gate", "08021001", ("基地固定目标", "开启中"),
                      sentry=True, EventStatus="^已收到$")
        await observe("opponent gate cannot open this gate", values=("基地固定目标", "开启中"),
                      sentry=True, once=(("Event", GATE),), EventStatus="^已收到$")
        await observe("random fixed and open", "08031002", ("基地随机固定目标", "已开启"),
                      sentry=True, EventStatus="^已收到$")
        await observe("random moving without gate", "0804", ("基地随机移动目标", "未提供"))
        await observe("gate without target", "1000", ("未提供", "关闭"))
        await observe("zero target and gate", "08001000", ("未知值 0", "关闭"))
        await observe("maximum unsigned values", "08ffffffff0f10ffffffff0f",
                      ("未知值 4294967295", "未知值 4294967295"))
        await observe("empty report replaces both fields", "", ("未提供", "未提供"))
        await observe("unknown field 3 cannot confirm launch", "080510021801", OPEN, EventStatus="^已收到$")
        await window.observe("no local operation claimed", actionFeedbackLabel="^$", dartGate="^已开启$")
        await window.action("captureDart")
        require((window.evidence / "dart.png").stat().st_size > 0, "missing dart panel capture")
        await window.action("competitionActionButton")
        await window.observe("read-only button", seatLabel="^本地席位 · 指挥（只读）$",
                             actionFeedbackLabel="指挥席.*尚未开放", dartTarget="^基地末端移动目标$")
        await observe("fresh before malformed reports", "08011000", CLOSED, sentry=True)
        await observe("reject entire malformed report", BAD, CLOSED, sentry=True, diagnosticLabel=TOPIC + ".*坏包")
        await observe("bad reports cannot renew dart status", BAD, freshness="已过期", sentry=True)
        await observe("recovery after malformed reports", "08051002", OPEN, sentry=True)
        await observe("only dart status falls silent", freshness="已过期", sentry=True, EventStatus="^已收到$")
        await observe("recovery after silence", "08011000", CLOSED)
        await observe("only game clock falls silent", "08051002", OPEN, game=None)
        await observe("clock resumes with gate still open", "08051002", OPEN)
        await observe("aerial type without ID", "08051002", owner="missing", freshness="缺少编号")
        await observe("identity restored without dart data")
        await observe("fresh before wrong team", "08051002", OPEN)
        await observe("other team's ID", "08011000", owner=112 - robot, freshness="身份不符")
        await observe("rebind before silence", "08011000", CLOSED)
        await observe("identity alone falls silent", "08051002", owner=None, freshness="身份已过期")
        await observe("identity renewal cannot revive dart data")
        await observe("fresh before round change", "08011000", CLOSED, game=("2804", "38f001", 2))
        await observe("new round clears dart data", current_round=2, game=("2804", "3800", 0))
        await observe("fresh before disconnect", "08051002", OPEN, current_round=2)


async def recovery(window, robot, resumed):
    async with live(window, robot, resumed) as observe:
        await observe("identity after reconnect", current_round=2)
        await observe("independent replacement", "08011000", CLOSED, current_round=2)
        await window.observe("feedback cleared before F6", actionFeedbackLabel="^$", dartTarget="^前哨站$")
        await window.action("actionShortcut")
        await window.observe("F6 remains read-only", seatLabel="^本地席位 · 指挥（只读）$",
                             actionFeedbackLabel="指挥席.*尚未开放", dartTarget="^前哨站$", dartGate="^关闭$",
                             **grants(1))


async def verify(folder, *, configuration):
    seats = {}
    for robot in (6, 106):
        seat = folder / str(robot)
        seats[str(robot)] = await check_seat(configuration, seat, robot, topic=TOPIC, exercise=exercise,
                                             panel=partial(panel, **grants()), recovery=recovery)
        packets = json.loads((seat / "initial-packets.json").read_text(encoding="utf-8"))
        delivered = [row for row in packets if row["kind"] == "broker-publish"]
        require([r["hex"] for r in delivered if r["topic"] == "Event"] == [HIT, GATE],
                "missing or duplicated dart events")
        require(sum(r["topic"] == TOPIC and r["hex"] == BAD for r in delivered) >= 2,
                "malformed reports did not continue through expiry")
    return {"passed": True, "configuration": configuration, "seats": seats, "clientBusinessPublishes": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    run_publication_check("AT-008/011/014/015/016/051/057/060", "dart-status-panel",
                          partial(verify, **vars(parser.parse_args())))
