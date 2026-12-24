"""AT-008/011/014/015/025/046/047/057/060. Independent Events 14 and 15 in both heavy workbenches."""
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
EMPTY_ENTRY = "080e1200"
INVALID_ENTRY = (
    ("0a00080e", "event_id 类型错误"),
    ("080e12001000", "param 类型错误"),
    ("080e0a00", "event_id 类型错误"),
    ("088e80808010", "int32"),  # 2^32 + 14 must not narrow to an entry.
    ("088e80808010080e", "int32"),
    ("080e088e80808010", "int32"),
    ("080e120131", "非空参数"),
    ("080e1201", "Protobuf"),
)
INVALID = (
    ("120130", "缺少事件编号"),
    ("080f", "装配结果事件缺少 param"),
    ("080f1200", '装配结果事件.*""'),
    ("080f120139", '装配结果事件.*"9"'),
    ("080f1201321002", "param 类型错误"),
    ("0a00080f120130", "event_id 类型错误"),
    ("080f1201300a00", "event_id 类型错误"),
    ("080f120233", "Protobuf"),
    ("088f80808010120130", "int32"),
)


def result(code):
    text = ASSEMBLY_RESULTS[code][3].removeprefix("装配结果 · ")
    return "^" + re.escape(text) + "$"


async def hidden(window, label, **kwargs):
    await panel(window, label, techCoreAssemblyResult="^—$", techCoreBufferEntry="^—$",
                identityValue="^—$", EventStatus="^未收到$", **kwargs)


async def exercise(window, robot, send):
    await hidden(window, "before identification", time_limit="—", prerequisites=PRIOR_HIDDEN, completion="—")
    await send("Event", WIRES[4])
    await send("Event", ENTRY)
    async with live(window, robot, send) as observe:
        # live sends each event once, then a distinct clock value as an observation barrier.
        await observe("early result ignored", techCoreAssemblyResult="^未收到$", techCoreBufferEntry="^未收到$",
                      EventStatus="^未收到$")
        for wire, reason in INVALID_ENTRY:
            await observe("reject before entry " + wire, once=(("Event", wire),), EventStatus="^未收到$",
                          techCoreAssemblyResult="^未收到$", techCoreBufferEntry="^未收到$",
                          diagnosticLabel="Event.*坏包.*" + reason)
        await observe("buffer entry alone", once=(("Event", ENTRY),), techCoreAssemblyResult="^未收到$",
                      techCoreBufferEntry="^已收到$", EventStatus="^已收到$", diagnosticLabel=r"^(?!.*Event.*坏包)")
        await observe("same entry repeated", once=(("Event", ENTRY),), techCoreAssemblyResult="^未收到$",
                      techCoreBufferEntry="^已收到$", EventStatus="^已收到$")

        async def report(label, code, event=None, *, completed=False, **other):
            await observe(label, FULL_WIRE, FULL, once=(("Event", event),) if event else (),
                          logistics="1804" if completed else "1803", prerequisites=PRIOR_ALL,
                          completion="已完成" if completed else "未完成", techCoreAssemblyResult=result(code),
                          techCoreBufferEntry="^已收到$", EventStatus="^已收到$", **other)

        for code, wire in enumerate(WIRES):
            await report(f"assembly result {code}", code, wire)
            if code == 7:
                await window.action("captureHeavy")
                require((window.evidence / "heavy.png").stat().st_size > 0, "missing long result capture")
        await report("same result repeated", 8, WIRES[8])
        await report("completion changes without an event", 8, completed=True)
        await report("buffer entry cannot replace result", 8, ENTRY, completed=True)
        for wire, reason in INVALID + INVALID_ENTRY:
            await report("reject " + wire, 8, wire, completed=True, diagnosticLabel="Event.*坏包.*" + reason)
        await report("success replaces failure", 0, WIRES[0], diagnosticLabel=r"^(?!.*Event.*坏包)")
        await window.action("competitionActionButton")
        await report("result does not authorize controls", 0, actionFeedbackLabel="重装席.*尚未开放")

        await observe("result outlives periodic readings", freshness="已过期", techCoreAssemblyResult=result(0),
                      techCoreBufferEntry="^已收到$")
        await observe("notices outlive clock", elapsed=None, time_limit="—", freshness="已过期",
                      techCoreAssemblyResult=result(0), techCoreBufferEntry="^已收到$")
        await observe("identity expires", owner=None, freshness="身份已过期", techCoreAssemblyResult="^—$",
                      techCoreBufferEntry="^—$")
        await observe("result while unbound", owner=None, freshness="身份已过期", once=(("Event", WIRES[2]),),
                      techCoreAssemblyResult="^—$", techCoreBufferEntry="^—$")
        await observe("renewed identity keeps earlier result", techCoreAssemblyResult=result(0),
                      techCoreBufferEntry="^已收到$")
        await observe("wrong team clears result", owner=102 - robot, freshness="身份不符",
                      once=(("Event", WIRES[1]), ("Event", ENTRY)), techCoreAssemblyResult="^—$",
                      techCoreBufferEntry="^—$")
        await observe("own identity after mismatch", techCoreAssemblyResult="^未收到$", techCoreBufferEntry="^未收到$",
                      EventStatus="^未收到$")
        # Wait for expiry before injecting the late entry. A previously set flag would mask acceptance.
        await observe("identity expires without entry", owner=None, freshness="身份已过期",
                      techCoreAssemblyResult="^—$", techCoreBufferEntry="^—$")
        await observe("entry while unbound", owner=None, freshness="身份已过期", once=(("Event", ENTRY),),
                      techCoreAssemblyResult="^—$", techCoreBufferEntry="^—$")
        await observe("ignored entry stays absent", techCoreAssemblyResult="^未收到$", techCoreBufferEntry="^未收到$",
                      EventStatus="^未收到$")
        # Neither a reported 15 seconds nor an expiry outcome says we received an entry.
        await observe("expiry result without entry", FULL_WIRE, FULL, logistics="1804", prerequisites=PRIOR_ALL,
                      completion="已完成", once=(("Event", WIRES[8]),), techCoreAssemblyResult=result(8),
                      techCoreBufferEntry="^未收到$", EventStatus="^已收到$")
        await report("empty parameter entry after expiry result", 8, EMPTY_ENTRY, completed=True)
        await report("fresh before round change", 6, WIRES[6], completed=True)
        await observe("new round", current_round=2, techCoreAssemblyResult="^未收到$", techCoreBufferEntry="^未收到$",
                      EventStatus="^未收到$")
        await observe("entry before rollback", current_round=2, once=(("Event", ENTRY),),
                      techCoreAssemblyResult="^未收到$", techCoreBufferEntry="^已收到$")
        await observe("rollback clears entry", current_round=1, techCoreAssemblyResult="^未收到$",
                      techCoreBufferEntry="^未收到$", EventStatus="^未收到$")
        await observe("return to round two", current_round=2, techCoreAssemblyResult="^未收到$",
                      techCoreBufferEntry="^未收到$", EventStatus="^未收到$")
        await observe("entry before disconnect", current_round=2, once=(("Event", ENTRY),),
                      techCoreAssemblyResult="^未收到$", techCoreBufferEntry="^已收到$")
        await observe("fresh before disconnect", current_round=2, once=(("Event", WIRES[7]),),
                      techCoreAssemblyResult=result(7), techCoreBufferEntry="^已收到$")


async def recovery(window, robot, resumed):
    async with live(window, robot, resumed) as observe:
        await observe("renewed identity after disconnect", current_round=2, techCoreAssemblyResult="^未收到$",
                      techCoreBufferEntry="^未收到$", EventStatus="^未收到$")
        await observe("fresh after reconnect", current_round=2, once=(("Event", WIRES[2]),),
                      techCoreAssemblyResult=result(2), techCoreBufferEntry="^未收到$", EventStatus="^已收到$")
        await observe("fresh entry after reconnect", current_round=2, once=(("Event", ENTRY),),
                      techCoreAssemblyResult=result(2), techCoreBufferEntry="^已收到$", EventStatus="^已收到$")


async def verify(folder, *, configuration):
    initial = (WIRES[4], ENTRY, *(wire for wire, _ in INVALID_ENTRY), ENTRY, ENTRY, *WIRES, WIRES[8], ENTRY,
               *(wire for wire, _ in INVALID + INVALID_ENTRY), WIRES[0], WIRES[2], WIRES[1], ENTRY, ENTRY,
               WIRES[8], EMPTY_ENTRY, WIRES[6], ENTRY, ENTRY, WIRES[7])
    seats = {}
    for robot in (1, 101):
        path = folder / str(robot)
        seat = await check_seat(configuration, path, robot, exercise=exercise, recovery=recovery, hidden=hidden)
        seat["coreDelivered"] = seat.pop("delivered")
        seat["eventDeliveries"] = {}
        for name, expected in (("initial", initial), ("recovery", (WIRES[2], ENTRY))):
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
