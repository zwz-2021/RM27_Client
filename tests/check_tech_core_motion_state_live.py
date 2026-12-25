"""AT-008/011/014/047/057/060–066. Trace live Edge edits to both read-only heavy seats."""
import argparse
from functools import partial

from check_mqtt_receive import HEAVY_TOPICS, require
from check_rune_live import publications
from check_tech_core_motion_state_panel import FIELDS, FULL, MAX, MAX_WIRE, OMITTED, ZERO, panel
from check_tech_core_motion_state_publish import BLUE, EMPTY, RED, TOPIC, ZERO as ZEROS
from commander_live import ReadOnlyPair, run_readonly
from commander_sample_live import PeriodicPanel
from seat_sample_live import check_streams, game
from simulator_publications import run_publication_check
from static_limits import STATIC, static_fields
from tech_core_timing import CoreTiming


HEAVY = ReadOnlyPair((1, 101), "heavy", "重装", "重装", HEAVY_TOPICS)
# Communication §2.2.22. The other full report differs in all eight positions.
# All fixtures use fixed bytes independent of the simulator and Qt codecs.
ALTERNATE = (dict(maximum_difficulty_level=2, basic_state=1, putin_state=0, move_state=1, rotate_state=0,
                  enemy_core_status=1, remain_time_all=0, remain_time_step=15), "0802100118002001280030013800400f")
TOTAL = ({"remain_time_all": 0}, "3800")
STEP = ({"remain_time_step": 0}, "4000")
LIMITS = (dict.fromkeys(RED[0], 4294967295), MAX_WIRE)
READINGS = {
    RED[1]: FULL[:6] + ("38 秒", "0 秒"),
    ALTERNATE[1]: ("2 级", "1 · 初始位置", "0 · 未放入", "1 · 已平移", "0 · 未旋转",
                   "1 · 正在装配非四级", "0 秒", "15 秒"),
    BLUE[1]: ("未提供", "未知值 4294967295", "未提供", "未提供", "未提供",
              "未知值 9", "未提供", "2147483648 秒"),
    TOTAL[1]: OMITTED[:6] + ("0 秒", "未提供"),
    STEP[1]: OMITTED[:7] + ("0 秒",),
    ZEROS[1]: ZERO,
    LIMITS[1]: MAX,
    EMPTY[1]: OMITTED,
}


class CorePanel(PeriodicPanel):
    def __init__(self, observe=panel):
        super().__init__(HEAVY, "techCore", TOPIC, tuple("techCore" + key for key in FIELDS),
                         READINGS, observe, state_key="techCoreMotionState")

    async def snapshot(self, window):
        # UI Automation can omit controls during a seat switch. Read the
        # entire panel once more only for absent keys, never for wrong text.
        keys = (*self.fields, "techCoreFreshness", "techCoreTimeLimit", "techCoreLevelFourCompletion",
                "techCoreAssemblyResult", "techCoreBufferEntry", "identityValue", "gameSummary",
                *(f"techCorePrerequisite{level}" for level in range(1, 5)))
        view = await window.action("techCoreSnapshot")
        missing = [key for key in keys if key not in view]
        if missing:
            print(f"{window.evidence.name}: rereading incomplete techCoreSnapshot once, "
                  f"missing {missing}, found {sorted(view)}", flush=True)
            view = await window.action("techCoreSnapshot")
            require(all(key in view for key in keys), f"Incomplete techCoreSnapshot again: {view}")
        return view, view["techCoreFreshness"], tuple(view[key] for key in self.fields)


async def exercise(submit, state, windows, broker, rows, steps):
    core = CorePanel()
    run = core.steps(submit, state, windows, broker, rows, steps)
    await run("red-opening")
    await run("red-full", RED, count=4)
    legacy = await run("red-legacy", inspect_action="legacy", count=2)
    legacy["demo"] = (await state())["techCoreMotionState"]["basic_state"]
    require(legacy["demo"] == 2 and legacy["saved"]["basic_state"] == 3, "legacy edit crossed into the sample")
    await run("red-rejected", inspect_action="reject", count=2)
    await run("blue-opening", robot=101)
    await run("blue-full", ALTERNATE, count=4)
    await run("blue-rejected", inspect_action="reject", count=2)

    for robot, side, full in ((1, "red", RED), (101, "blue", ALTERNATE)):
        # The other seat is still subscribed to the same topic. Only the
        # selected robot's new tick can restore its previously saved values.
        await run(side + "-restored", robot=robot, count=3)
        await run(side + "-partial", BLUE)
        await run(side + "-total-only", TOTAL)
        await run(side + "-step-only", STEP)
        await run(side + "-zeros", ZEROS)
        await run(side + "-limits", LIMITS)
        await run(side + "-empty", EMPTY, count=3)
        await run(side + "-before-expiry", full, count=2)
        await run(side + "-expired", expire=True)
        await run(side + "-recovered", BLUE)
        await run(side + "-reconnected", reconnect=True)
        await run(side + "-new", full, count=2)
        await windows[robot].action("competitionActionButton")
        await panel(windows[robot], side + "-read-only", READINGS[full[1]], "已收到",
                    actionFeedbackLabel="重装席.*尚未开放", EventStatus="^未收到$")

    # Both seats had a different fresh sample in round one. Revisit each
    # before editing it in round two, including the seat that didn't switch.
    await run("blue-round-two", next_round=True)
    await run("blue-round-two-new", RED)
    await run("red-round-two", robot=1)
    await run("red-round-two-new", ALTERNATE)
    await run("blue-final", robot=101)
    await run("blue-final-expired", expire=True)


def check_context(rows, steps, dest):
    # Require independent evidence for BOTH the round and the identity after
    # a switch, even if a matching static identity was seen in the old round.
    checks = 0
    for i, step in enumerate(steps):
        if i and "transition" not in step and "reconnected" not in step:
            continue
        first = next(s for s in steps[i:] if s["wire"] is not None)
        start = step.get("disconnect", step["before"])
        segment = rows[start:first["end"]]
        reports = [r for r in publications(segment, TOPIC, dest) if r["hex"] == first["wire"]]
        require(reports, f"{dest}: missing first report after {step['name']}")
        prefix = segment[:segment.index(reports[0])]
        identities = publications(prefix, STATIC, dest)
        clocks = publications(prefix, "GameStatus", dest)
        require(identities and clocks and static_fields(identities[-1]["hex"])["robot_id"] == step["robot"]
                and game(clocks[-1]) == step["round"], f"{dest}: missing fresh context at {step['name']}")
        checks += 1
    return checks


def check(rows, steps, result, *, robots):
    check_streams(rows, steps, result, TOPIC, robots)
    require(not publications(rows, "AssemblyCommand") and not publications(rows, "Event"),
            "editing a sample generated a command or event")
    for old, new in zip(steps, steps[1:]):
        changes = new["action"] in ("save", "clear") or "transition" in new
        require(bool(new["generation"]) and (old["generation"] != new["generation"]) == changes,
                f"wrong edit version at {new['name']}")
        if not changes:
            require(old["saved"] == new["saved"], f"unexpected sample edit at {new['name']}")
            # Invalid input or an edit in the legacy tool must not interrupt the
            # report stream, even for ticks that straddle the browser action.
            for dest in (None, *robots):
                stable = publications(rows[old["settled"]:new["end"]], TOPIC, dest)
                gaps = [b["at"] - a["at"] for a, b in zip(stable, stable[1:])]
                require(gaps and all(.8 <= gap <= 1.2 for gap in gaps)
                        and all(r["hex"] == old["wire"] for r in stable),
                        f"{dest}: original stream changed at {new['name']}")
    result["contextChecks"] = {str(dest or "source"): check_context(rows, steps, dest)
                               for dest in (None, *robots)}
    result["expirySeconds"] = [s["expiry"][-1]["end"] for s in steps if "expiry" in s]
    result["rejectedEdits"] = sum(s["action"] == "reject" for s in steps)
    require(result["rejectedEdits"] == 2 and len(result["expirySeconds"]) == 3,
            "missing invalid edit or expiry coverage")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    run_publication_check("AT-008/011/014/047/057/060–066", "tech-core-motion-state-live",
                          partial(run_readonly, configuration=args.configuration, pair=HEAVY,
                                  topic=TOPIC, exercise=exercise, panel=panel, check=check,
                                  timing=CoreTiming))
