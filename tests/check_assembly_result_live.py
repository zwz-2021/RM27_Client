"""AT-008/014/015/025/046/047/057/060/062–065. Edge assembly notices on two live heavy seats."""
import argparse
import asyncio
from functools import partial
import re

from check_assembly_prerequisite_live import LEVELS, TEAM, check_logistics, record_state
from check_mqtt_receive import require
from check_outpost_stopped import ASSEMBLY_RESULTS, HEAVY_BUFFER
from check_rune_live import publications
from check_tech_core_motion_state_live import ALTERNATE, HEAVY, CorePanel, check_context
from check_tech_core_motion_state_panel import EMPTY, PRIOR_HIDDEN, panel
from check_tech_core_motion_state_publish import RED, TOPIC
from commander_live import run_readonly
from seat_sample_live import check_streams, game, inspect_wire
from simulator_publications import run_publication_check, wait_for
from static_limits import STATIC, static_fields


EVENT = "Event"


def acknowledged(rows, robot):
    # The isolated broker forwards notices at subscription QoS 1. Pair the
    # packet ID within this click, even if the displayed result is unchanged.
    pending = None
    for row in rows:
        if row["clientId"] != str(robot):
            continue
        if row["kind"] == "broker-publish" and row["topic"] == EVENT:
            pending = row["id"]
        elif row["kind"] == "client-puback" and pending and row["id"] == pending:
            return True
    return False


async def cleared(window, name, **other):
    await panel(window, name, time_limit="—", prerequisites=PRIOR_HIDDEN, completion="—",
                techCoreAssemblyResult="^—$", EventStatus="^未收到$", identityValue="^—$", **other)


async def exercise(submit, state, windows, broker, rows, steps):
    levels = {"red": 1, "blue": 1}
    latest, received = "未收到", False

    async def observe(window, name, values=EMPTY, freshness="未收到", **other):
        if other.get("connection") == "等待重连":
            await cleared(window, name, **other)
            return
        if name.endswith("-resubscribed"):
            # The first new identity can race the subscription-ready observation.
            view = await panel(window, name, values, freshness, EventStatus="^未收到$",
                               techCoreAssemblyResult="^(?:—|未收到)$", **other)
            expected = "—" if view["identityValue"] == "—" else "未收到"
            require(view["techCoreAssemblyResult"] == expected, f"{name}: result survived disconnect")
            return
        active = freshness != "身份不符"
        outcome, seen = latest, received
        if name.endswith("-before"):
            outcome, seen = steps[-2]["latest"], steps[-2]["received"]
        level = levels[TEAM[steps[-1]["robot"]]]
        prior, record = LEVELS[level][1:] if active else (PRIOR_HIDDEN, "—")
        await panel(window, name, values, freshness, time_limit="—", prerequisites=prior, completion=record,
                    techCoreAssemblyResult="^" + re.escape(outcome if active else "—") + "$",
                    EventStatus="^已收到$" if active and seen else "^未收到$", **other)

    class NoticePanel(CorePanel):
        async def snapshot(self, window):
            view, status, values = await super().snapshot(window)
            # A switch may still show the previous seat's result only alongside
            # its own identity and round. No new event is sent during a switch.
            previous, step = steps[-2:]
            robot = int(window.evidence.name)
            require(view["identityValue"] in ("—", f"ID {robot} · 重装"), f"{robot}: foreign identity at switch")
            old = (view["identityValue"] == f"ID {previous['robot']} · 重装"
                   and view["gameSummary"].startswith(f"局号 {previous['round']} / 3"))
            expected = previous["latest"] if old else "未收到"
            if view["identityValue"] == "—":
                expected = "—"
            shown = view["techCoreAssemblyResult"]
            require(shown == expected, f"{step['name']}: crossed seat or round: {shown}, expected {expected}")
            step.setdefault("samples", []).append(dict(robot=robot, end=len(rows),
                                                       identity=view["identityValue"], game=view["gameSummary"],
                                                       result=shown))
            return view, status, values

    core = NoticePanel(observe)
    run = core.steps(submit, state, windows, broker, rows, steps)

    def finish(step, web):
        record_state(web, step, levels, None)
        step.update(level=levels[TEAM[step["robot"]]], latest=latest, received=received, end=len(rows))

    async def sample(name, report=None, **options):
        nonlocal latest, received
        if any(options.get(key) for key in ("robot", "next_round", "reconnect")):
            latest, received = "未收到", False
        step = await run(name, report, **options)
        finish(step, await state())

    async def edit(name, notice=None, *, level=None):
        nonlocal latest, received
        step = {key: steps[-1][key] for key in ("robot", "round", "wire", "saved", "generation")}
        robot, current = step["robot"], step["round"]
        print(f"Checking {name}", flush=True)
        step.update(name=name, before=len(rows))
        steps.append(step)
        if level is not None:
            team = TEAM[robot]
            levels[team] = level
            step.update(action="logistics", team=team)
            await submit("techCore-live", dict(action="logistics", step=name, robot=robot, round=current,
                                               sample=step["saved"], team=team, level=level))
        else:
            event_id, param, wire, description = notice
            step.update(action="notice", eventId=event_id, param=param, eventWire=wire)
            if event_id == 14:
                await submit("heavy-buffer", dict(step=name, round=current))
            else:
                latest = description.removeprefix("装配结果 · ")
                await submit("assembly-result", dict(step=name, round=current, param=param, label=latest))
            received = True
        web = await state()
        if notice is not None:
            step["httpEvent"] = web["lastEventCommand"]
            require(step["httpEvent"] == dict(event_id=event_id, param=param or ""),
                    f"{name}: wrong HTTP notification {step['httpEvent']}")
        step["settled"] = len(rows)
        await inspect_wire(rows, step, 1, TOPIC, HEAVY.robots)
        if notice is not None:
            await wait_for(lambda: all(acknowledged(rows[step["before"]:], seat) for seat in HEAVY.robots))
            step["observing"] = len(rows)
        async with asyncio.TaskGroup() as group:
            for seat, window in windows.items():
                group.create_task(core.read_window(window, seat, step, False))
        await HEAVY.capture(windows[robot], name)
        finish(step, web)

    for robot, report in ((1, RED), (101, ALTERNATE)):
        side = TEAM[robot]
        await sample(side + "-opening", robot=robot if robot == 101 else None)
        await sample(side + "-core", report)
        await edit(side + "-three", level=3)
        await edit(side + "-entry", HEAVY_BUFFER)
        for code, notice in enumerate(ASSEMBLY_RESULTS):
            await edit(f"{side}-result-{code}", notice)
        await edit(side + "-repeat", ASSEMBLY_RESULTS[8])
        await edit(side + "-four", level=4)
        await edit(side + "-correction", ASSEMBLY_RESULTS[0])
        await edit(side + "-entry-again", HEAVY_BUFFER)
        await windows[robot].action("competitionActionButton")
        await observe(windows[robot], side + "-read-only", core.text[report[1]], "已收到",
                      actionFeedbackLabel="重装席.*尚未开放")
        await sample(side + "-reconnect", reconnect=True)
        await sample(side + "-fresh", report)
        await edit(side + "-after-reconnect", ASSEMBLY_RESULTS[2])

    await sample("red-restored", robot=1)
    await sample("blue-restored", robot=101)
    await edit("blue-before-round", ASSEMBLY_RESULTS[5])
    await sample("blue-round-two", next_round=True)
    await sample("blue-new-core", RED)
    await edit("blue-new-result", ASSEMBLY_RESULTS[6])
    await sample("red-round-two", robot=1)
    await sample("red-new-core", ALTERNATE)
    await edit("red-new-result", ASSEMBLY_RESULTS[7])
    await sample("red-core-expired", expire=True)


def check(rows, steps, result, *, robots):
    check_streams(rows, steps, result, TOPIC, robots)
    require(not publications(rows, "AssemblyCommand"), "a notice triggered an assembly command")
    notices = [s for s in steps if s["action"] == "notice"]
    for robot in robots:
        sequence = [s["eventWire"] for s in notices if s["robot"] == robot]
        entry = HEAVY_BUFFER[2]
        expected = [entry, *(r[2] for r in ASSEMBLY_RESULTS), ASSEMBLY_RESULTS[8][2],
                    ASSEMBLY_RESULTS[0][2], entry, ASSEMBLY_RESULTS[2][2]]
        require(sequence[:len(expected)] == expected, f"{robot}: missing buffer, repeat or correction")
    counts = result["events"] = {}
    for dest in (None, *robots):
        check_logistics(rows, steps, dest)
        packets = publications(rows, EVENT, dest)
        require(len(packets) == len(notices), f"{dest}: extra or missing events")
        for step, packet in zip(notices, packets, strict=True):
            segment = rows[step["before"]:step["observing"]]
            if dest is not None:
                require(acknowledged(segment, dest), f"{dest}: no ACK before reading {step['name']}")
            require(publications(segment, EVENT, dest) == [packet] and packet["hex"] == step["eventWire"]
                    and packet["qos"] == (0 if dest is None else 1) and not packet["retain"],
                    f"{dest}: unexpected Event at {step['name']}: {packet}")
            prefix = rows[:step["before"]]
            require(static_fields(publications(prefix, STATIC, dest)[-1]["hex"])["robot_id"] == step["robot"]
                    and game(publications(prefix, "GameStatus", dest)[-1]) == step["round"],
                    f"{dest}: wrong context before {step['name']}")
        counts[str(dest or "source")] = dict(count=len(packets), contextChecks=check_context(rows, steps, dest))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    run_publication_check("AT-008/014/015/025/046/047/057/060/062–065", "assembly-result-live",
                          partial(run_readonly, configuration=args.configuration, pair=HEAVY, topic=EVENT,
                                  exercise=exercise, check=check, panel=cleared))
