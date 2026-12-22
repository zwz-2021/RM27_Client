"""AT-011/014/015/016/051/062/063. Trace real dart and clock edits to both commander panels."""
import argparse
from functools import partial

from check_dart_status_panel import grants, panel
from check_dart_status_receive import TOPIC
from check_mqtt_receive import require
from check_rune_live import matching_clock, publications
from check_sentry_status_publish import RED as MOVING
from check_sentry_status_receive import STATIC, TOPIC as POSTURE
from commander_live import ROBOTS, capture_commander, check_sessions, run_commanders
from commander_sample_live import CommanderPanel
from seat_sample_live import check_streams, inspect_wire
from simulator.tools.check_dart_status_sample import PACKETS
from simulator_publications import run_publication_check


# §2.2.30. The packet fixtures contain hand-written bytes, not encoder output.
OUTPOST, FIXED, RANDOM_FIXED, RANDOM_MOVING, TERMINAL, ZERO, CLOSED = PACKETS[:7]
UNKNOWN, EMPTY = PACKETS[-2:]
TEXT = {
    OUTPOST[1]: ("前哨站", "关闭"),
    FIXED[1]: ("基地固定目标", "未提供"),
    RANDOM_FIXED[1]: ("基地随机固定目标", "开启中"),
    RANDOM_MOVING[1]: ("基地随机移动目标", "已开启"),
    TERMINAL[1]: ("基地末端移动目标", "已开启"),
    ZERO[1]: ("未知值 0", "关闭"),
    CLOSED[1]: ("未提供", "关闭"),
    UNKNOWN[1]: ("未知值 4294967295", "未知值 4294967295"),
    EMPTY[1]: ("未提供", "未提供"),
}


def still_moving(view):
    require(view["sentryFreshness"] == view["SentryStatusSyncStatus"] == "已收到"
            and view["sentryPosture"] == "移动", f"posture lost while only dart was cleared: {view}")


async def exercise(submit, state, windows, broker, rows, steps):
    dart = CommanderPanel("dart", TOPIC, ("dartTarget", "dartGate"), TEXT, panel)
    run = dart.steps(submit, state, windows, broker, rows, steps)

    async def posture(step, enabled):
        # Change only posture via its own web controls. Keep the dart report live.
        name = step["name"] + "-posture"
        robot = step["robot"]
        sample, wire = MOVING if enabled else (None, None)
        edit = step["postureEdit"] = dict(name=name, robot=robot, round=step["round"],
                                          before=len(rows), wire=wire)
        await submit("sentry-live", dict(action="save" if enabled else "clear", step=name,
                                         robot=robot, round=step["round"], sample=sample))
        web = await state()
        require(web["sentryStatusSample"] == sample and web["dartStatusSample"] == step["saved"]
                and web["dartStatusGeneration"] == step["generation"], f"{name}: edit crossed topics")
        edit.update(settled=len(rows), generation=web["sentryStatusGeneration"])
        await inspect_wire(rows, edit, 2, POSTURE, ROBOTS)
        view = await panel(windows[robot], name, TEXT[step["wire"]], "已收到")
        if enabled:
            still_moving(view)

    async def clock(step, second, count, status="已收到"):
        # A paused referee correction changes only GameStatus, never the sample.
        owner = step["robot"]
        name = step["name"] + "-clock"
        before = len(rows)
        await submit("dart-live", dict(action="clock", step=name, robot=owner, second=second))
        web = await state()
        game = web["gameStatus"]
        require((game["current_stage"], game["stage_elapsed_sec"], game["is_paused"]) == (4, second, True)
                and web["dartStatusSample"] == step["saved"] and web["dartStatusGeneration"] == step["generation"],
                f"{name}: clock change crossed into the dart sample")
        for robot, window in windows.items():
            active = robot == owner
            values = TEXT[step["wire"]] if active and step["wire"] is not None else dart.empty
            await panel(window, name, values, status if active else "身份不符",
                        gameSummary=rf"(?s)^局号 {step['round']} / 3\s.*已过 {second} 秒\s+·\s+暂停 是",
                        **grants(count if active else None))
        for dest in (None, *ROBOTS):
            require(any(matching_clock(r, step["round"], second)
                        for r in publications(rows[before:], "GameStatus", dest)),
                    f"{name}: missing expected clock for {dest}")
        step["grant"] = dict(before=before, end=len(rows), second=second, count=count)
        await capture_commander(windows[owner], name)

    await clock(await run("red-opening"), 29, 0, "未收到")
    await clock(await run("red-outpost", OUTPOST, count=4), 30, 1)
    await run("blue-opening", robot=106)
    await clock(await run("blue-terminal", TERMINAL, count=4), 239, 1)
    await run("red-restored", robot=6)
    await clock(await run("blue-restored", robot=106), 240, 2)
    for robot, side in zip(ROBOTS, ("red", "blue")):
        selected = await run(side + "-selected", robot=robot)
        # Reading the already-saved form must not create another generation.
        same = await run(side + "-unchanged", count=5)
        after = await state()
        same["generationAfterTicks"] = after["dartStatusGeneration"]
        require(selected["generation"] == same["generation"] == same["generationAfterTicks"]
                and after["dartStatusSample"] == same["saved"], "periodic ticks changed the saved sample")
        await run(side + "-fixed", FIXED)
        await run(side + "-random-fixed", RANDOM_FIXED)
        await run(side + "-zero", ZERO)
        await run(side + "-gate-only", CLOSED)
        await run(side + "-unknown", UNKNOWN)
        await run(side + "-empty", EMPTY, count=3)
        both = await run(side + "-both", TERMINAL)
        await posture(both, True)
        shared = await run(side + "-together", RANDOM_MOVING, count=4)
        expired = await run(side + "-expired", expire=True, check_other=still_moving)
        shared["checkPosture"] = expired["checkPosture"] = True
        if robot == 6:
            await clock(expired, 29, 0, "已过期")
        else:
            await clock(expired, 240, 2, "已过期")
        web = await state()
        require(web["sentryStatusSample"] == MOVING[0]
                and web["sentryStatusGeneration"] == both["postureEdit"]["generation"],
                "changing or clearing dart also changed posture")
        # Stop posture only after observing dart expiry. Neither stream may
        # lose a report when we deliberately cut one commander's connection.
        recovered = await run(side + "-recovered", OUTPOST)
        await posture(recovered, False)
        await run(side + "-reconnected", reconnect=True)
        await run(side + "-new", OUTPOST if robot == 6 else TERMINAL)
    await run("blue-round-two", next_round=True)
    await run("blue-round-two-new", RANDOM_FIXED)
    await run("red-round-two", robot=6)
    await clock(await run("red-round-two-new", CLOSED), 30, 1)
    await run("blue-final", robot=106)
    await run("blue-final-expired", expire=True)


def check_ticks(rows, step, dest):
    # The clock may fall in the middle of a tick. Count from the next complete identity.
    segment = rows[step["clock"]:step["end"]]
    first = publications(segment, STATIC, dest)[0]
    segment = segment[segment.index(first):]
    postures = publications(segment, POSTURE, dest)
    reports = publications(segment, TOPIC, dest)
    require(len(postures) >= 2 and all(r["hex"] == MOVING[1] for r in postures),
            f"{dest}: missing independent posture at {step['name']}")
    if step["wire"] is None:
        require(not reports, f"{dest}: dart reports continued after clear")
        return
    require(len(reports) >= 4, f"{dest}: too few shared ticks")
    for row in reports:
        matches = [p for p in postures if abs(p["at"] - row["at"]) < .3]
        require(len(matches) == 1, f"{dest}: expected one posture on the same tick as {row}")


def check(rows, steps, result, *, robots):
    check_streams(rows, steps, result, TOPIC, robots)
    result["grantChecks"] = sum("grant" in step for step in steps)
    require(result["grantChecks"] == 7, "missing clock steps")
    # Check the second topic independently, including the clear and disconnect boundaries.
    edits = [dict(before=0, settled=0, robot=ROBOTS[0], round=1, wire=None)]
    edits.extend(s["postureEdit"] for s in steps if "postureEdit" in s)
    posture = result["posture"] = {}
    check_streams(rows, edits, posture, POSTURE, robots)
    posture["confirmed"] = {str(robot): check_sessions(rows, robot, POSTURE) for robot in robots}
    # Verify every posture interval across dart edits, silence and recovery,
    # including the periods that straddle a click in the other editor.
    intervals = posture["continuousIntervals"] = {}
    for start, end in zip(edits[1::2], edits[2::2], strict=True):
        segment = rows[start["settled"]:end["before"]]
        per_seat = intervals[str(start["robot"])] = {}
        for dest in (None, *robots):
            reports = publications(segment, POSTURE, dest)
            gaps = [round(b["at"] - a["at"], 4) for a, b in zip(reports, reports[1:])]
            require(len(gaps) >= 4 and all(.8 <= gap <= 1.2 for gap in gaps),
                    f"{dest}: posture interrupted while changing dart status: {gaps}")
            per_seat[str(dest or "source")] = gaps
    for step in steps:
        if step.get("checkPosture"):
            for dest in (None, *robots):
                check_ticks(rows, step, dest)


async def verify(folder, *, configuration):
    return await run_commanders(folder, configuration, topic=TOPIC, exercise=exercise, panel=panel, check=check)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    run_publication_check("AT-011/014/015/016/051/062/063", "dart-status-live",
                          partial(verify, configuration=args.configuration))
