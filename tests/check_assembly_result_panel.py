"""AT-008/011/014/015/025/046/047/057/060. Event 15 in the two heavy workbenches."""
import argparse
from functools import partial
import json
import re

from check_mqtt_receive import HEAVY_TOPICS, require
from check_outpost_stopped import ASSEMBLY_RESULTS, HEAVY_BUFFER
from check_sentry_status_receive import check_packets
from check_tech_core_motion_state_panel import (
    FULL, FULL_WIRE, PRIOR_ALL, PRIOR_HIDDEN, check_seat, live, panel,
)
from simulator_publications import run_publication_check


# §2.2.7. Use the same fixed wire fixtures as the infantry notice check.
WIRES = tuple(row[2] for row in ASSEMBLY_RESULTS)
ENTRY = HEAVY_BUFFER[2]
INVALID = (
    ("120130", "缺少事件编号"),
    ("080f", "装配结果事件缺少 param"),
    ("080f1200", '装配结果事件.*""'),
    ("080f120139", '装配结果事件.*"9"'),
    ("080f1201321002", "param 类型错误"),
    ("0a00080f120130", "event_id 类型错误"),
    ("080f1201300a00", "event_id 类型错误"),
    ("080f120233", "Protobuf"),
)


def result(code):
    text = ASSEMBLY_RESULTS[code][3].removeprefix("装配结果 · ")
    return "^" + re.escape(text) + "$"


async def hidden(window, label, **kwargs):
    await panel(window, label, techCoreAssemblyResult="^—$", identityValue="^—$", EventStatus="^未收到$", **kwargs)


async def exercise(window, robot, send):
    await hidden(window, "before identification", time_limit="—", prerequisites=PRIOR_HIDDEN, completion="—")
    await send("Event", WIRES[4])
    async with live(window, robot, send) as observe:
        # live sends each event once, then a distinct clock value as an observation barrier.
        await observe("early result ignored", techCoreAssemblyResult="^未收到$", EventStatus="^未收到$")
        await observe("buffer entry alone", once=(("Event", ENTRY),), techCoreAssemblyResult="^未收到$",
                      EventStatus="^已收到$")

        async def report(label, code, event=None, *, completed=False, **other):
            await observe(label, FULL_WIRE, FULL, once=(("Event", event),) if event else (),
                          logistics="1804" if completed else "1803", prerequisites=PRIOR_ALL,
                          completion="已完成" if completed else "未完成", techCoreAssemblyResult=result(code),
                          EventStatus="^已收到$", **other)

        for code, wire in enumerate(WIRES):
            await report(f"assembly result {code}", code, wire)
            if code == 7:
                await window.action("captureHeavy")
                require((window.evidence / "heavy.png").stat().st_size > 0, "missing long result capture")
        await report("same result repeated", 8, WIRES[8])
        await report("completion changes without an event", 8, completed=True)
        await report("buffer entry cannot replace result", 8, ENTRY, completed=True)
        for wire, reason in INVALID:
            await report("reject " + wire, 8, wire, completed=True, diagnosticLabel="Event.*坏包.*" + reason)
        await report("success replaces failure", 0, WIRES[0], diagnosticLabel=r"^(?!.*Event.*坏包)")
        await window.action("competitionActionButton")
        await report("result does not authorize controls", 0, actionFeedbackLabel="重装席.*尚未开放")

        await observe("result outlives periodic readings", freshness="已过期", techCoreAssemblyResult=result(0))
        await observe("identity expires", owner=None, freshness="身份已过期", techCoreAssemblyResult="^—$")
        await observe("result while unbound", owner=None, freshness="身份已过期", once=(("Event", WIRES[2]),),
                      techCoreAssemblyResult="^—$")
        await observe("renewed identity keeps earlier result", techCoreAssemblyResult=result(0))
        await observe("wrong team clears result", owner=102 - robot, freshness="身份不符",
                      once=(("Event", WIRES[1]),), techCoreAssemblyResult="^—$")
        await observe("own identity after mismatch", techCoreAssemblyResult="^未收到$", EventStatus="^未收到$")
        await observe("fresh before round change", once=(("Event", WIRES[6]),), techCoreAssemblyResult=result(6))
        await observe("new round", current_round=2, techCoreAssemblyResult="^未收到$", EventStatus="^未收到$")
        await observe("fresh before disconnect", current_round=2, once=(("Event", WIRES[7]),),
                      techCoreAssemblyResult=result(7))


async def recovery(window, robot, resumed):
    async with live(window, robot, resumed) as observe:
        await observe("renewed identity after disconnect", current_round=2, techCoreAssemblyResult="^未收到$",
                      EventStatus="^未收到$")
        await observe("fresh after reconnect", current_round=2, once=(("Event", WIRES[2]),),
                      techCoreAssemblyResult=result(2), EventStatus="^已收到$")


async def verify(folder, *, configuration):
    initial = (WIRES[4], ENTRY, *WIRES, WIRES[8], ENTRY, *(wire for wire, _ in INVALID),
               WIRES[0], WIRES[2], WIRES[1], WIRES[6], WIRES[7])
    seats = {}
    for robot in (1, 101):
        path = folder / str(robot)
        seat = await check_seat(configuration, path, robot, exercise=exercise, recovery=recovery, hidden=hidden)
        seat["coreDelivered"] = seat.pop("delivered")
        seat["eventDeliveries"] = {}
        for name, expected in (("initial", initial), ("recovery", (WIRES[2],))):
            rows = json.loads((path / f"{name}-packets.json").read_bytes())
            receipt = check_packets(rows, robot, HEAVY_TOPICS, [[(wire, 0) for wire in expected]], topic="Event")
            seat["eventDeliveries"][name] = receipt["delivered"]
        seats[str(robot)] = seat
    return {"passed": True, "configuration": configuration, "seats": seats, "clientBusinessPublishes": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    run_publication_check("AT-008/011/014/015/025/046/047/057/060", "assembly-result-panel",
                          partial(verify, **vars(args)))
