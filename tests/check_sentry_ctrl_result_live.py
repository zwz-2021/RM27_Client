"""AT-008/011/014/035/050/062/063. Real demo form through MQTT to both commander windows."""
import argparse
import asyncio
from contextlib import asynccontextmanager
from functools import partial
import re
from time import monotonic

from check_mqtt_receive import require
from check_rune_live import publications
from check_sentry_ctrl_result_panel import panel
from check_sentry_status_panel import MOVING, panel as posture_panel
from check_sentry_status_publish import RED as MOVEMENT, wait_ctrl_ready
from check_sentry_status_receive import TOPIC as POSTURE
from commander_live import ROBOTS, capture_commander, run_commanders
from sentry_ctrl_result_streams import TOPIC, check_results
from simulator_publications import run_publication_check, wait_for


# §2.2.32. Expected bytes and visible rows do not use the simulator codec.
RECEIPTS = {
    (1, 0): ("08011000", "1 · 补血点补弹", "0 · 成功"),
    (3, 0): ("08031000", "3 · 远程补弹", "0 · 成功"),
    (4, 1): ("08041001", "4 · 远程回血", "1 · 失败"),
    (5, 0): ("08051000", "5 · 确认复活", "0 · 成功"),
    (6, 0): ("08061000", "6 · 确认花费金币复活", "0 · 成功"),
    (7, 0): ("08071000", "7 · 进攻姿态", "0 · 成功"),
    (8, 1): ("08081001", "8 · 防御姿态", "1 · 失败"),
    (8, 4294967295): ("080810ffffffff0f", "8 · 防御姿态", "4294967295 · 失败"),
    (9, 1): ("08091001", "9 · 移动姿态", "1 · 失败"),
    (10, 0): ("080a1000", "10 · 强化进攻姿态", "0 · 成功"),
    (11, 128): ("080b108001", "11 · 强化防御姿态", "128 · 失败"),
    (12, 0): ("080c1000", "12 · 强化移动姿态", "0 · 成功"),
}


def snapshot(view):
    count = int(view["sentryResultCount"].split()[1])
    labels = {k: v for k, v in view.items() if re.fullmatch(r"sentryResult(Command|Code)\d+", k)}
    return dict(identity=view["identityValue"], game=view["gameSummary"].split(" · ")[0].strip(),
                status=view["sentryResultFreshness"], count=count, labels=labels)


def expected(history):
    labels = {}
    for i, (_, command, result) in enumerate(reversed(history[-5:])):
        labels[f"sentryResultCommand{i}"] = command
        labels[f"sentryResultCode{i}"] = result
    return labels


@asynccontextmanager
async def transition(windows, rows, step, previous):
    """Watch both panels through a seat or round change, including the first new receipt."""
    if not previous or (previous["robot"], previous["round"]) == (step["robot"], step["round"]):
        yield
        return
    logs = step["transition"] = {str(robot): [] for robot in windows}
    stop = asyncio.Event()

    async def watch(robot, window):
        while not stop.is_set():
            start = monotonic()
            view = await window.action("sentryResultSnapshot")
            reading = snapshot(view)
            reading.update(start=start, end=monotonic())
            logs[str(robot)].append(reading)
            valid = [s for s in (previous, step) if s["robot"] == robot and s["count"]
                     and reading["game"] == f"局号 {s['round']} / 3"]
            if reading["count"]:
                require(reading["status"] == "已收到" and reading["identity"] == f"ID {robot} · 空中"
                        and any((reading["count"], reading["labels"]) == (s["count"], s["labels"]) for s in valid),
                        f"{step['name']}: old or misattributed receipt {reading}")
            else:
                require(not reading["labels"] and reading["status"] != "已收到",
                        f"{step['name']}: unbound rows {reading}")
            await asyncio.sleep(.05)

    def ready(robot):
        views = logs[str(robot)]
        if not views:
            return False
        active = step["robot"] == robot
        last = views[-1]
        return (last["identity"] == (f"ID {robot} · 空中" if active else "—")
                and last["game"] == f"局号 {step['round']} / 3"
                and last["count"] == (step["count"] if active else 0))

    async with asyncio.TaskGroup() as group:
        for robot, window in windows.items():
            group.create_task(watch(robot, window))
        try:
            await wait_for(lambda: all(logs.values()))
            yield
            await wait_for(lambda: all(ready(r) for r in windows))
        finally:
            stop.set()
    if step["wire"]:
        robot = step["robot"]
        first = next(r for r in logs[str(robot)] if r["count"] and r["game"] == f"局号 {step['round']} / 3")
        delivery = publications(rows[step["before"]:], TOPIC, robot)[0]
        require(first["end"] >= delivery["at"], f"{step['name']}: old report reappeared before live delivery")
        step["firstReadAfterDelivery"] = round(first["end"] - delivery["at"], 5)


async def reconnect(broker, window, robot, step, rows):
    old = broker.sessions[str(robot)][1]
    step["disconnect"] = len(rows)
    await old.writer.close()
    await panel(window, step["name"] + "-waiting", connection="等待重连")
    # The demo page still remembers its last submission. A new Qt session
    # must stay empty even while identity and the movement sample return.
    readings = step["recovery"] = []
    async with asyncio.timeout(10):
        while True:
            view = await window.action("sentryResultSnapshot")
            reading = snapshot(view)
            readings.append(dict(reading, at=monotonic(), link=view["connectionValue"]))
            require(not reading["count"] and not reading["labels"] and reading["status"] == "未收到"
                    and view["SentryCtrlResultStatus"] == "未收到", f"restored old receipt: {reading}")
            if (view["connectionValue"] == "订阅就绪" and reading["identity"] == f"ID {robot} · 空中"
                    and view["sentryPosture"] == "移动"):
                break
            await asyncio.sleep(.05)
    require(broker.sessions[str(robot)][1] not in (None, old), f"{robot}: connection did not change")
    step["reconnected"] = len(rows)


async def exercise(submit, state, windows, broker, rows, steps):
    selected, current = ROBOTS[0], 1
    configured = set()
    history, last = [], {}

    async def run(name, report=None, *, robot=None, new_round=False, invalid=None,
                  movement=False, quiet=False, disconnect=False):
        nonlocal selected, current, last
        print(f"Checking {name}", flush=True)
        if robot is not None:
            selected = robot
        if new_round:
            current += 1
            configured.clear()
        if robot is not None or new_round:
            last = {}
        if robot is not None or new_round or disconnect:
            history.clear()
        if movement:
            configured.add(selected)
        sample = MOVEMENT[0] if selected in configured else None
        form = dict(action="inspect", step=name, robot=selected, round=current)
        wire = None
        if report:
            command, code = report
            form.update(action="send", command=command, code=code)
            last = dict(command_id=command, result_code=code)
            history.append(RECEIPTS[report])
            wire = history[-1][0]
        elif invalid is not None:
            form.update(action="invalid", command=8, code=invalid)

        step = dict(name=name, robot=selected, round=current, before=len(rows), wire=wire, last=last,
                    count=len(history), labels=expected(history), periodic=sample, form=form)
        steps.append(step)
        window = windows[selected]
        async with transition(windows, rows, step, steps[-2] if len(steps) > 1 else None):
            if robot is not None:
                await submit("seat", {"to": selected})
            if new_round:
                await submit("round", {"to": current, "total": 3})
            if movement:
                await submit("sentry-live", dict(action="save", step=name + "-posture",
                                                 robot=selected, round=current, sample=sample))
            if disconnect:
                await reconnect(broker, window, selected, step, rows)
            await submit("sentry-ctrl-live", dict(form, last=last))
            web = await wait_ctrl_ready(state)
            recent = web["lastSentryCtrlResult"]
            require((web["currentRobotId"], web["gameStatus"]["current_round"], recent, web["sentryStatusSample"])
                    == (selected, current, last, sample) and all(type(v) is int for v in recent.values()),
                    f"{name}: wrong owner, result or independent posture sample")
            step.update(settled=len(rows), generation=web["sentryCtrlGeneration"])
            if len(steps) > 1:
                changed = step["generation"] != steps[-2]["generation"]
                require(changed == (robot is not None or new_round), f"{name}: wrong seat/round generation")
            if report:
                await wait_for(lambda: all(publications(rows[step["before"]:], TOPIC, r) for r in ROBOTS))
            if quiet:
                # The result is triggered. Wait through multiple real 1 Hz ticks, with no resubmission.
                await wait_for(lambda: len(publications(rows[step["settled"]:], POSTURE, selected)) >= 4)
                step["silentSeconds"] = monotonic() - publications(rows, TOPIC, selected)[-1]["at"]
                require(step["silentSeconds"] >= 3, "result silence not exercised")

        async with asyncio.TaskGroup() as group:
            for seat, client in windows.items():
                active = seat == selected
                group.create_task(panel(client, name, history if active else (),
                                        reason=None if active else "身份不符",
                                        posture="已收到" if active and sample else "未收到",
                                        identityValue=f"^ID {seat} · 空中$" if active else "^—$",
                                        gameSummary=rf"^局号 {current} / 3\s"))
        if sample:
            await posture_panel(window, name + "-periodic", MOVING, "已收到")
        await capture_commander(window, name)
        step["end"] = len(rows)

    await run("red-moving", movement=True)
    await run("red-attack", (7, 0))
    await run("red-repeat", (7, 0))
    await run("red-negative", invalid="-1")
    await run("red-max", (8, 4294967295))
    await run("red-empty", invalid="")
    await run("red-refill", (1, 0))
    await run("red-revive", (6, 0))
    await run("red-sixth", (12, 0))
    await run("red-failed", (8, 1))
    await run("red-silent", quiet=True)
    await run("red-reconnect", disconnect=True)
    await run("red-after-reconnect", (3, 0))
    await run("blue-first", (12, 0), robot=106)
    await run("blue-moving", movement=True)
    await run("blue-repeat", (12, 0))
    await run("blue-overflow", invalid="4294967296")
    await run("blue-max", (8, 4294967295))
    await run("blue-attack", (10, 0))
    await run("blue-defense", (11, 128))
    await run("blue-sixth", (5, 0))
    await run("blue-movement", (9, 1))
    await run("blue-silent", quiet=True)
    await run("blue-reconnect", disconnect=True)
    await run("blue-after-reconnect", (4, 1))
    await run("red-restored", robot=6)
    await run("red-last", (6, 0))
    await run("red-round-two", new_round=True)
    await run("red-new", (7, 0))
    await run("blue-restored", robot=106)
    await run("blue-new", (8, 1))
    await run("red-immediate", (10, 0), robot=6)


def check_wire(rows, steps, result, robots):
    check_results(rows, steps, result, robots)
    # The demo itself can change posture. The independently configured 1 Hz
    # sample must remain movement on the wire, even between UI observations.
    counts = {}
    for robot in (None, *robots):
        reports = publications(rows, POSTURE, robot)
        require(reports and all(r["hex"] == MOVEMENT[1] for r in reports),
                f"{robot}: unexpected periodic posture during intervention")
        counts[str(robot) if robot else "source"] = len(reports)
    result["movementReports"] = counts
    result["recoveryObservations"] = sum(len(s.get("recovery", [])) for s in steps)


async def verify(folder, *, configuration):
    return await run_commanders(folder, configuration, topic=TOPIC, exercise=exercise, panel=panel,
                                check=check_wire)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    run_publication_check("AT-008/011/014/035/050/062/063", "sentry-ctrl-result-live",
                          partial(verify, **vars(parser.parse_args())))
