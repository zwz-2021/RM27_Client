"""AT-008/014/015/016/046/047/057/060–065. Exercise the assembly clock on both real heavy seats."""
import argparse
from functools import partial

from check_mqtt_receive import require
from check_rune_live import publications
from check_tech_core_motion_state_live import ALTERNATE, HEAVY, READINGS, CorePanel, check_context
from check_tech_core_motion_state_panel import EMPTY, panel
from check_tech_core_motion_state_publish import RED, TOPIC
from commander_live import run_readonly
from seat_sample_live import check_streams, inspect_wire
from simulator_publications import run_publication_check


# Table 5-11. Keep countdown and the core report fixed through all clock edits.
# Explicit int32 wire values are independent of the simulator and Qt codecs.
CASES = (
    ("start", 4, 0, "00", "1 级"),
    ("before-two", 4, 59, "3b", "1 级"),
    ("two", 4, 60, "3c", "2 级"),
    ("before-three", 4, 119, "77", "2 级"),
    ("three", 4, 120, "78", "3 级"),
    ("before-four", 4, 179, "b301", "3 级"),
    ("four", 4, 180, "b401", "4 级"),
    ("last", 4, 419, "a303", "4 级"),
    ("end", 4, 420, "a403", "—"),
    ("negative", 4, -1, "ff" * 9 + "01", "—"),
    ("resume", 4, 180, "b401", "4 级"),
    ("rollback", 4, 59, "3b", "1 级"),
    ("preparation", 1, 59, "3b", "—"),
    ("return", 4, 120, "78", "3 级"),
)


async def exercise(submit, state, windows, broker, rows, steps):
    current = "—"
    identities = {w: f"ID {robot} · 重装" for robot, w in windows.items()}

    async def observe(window, name, values=EMPTY, freshness="未收到", **other):
        # A reconnect can finish subscribing before its first fresh identity.
        limit = None if name.endswith("-resubscribed") else current
        if freshness == "身份不符" or other.get("connection") == "等待重连":
            limit = "—"
        view = await panel(window, name, values, freshness, time_limit=limit, **other)
        if limit is None:
            require(view["identityValue"] in ("—", identities[window]), f"{name}: unexpected identity")
            if view["identityValue"] == "—":
                require(view["techCoreTimeLimit"] == "—", f"{name}: unbound time limit")

    class TimedPanel(CorePanel):
        async def snapshot(self, window):
            # The shared watcher samples both seats during switches and the
            # selected seat until its report expires. Check those reads too.
            view, status, values = await super().snapshot(window)
            identity, limit = view["identityValue"], view["techCoreTimeLimit"]
            require(identity in ("—", identities[window]), f"unexpected identity: {identity}")
            require(limit == ("—" if identity == "—" else current), f"unbound or lost clock: {view}")
            steps[-1].setdefault("timedSnapshots", []).append((identity, limit))
            return view, status, values

    core = TimedPanel(observe)
    run = core.steps(submit, state, windows, broker, rows, steps)

    async def clock(step, label, stage, second, limit):
        nonlocal current
        owner = step["robot"]
        name = step["name"] + "-" + label
        print(f"Checking {name}", flush=True)
        edit = dict(name=name, robot=owner, round=step["round"], wire=step["wire"], before=len(rows),
                    stage=stage, second=second, limit=limit)
        step.setdefault("clocks", []).append(edit)
        await submit("techCore-live", dict(action="clock", step=name, robot=owner, round=step["round"],
                                           sample=step["saved"], stage=stage, second=second, remaining=300))
        web = await state()
        game = web["gameStatus"]
        require(web["mqttConnected"] and web["currentRobotId"] == owner and game["is_paused"] is True
                and (game["current_round"], game["current_stage"], game["stage_elapsed_sec"],
                     game["stage_countdown_sec"]) == (step["round"], stage, second, 300)
                and web["techCoreMotionStateSample"] == step["saved"]
                and web["techCoreMotionStateGeneration"] == step["generation"],
                f"{name}: clock, seat or sample changed unexpectedly")
        edit.update(settled=len(rows), generation=web["techCoreMotionStateGeneration"], game=game)
        await inspect_wire(rows, edit, 1, TOPIC, HEAVY.robots)
        current = limit
        for robot, window in windows.items():
            active = robot == owner
            await observe(window, name, READINGS[step["wire"]] if active else EMPTY,
                          "已收到" if active else "身份不符",
                          identityValue=f"^ID {robot} · 重装$" if active else "^—$",
                          gameSummary=rf"(?s)^局号 1 / 3\s.*剩余 300 秒\s+·\s+已过 {second} 秒\s+·\s+暂停 是(?:\r?\n|$)")
        await HEAVY.capture(windows[owner], name)
        edit["end"] = len(rows)

    for robot, side, sample, other in ((1, "red", RED, ALTERNATE), (101, "blue", ALTERNATE, RED)):
        await run(side + "-opening", robot=robot if robot == 101 else None)
        saved = await run(side + "-saved", sample, count=2)
        for label, stage, second, _, limit in CASES:
            await clock(saved, label, stage, second, limit)
        await run(side + "-expired", expire=True)
        await run(side + "-recovered", other, count=2)
        await run(side + "-reconnect", reconnect=True)
        await run(side + "-fresh", sample, count=2)
    await run("red-restored", robot=1)
    # Stop the publisher before either subscriber closes. Account for every report.
    await run("red-final-expired", expire=True)


def check(rows, steps, result, *, robots):
    check_streams(rows, steps, result, TOPIC, robots)
    require(not publications(rows, "AssemblyCommand") and not publications(rows, "Event"),
            "clock edits generated a command or event")
    result["contextChecks"] = {str(dest or "source"): check_context(rows, steps, dest)
                               for dest in (None, *robots)}
    result["expirySeconds"] = [s["expiry"][-1]["end"] for s in steps if "expiry" in s]
    require([s["robot"] for s in steps if "expiry" in s] == [*robots, robots[0]], "missing expiry observations")

    # Only an explicit web clock edit can change GameStatus. Inspect subsequent
    # core clears, recoveries, switches and reconnects under that same clock.
    expected = "0801100318002000280030ac023800400048ff0150ff01"
    edits = []
    for step in steps:
        edits.append((step, expected))
        if "clocks" not in step:
            continue
        for dest in (None, *robots):
            stable = publications(rows[step["settled"]:step["clocks"][-1]["end"]], TOPIC, dest)
            gaps = [b["at"] - a["at"] for a, b in zip(stable, stable[1:])]
            require(gaps and all(.8 <= gap <= 1.2 for gap in gaps), f"{dest}: core interrupted by clock edits")
        for edit, (_, stage, second, raw, limit) in zip(step["clocks"], CASES, strict=True):
            require((edit["stage"], edit["second"], edit["limit"]) == (stage, second, limit)
                    and edit["generation"] == step["generation"], f"incomplete edit at {edit['name']}")
            expected = f"080110031800200028{stage:02x}30ac0238{raw}400148ff0150ff01"
            edits.append((edit, expected))
    require([s["robot"] for s in steps if "clocks" in s] == list(robots), "missing paired clock edits")
    result["clockEdits"] = len(edits) - len(steps)
    result["clockPackets"] = {}
    for dest in (None, *robots):
        count = 0
        for i, (edit, wire) in enumerate(edits):
            end = edits[i + 1][0]["before"] if i + 1 < len(edits) else len(rows)
            start = edit["before"] if i else 0
            before = publications(rows[start:edit["clock"]], "GameStatus", dest)
            after = publications(rows[edit["clock"]:end], "GameStatus", dest)
            # While the web request settles the old value can still arrive,
            # but it cannot reappear once the new clock has been delivered.
            previous = edits[i - 1][1] if i else wire
            first = next((j for j, r in enumerate(before) if r["hex"] == wire), len(before))
            require(after and all(r["hex"] == previous for r in before[:first])
                    and all(r["hex"] == wire for r in before[first:] + after)
                    and all(r["qos"] == 1 and not r["retain"] for r in before + after),
                    f"{dest}: wrong clock at {edit['name']}")
            count += len(before) + len(after)
        result["clockPackets"][str(dest or "source")] = count


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    run_publication_check("AT-008/014/015/016/046/047/057/060–065", "assembly-time-live",
                          partial(run_readonly, configuration=args.configuration, pair=HEAVY, topic=TOPIC,
                                  exercise=exercise, panel=partial(panel, time_limit="—"), check=check))
