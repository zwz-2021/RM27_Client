"""AT-008/011/014/035/050/060. Triggered results in the normal commander window."""
import argparse
import asyncio
from contextlib import asynccontextmanager
from functools import partial
import re

from check_mqtt_receive import require
from check_sentry_status_panel import check_seat
from check_sentry_status_receive import FULL, STATIC, TOPIC as STATUS
from simulator_publications import run_publication_check


TOPIC = "SentryCtrlResult"
NOTE = "最新在上，最多 5 份。回执未标明发起方。"
SUCCESS = ("08071000", "7 · 进攻姿态", "0 · 成功")
FAILURE = ("08081001", "8 · 防御姿态", "1 · 失败")
EMPTY = ("", "未提供", "未提供 · 未知")


async def panel(window, label, history=(), *, connection="订阅就绪", reason=None, posture="未收到", **other):
    receipt = "已收到" if history else "未收到"
    rows = {}
    for i, (_, command, code) in enumerate(reversed(history[-5:])):
        rows[f"sentryResultCommand{i}"] = f"^{re.escape(command)}$"
        rows[f"sentryResultCode{i}"] = f"^{re.escape(code)}$"
    # Wait out a UI Automation traversal overlapping a row removal.
    absent = {f"sentryResult{field}{i}": "^$" for i in range(len(history), 5) for field in ("Command", "Code")}
    view = await window.observe(
        label, snapshot_action="sentryResultSnapshot", connectionValue=f"^{connection}$",
        sentryResultFreshness=f"^{reason or receipt}$", SentryCtrlResultStatus=f"^{receipt}$",
        sentryResultCount=f"^共 {len(history)} 份$", sentryResultNote=f"^{NOTE}$",
        sentryFreshness=f"^{reason or posture}$", SentryStatusSyncStatus=f"^{posture}$",
        sentryPosture="^移动$" if posture == "已收到" else "^—$", **rows, **absent, **other)
    visible = {key for key in view if re.fullmatch(r"sentryResult(Command|Code)\d+", key)}
    require(visible == rows.keys(), f"{label}: unexpected result rows {visible ^ rows.keys()}")


@asynccontextmanager
async def live(window, robot, send):
    # While UI Automation reads the window, refresh only periodic topics.
    # Each result, including a repeated or zero-byte report, is submitted once.
    changes = asyncio.Queue()
    history = []
    countdown = 120

    async def transmit():
        step = await changes.get()
        while step is not None:
            periodic, reports, clock = step
            for topic, wire in periodic:
                await send(topic, wire)
            for wire in reports:
                await send(TOPIC, wire)
            await send("GameStatus", clock)
            try:
                step = await asyncio.wait_for(changes.get(), 1)
            except TimeoutError:
                step = periodic, (), clock

    async def observe(label, *reports, ignored=(), owner=robot, reason=None, posture="未收到",
                      current_round=1, clear=False, **other):
        nonlocal countdown
        countdown -= 1
        periodic = []
        if owner is not None:
            periodic.append((STATIC, "2806" if owner == "missing" else f"20{owner:02x}2806"))
        if posture == "已收到":
            periodic.append((STATUS, FULL))
        if reason or clear:
            history.clear()
        history.extend(reports)
        # A unique following countdown lets us check that rejected packets
        # were processed even when all expected result text stays unchanged.
        clock = f"08{current_round:02x}1003280430{countdown:02x}38c801"
        changes.put_nowait((periodic, [wire for wire, _, _ in reports] + list(ignored), clock))
        if posture == "已过期":
            await asyncio.sleep(3.2)
        await panel(window, label, history, reason=reason, posture=posture,
                    identityValue=f"^ID {robot} · 空中$" if owner == robot else "^—$",
                    gameSummary=rf"(?s)^局号 {current_round} / 3\s.*剩余 {countdown} 秒", **other)

    async with asyncio.TaskGroup() as group:
        group.create_task(transmit())
        try:
            yield observe
        finally:
            changes.put_nowait(None)


async def exercise(window, robot, send):
    await panel(window, "subscribed without identity", identityValue="^—$")
    await send(TOPIC, SUCCESS[0])
    async with live(window, robot, send) as observe:
        await observe("identity cannot revive an earlier result")
        await observe("success cannot grant control or supply posture", SUCCESS)
        await window.observe("no local operation claimed", actionFeedbackLabel="^$", SentryCtrlResultStatus="^已收到$")
        await window.action("competitionActionButton")
        await window.observe("button remains read-only", seatLabel="^本地席位 · 指挥（只读）$",
                             actionFeedbackLabel="指挥席.*尚未开放", SentryCtrlResultStatus="^已收到$")
        await observe("duplicate successes count separately", SUCCESS)
        await window.observe("duplicate does not replace local feedback", actionFeedbackLabel="指挥席.*尚未开放")
        await observe("independent omissions and empty payload",
                      ("0807", "7 · 进攻姿态", "未提供 · 未知"), ("1000", "未提供", "0 · 成功"), EMPTY)
        await observe("sixth receipt evicts only the oldest", EMPTY)
        await observe("explicit zero, undefined and maximum raw values",
                      ("08001000", "0 · 无效指令", "0 · 成功"), ("08021001", "2 · 未定义指令", "1 · 失败"),
                      ("08ffffffff0f10ffffffff0f", "4294967295 · 未知指令", "4294967295 · 失败"))
        await observe("truncated result leaves all rows and total intact", ignored=("080710",),
                      diagnosticLabel=TOPIC + ".*坏包")
        await observe("supply and revival after malformed result",
                      ("08011000", "1 · 补血点补弹", "0 · 成功"), ("08031001", "3 · 远程补弹", "1 · 失败"),
                      ("08041000", "4 · 远程回血", "0 · 成功"), ("08051001", "5 · 确认复活", "1 · 失败"),
                      ("08061000", "6 · 确认花费金币复活", "0 · 成功"))
        await observe("posture reports and control results are independent", FAILURE,
                      ("08091001", "9 · 移动姿态", "1 · 失败"), ("080a1000", "10 · 强化进攻姿态", "0 · 成功"),
                      ("080b1001", "11 · 强化防御姿态", "1 · 失败"),
                      ("080c108001", "12 · 强化移动姿态", "128 · 失败"), posture="已收到")
        await observe("quiet results survive posture expiry", posture="已过期")
        await observe("fresh posture leaves results intact", posture="已收到")
        await observe("aerial type without ID", owner="missing", reason="缺少编号", ignored=(SUCCESS[0],))
        await observe("rebind after missing ID")
        await observe("fresh before wrong team", FAILURE)
        await observe("other aerial ID", owner=112 - robot, reason="身份不符", ignored=(SUCCESS[0],))
        await observe("rebind after wrong team")
        await observe("fresh before identity expires", SUCCESS)
        await observe("identity expiry clears history and count", owner=None, reason="身份已过期")
        await observe("late report while expired", owner=None, reason="身份已过期", ignored=(FAILURE[0],))
        await observe("renewal cannot revive history")
        await observe("fresh before round change", SUCCESS, FAILURE)
        await observe("new round clears history and count", current_round=2, clear=True)
        await observe("fresh before disconnect", EMPTY, SUCCESS, current_round=2)


async def recovery(window, robot, resumed):
    async with live(window, robot, resumed) as observe:
        await observe("identity after reconnect", current_round=2)
        await observe("independent result after reconnect", SUCCESS, current_round=2)
        await window.action("actionShortcut")
        await window.observe("F6 remains read-only", seatLabel="^本地席位 · 指挥（只读）$",
                             actionFeedbackLabel="指挥席.*尚未开放", SentryCtrlResultStatus="^已收到$")
        await observe("F6 leaves history intact", current_round=2)


async def verify(folder, *, configuration):
    seats = {}
    for robot in (6, 106):
        seats[str(robot)] = await check_seat(configuration, folder / str(robot), robot, topic=TOPIC,
                                             exercise=exercise, panel=panel, recovery=recovery)
    return {"passed": True, "configuration": configuration, "seats": seats, "clientBusinessPublishes": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    run_publication_check("AT-008/011/014/035/050/060", "sentry-ctrl-result-panel",
                          partial(verify, **vars(parser.parse_args())))
