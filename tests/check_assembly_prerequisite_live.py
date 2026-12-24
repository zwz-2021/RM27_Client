"""AT-008/014/015/018/046/047/057/062–065. Live logistics edits, prerequisites and level four completion on both heavy seats."""
import argparse
import asyncio
from contextlib import contextmanager
from functools import partial
from time import monotonic
from unittest.mock import patch

from check_mqtt_receive import require
from check_rune_live import publications
from check_tech_core_motion_state_live import ALTERNATE, HEAVY, CorePanel, check_context
from check_tech_core_motion_state_panel import (
    EMPTY, LOGISTICS, PRIOR_ALL, PRIOR_HIDDEN, PRIOR_ONE, PRIOR_TWO, PRIOR_UNKNOWN, panel,
)
from check_tech_core_motion_state_publish import RED, TOPIC
from commander_live import check_sessions, run_readonly
from seat_sample_live import check_streams, game, inspect_wire
from simulator.protocol.rm27_base_pb2 import GameStatus
from simulator_publications import run_publication_check, wait_for
from static_limits import STATIC, static_fields


# Communication §2.2.5. Keep the two 550 coin readings and encryption level 1 fixed.
# Rules §5.4.3, table 5-12. Levels 3 and 4 meet the same prerequisites.
# Only level 4 records a completion this round. No known level grants permission.
LEVELS = {
    0: ("00", PRIOR_UNKNOWN, "未知"),
    1: ("01", PRIOR_ONE, "未完成"),
    2: ("02", PRIOR_TWO, "未完成"),
    3: ("03", PRIOR_ALL, "未完成"),
    4: ("04", PRIOR_ALL, "已完成"),
    5: ("05", PRIOR_UNKNOWN, "未知"),
    4294967295: ("ffffffff0f", PRIOR_UNKNOWN, "未知"),
}
TEAM = {1: "red", 101: "blue"}
LIMIT = {None: "—", 59: "1 级", 180: "4 级"}


def wire(level):
    return "08a60410a60418" + LEVELS[level][0] + "2001"


def readings(labels):
    return tuple(f"{i} 级 · {label}" for i, label in enumerate(labels, 1))


def record_state(web, step, levels, second):
    game_state, info = web["gameStatus"], web["globalLogisticsStatus"]
    name = step["name"]
    require(web["mqttConnected"] and web["currentRobotId"] == step["robot"]
            and game_state["current_round"] == step["round"] and game_state["stage_countdown_sec"] == 300
            and (game_state["current_stage"], game_state["stage_elapsed_sec"], game_state["is_paused"])
            == ((0, 0, False) if second is None else (4, second, True)), f"{name}: unexpected match context")
    require(web["techCoreMotionStateSample"] == step["saved"]
            and web["techCoreMotionStateGeneration"] == step["generation"], f"{name}: changed core")
    for team, level in levels.items():
        for field, expected in (("tech_level", level), ("economy", 550),
                                ("total_economy_obtained", "550"), ("encryption_level", 1)):
            key = team + "_" + field
            require(info[key] == game_state[key] == expected and type(info[key]) is type(expected),
                    f"{name}: unexpected {key} {info[key]}")
    step.update(logistics=info, second=second)


@contextmanager
def observe_round_reset(handler):
    # GameStatus and logistics can arrive on the same tick. Leave a bounded
    # observation window for UI Automation on just the blue test connection.
    # Forward the original packet before the next 1 Hz tick, regardless of
    # the values seen in Qt. The other seat and the publisher run as usual.
    publish = handler.mqtt_publish
    release_at = None
    timing = {}

    async def forward(topic, data, *args, **kwargs):
        nonlocal release_at
        if topic == "GameStatus" and release_at is None and GameStatus.FromString(data).current_round == 2:
            release_at = monotonic() + .8
        if topic == LOGISTICS and release_at is not None and not timing:
            timing["delaySeconds"] = max(0, release_at - monotonic())
            if timing["delaySeconds"]:
                await asyncio.sleep(timing["delaySeconds"])
        return await publish(topic, data, *args, **kwargs)

    with patch.object(handler, "mqtt_publish", forward):
        yield timing


async def exercise(submit, state, windows, broker, rows, steps):
    levels = {"red": 1, "blue": 1}
    seats = {window: robot for robot, window in windows.items()}
    second = None

    def transition(window, view):
        # During a handover there may already be an identity but no fresh logistics.
        robot, step = seats[window], steps[-1]
        identity = view["identityValue"]
        shown = tuple(view[f"techCorePrerequisite{i}"] for i in range(1, 5))
        completion = view["techCoreLevelFourCompletion"]
        bound = identity == f"ID {robot} · 重装"
        require(bound or identity == "—", f"{robot}: foreign identity {identity}")
        step.setdefault("prerequisiteSamples", []).append(
            dict(robot=robot, identity=identity, values=shown, completion=completion,
                 game=view["gameSummary"], end=len(rows)))
        if not bound:
            require(shown == readings(PRIOR_HIDDEN) and completion == "—",
                    f"{robot}: unbound readings {shown}, {completion}")
            return
        if shown == readings(PRIOR_UNKNOWN) and "expiry" not in step:
            require(completion == "未知", f"{robot}: completion without logistics: {completion}")
            return
        level = levels[TEAM[robot]]
        _, prior, record = LEVELS[level]
        require(shown == readings(prior) and completion == record,
                f"{robot}: wrong assembly progress for level {level}: {shown}, {completion}")
        if robot != step["robot"] or "expiry" in step:
            return
        # A retained number in the web editor cannot by itself restore an old reading.
        segment = rows[step.get("disconnect", step["before"]):]
        if "disconnect" in step:
            context = [r for r in segment if r["kind"] == "connect" and r["clientId"] == str(robot)]
        elif steps[-2]["round"] != step["round"]:
            if not view["gameSummary"].startswith(f"局号 {step['round']} / 3"):
                return
            context = [r for r in publications(segment, "GameStatus", robot) if game(r) == step["round"]]
        else:
            context = [r for r in publications(segment, STATIC, robot) if static_fields(r["hex"])["robot_id"] == robot]
        reports = publications(segment[segment.index(context[0]):], LOGISTICS, robot) if context else []
        require(any(r["hex"] == wire(level) for r in reports),
                f"{step['name']}: old assembly progress visible before redelivery to {robot}")

    async def observe(window, name, values=EMPTY, freshness="未收到", **other):
        if name.endswith("-resubscribed"):
            transition(window, await panel(window, name, values, freshness, **other))
            return
        active = freshness != "身份不符" and other.get("connection") != "等待重连"
        level = levels[TEAM[seats[window]]]
        prior, record = LEVELS[level][1:] if active else (PRIOR_HIDDEN, "—")
        await panel(window, name, values, freshness, time_limit=LIMIT[second] if active else "—",
                    prerequisites=prior, completion=record, **other)

    class SuccessPanel(CorePanel):
        async def snapshot(self, window):
            view, status, values = await super().snapshot(window)
            transition(window, view)
            return view, status, values

    core = SuccessPanel(observe)
    run = core.steps(submit, state, windows, broker, rows, steps)

    async def sample(name, *args, **kwargs):
        step = await run(name, *args, **kwargs)
        record_state(await state(), step, levels, second)

    async def edit(name, *, team=None, level=None, elapsed=None):
        nonlocal second
        previous = steps[-1]
        step = {key: previous[key] for key in ("robot", "round", "wire", "saved", "generation")}
        robot = step["robot"]
        if team is None:
            second = elapsed
            options = dict(action="clock", stage=4, second=second, remaining=300)
        else:
            levels[team] = level
            options = dict(action="logistics", team=team, level=level)
        print(f"Checking {name}", flush=True)
        step.update(name=name, before=len(rows), **options)
        steps.append(step)
        await submit("techCore-live", dict(step=name, robot=robot, round=step["round"], sample=step["saved"], **options))
        record_state(await state(), step, levels, second)
        step["settled"] = len(rows)
        await inspect_wire(rows, step, 1, TOPIC, HEAVY.robots)
        async with asyncio.TaskGroup() as group:
            for seat, window in windows.items():
                group.create_task(core.read_window(window, seat, step, False))
        await HEAVY.capture(windows[robot], name)
        step["end"] = len(rows)

    # Change the opponent across the completion boundary without changing our own record.
    for robot, report, elapsed, opponent, other in ((1, RED, 59, "blue", 4), (101, ALTERNATE, 180, "red", 3)):
        side = TEAM[robot]
        await sample(side + "-opening", robot=robot if robot == 101 else None)
        await sample(side + "-saved", report, count=2)
        await edit(side + "-clock", elapsed=elapsed)
        await edit(side + "-opponent", team=opponent, level=other)
        # Correct 3 → 4 → 3 without changing the prerequisites. Reconnect with a completed record.
        for i, value in enumerate((2, 4, 1, 0, 3, 4, 3, 5, 2, 4294967295, 4)):
            await edit(f"{side}-{i}-{value}", team=side, level=value)
        await sample(side + "-reconnect", reconnect=True)
        await sample(side + "-fresh", report, count=2)
        await windows[robot].action("competitionActionButton")
        await observe(windows[robot], side + "-read-only", core.text[report[1]], "已收到",
                      actionFeedbackLabel="重装席.*尚未开放")
    await sample("red-restored", robot=1)
    await sample("blue-restored", robot=101)
    # Changing the round clears the core samples. Logistics inputs stay in the editor.
    before = len(rows)
    await wait_for(lambda: publications(rows[before:], LOGISTICS, 101))
    with observe_round_reset(broker.sessions["101"][1]) as timing:
        await sample("blue-round-two", next_round=True)
    steps[-1]["resetTiming"] = timing
    await sample("blue-new", RED)
    await edit("blue-correction", team="blue", level=3)
    await sample("red-round-two", robot=1)
    await sample("red-new", ALTERNATE)
    await edit("red-correction", team="red", level=4)
    await sample("red-core-expired", expire=True)
    steps[-1]["stopping"] = len(rows)


def check_logistics(rows, steps, dest):
    # Check edits between ticks as well. Once the new value appears the old one
    # must not return, even while the form is still waiting for its response.
    previous = wire(1)
    for i, step in enumerate(steps):
        owner, name = step["robot"], step["name"]
        expected = wire(step["logistics"][TEAM[owner] + "_tech_level"])
        start = step["before"] if i else 0
        end = steps[i + 1]["before"] if i + 1 < len(steps) else len(rows)
        moving = publications(rows[start:step["clock"]], LOGISTICS, dest)
        first = next((j for j, row in enumerate(moving) if row["hex"] == expected), len(moving))
        stable = rows[step["clock"]:end]
        settled = publications(stable, LOGISTICS, dest)
        require(all(r["hex"] == previous for r in moving[:first])
                and all(r["hex"] == expected for r in moving[first:] + settled), f"{dest}: wrong level at {name}")
        previous = expected

        # Record an entire fresh cycle for each action on the source and both
        # subscribers. Reconnect can deliver an identity before the first clock.
        interval = rows[step["clock"]:step["end"]]
        identities = publications(interval, STATIC, dest)
        reports = publications(interval, LOGISTICS, dest)
        require(identities and all(static_fields(r["hex"])["robot_id"] == owner for r in identities)
                and any(r["at"] >= identities[0]["at"] for r in reports), f"{dest}: missing fresh tick at {name}")
        game_fields = {None: "280030ac0238004000", 59: "280430ac02383b4001", 180: "280430ac0238b4014001"}
        clock = f"08{step['round']:02x}100318002000{game_fields[step['second']]}48ff0150ff01"
        clocks = publications(interval, "GameStatus", dest)
        require(clocks and all(r["hex"] == clock for r in clocks), f"{dest}: clock changed at {name}")
    packets = publications(rows, LOGISTICS, dest)
    require(all(r["qos"] == 1 and not r["retain"] for r in packets), f"{dest}: invalid logistics delivery")
    return packets


def check_deliveries(rows, steps, robot):
    # Match by broker ordering, including duplicate wire values. Every 1 Hz
    # publication while subscribed must reach this seat before the next tick.
    drop = next(s["disconnect"] for s in steps if s["robot"] == robot and "disconnect" in s)
    request = current = None
    subscribed = False
    expected, delivered = set(), set()
    for i, row in enumerate(rows):
        if i == drop:
            subscribed = False
        kind = row["kind"]
        if kind == "client-publish" and row["topic"] == LOGISTICS:
            current = i
            if subscribed and i < steps[-1]["stopping"]:
                expected.add(i)
        if row["clientId"] != str(robot):
            continue
        if kind == "connect":
            subscribed, request = False, None
        elif kind == "subscribe" and any(topic == LOGISTICS for topic, _ in row["topics"]):
            request = row["id"]
        elif kind == "suback" and row["id"] == request:
            subscribed = True
        elif kind == "broker-publish" and row["topic"] == LOGISTICS:
            require(current is not None and current not in delivered and row["hex"] == rows[current]["hex"],
                    f"{robot}: duplicate or unmatched delivery at {i}")
            delivered.add(current)
    require(expected and expected <= delivered, f"{robot}: missed subscribed ticks {expected - delivered}")
    return len(expected)


def check_reset(rows, step):
    # Require a real UI observation between the round change and redelivery.
    robot = step["robot"]
    start = step["before"]
    tick = next(i for i in range(start, step["end"]) if rows[i]["kind"] == "broker-publish"
                and rows[i]["clientId"] == str(robot) and rows[i]["topic"] == "GameStatus"
                and game(rows[i]) == step["round"])
    delivery = next(i for i in range(tick, step["end"]) if rows[i]["kind"] == "broker-publish"
                    and rows[i]["clientId"] == str(robot) and rows[i]["topic"] == LOGISTICS)
    delay = step["resetTiming"].get("delaySeconds")
    require(delay is not None and 0 <= delay <= .8, f"{robot}: no controlled round observation")
    waiting = [v for v in step["prerequisiteSamples"] if v["robot"] == robot and tick < v["end"] <= delivery
               and v["game"].startswith(f"局号 {step['round']} / 3") and v["identity"] == f"ID {robot} · 重装"]
    require(step["logistics"][TEAM[robot] + "_tech_level"] == 4 and waiting
            and all(tuple(v["values"]) == readings(PRIOR_UNKNOWN) and v["completion"] == "未知" for v in waiting),
            f"{robot}: no confirmed reset before the first new-round logistics delivery")
    return len(waiting)


def check(rows, steps, result, *, robots):
    check_streams(rows, steps, result, TOPIC, robots)
    require(not publications(rows, "AssemblyCommand") and not publications(rows, "Event"),
            "editing logistics generated a command or event")
    result["contextChecks"] = {str(dest or "source"): check_context(rows, steps, dest)
                               for dest in (None, *robots)}
    edits = [s for s in steps if s["action"] == "logistics"]
    for team in TEAM.values():
        own = [s["level"] for s in edits if s["team"] == TEAM[s["robot"]] == team]
        require(set(own) == set(LEVELS) and any(own[i:i + 3] == [3, 4, 3] for i in range(len(own) - 2))
                and any(s["team"] == team and TEAM[s["robot"]] != team for s in edits),
                f"{team}: missing logistics edits")
    result["logisticsEdits"] = len(edits)
    sent = check_logistics(rows, steps, None)
    gaps = [b["at"] - a["at"] for a, b in zip(sent, sent[1:])]
    # The simulator may defer one tick until the new round has been published.
    change = next(s for s in steps if s["name"] == "blue-round-two")
    result["resetObservations"] = check_reset(rows, change)
    interval = publications(rows[change["before"]:change["end"]], LOGISTICS)
    require(gaps and all(.8 <= gap <= (2.2 if b in interval else 1.2) for gap, b in zip(gaps, sent[1:])),
            f"unexpected logistics cadence {gaps}")
    logistics = result["logistics"] = dict(published=len(sent), minGap=min(gaps), maxGap=max(gaps))
    for robot in robots:
        packets = check_logistics(rows, steps, robot)
        confirmed = check_sessions(rows, robot, LOGISTICS, HEAVY.topics)
        require(len(packets) == confirmed, f"{robot}: missing logistics acknowledgements")
        logistics[str(robot)] = dict(delivered=len(packets), confirmed=confirmed,
                                     subscribed=check_deliveries(rows, steps, robot))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    run_publication_check("AT-008/014/015/018/046/047/057/062–065", "assembly-prerequisite-live",
                          partial(run_readonly, configuration=args.configuration, pair=HEAVY, topic=TOPIC,
                                  exercise=exercise, check=check,
                                  panel=partial(panel, time_limit="—", prerequisites=PRIOR_HIDDEN, completion="—")))
