"""AT-020: compare a single optional scalar edit with its neighbors on the wire and in Qt."""
from collections.abc import Callable
from dataclasses import dataclass
from functools import partial

from check_hevc_decode import json_file
from check_max_heat import intervals
from check_mqtt_receive import require
from check_outpost_stopped import simulator_page
from check_robot_injury import until_packets
from check_robot_module_status import console_service
from simulator.protocol.rm27_base_pb2 import GameStatus, GlobalUnitStatus, RobotDynamicStatus
from static_limits import DYNAMIC, STATIC, check_closed, limit_window, run_limit_check, static_fields


def dynamic_fields(wire):
    sample = RobotDynamicStatus.FromString(bytes.fromhex(wire))
    return {field.name: value for field, value in sample.ListFields()}


@dataclass(frozen=True)
class EditCase:
    field: str
    label: str
    opening: int | bool | None
    opening_view: dict
    static_edit: dict
    dynamic_edit: dict
    draft: int | bool
    concurrent_edit: dict
    corrected: int | bool
    readings: Callable[[int | bool | None], dict[str, str]]
    check_team_counts: bool = False
    after_reset: Callable | None = None


@dataclass(frozen=True)
class WireCase:
    # Literal samples independent of the simulator encoder.
    static_suffix: str
    zero: str
    missing: str
    draft: str
    malformed: dict[str, str]
    corrected: str
    fresh: tuple[str, int | bool]


async def verify_seat(robot, configuration, directory, broker, port, packets, *, case: EditCase, wire_case: WireCase):
    form = case.field.replace("_", "-")
    boolean = isinstance(case.draft, bool)
    zero = False if boolean else 0
    waiting = {"connectionValue": "^订阅就绪$", "staticSummary": "尚未收到本会话的数据",
               "dynamicSummary": "尚未收到本会话的数据"}
    steps = []

    async def receive(start, topic, matches=lambda _: True):
        rows = await until_packets(packets, start, topic, matches, client_id=str(robot))
        return rows[0]["hex"]

    async def inject(topic, wire):
        start = len(packets)
        await broker.internal_message_broadcast(topic, bytes.fromhex(wire), qos=0)
        await receive(start, topic, lambda data: data == wire)
        steps.append({"injected": topic, "wire": wire})

    async with limit_window(robot, configuration, directory, port) as window:
        await window.observe("waiting for identity", **waiting)
        async with console_service(port) as (url, command, state):
            await command("set_current_robot", robot_id=robot)
            async with simulator_page(url, directory, robot, True) as browser:
                start = len(packets)
                opening = await state()

                async def check_opening(label):
                    await receive(len(packets), STATIC, lambda data: static_fields(data) == opening["robotStaticStatus"])
                    wire = await receive(len(packets), DYNAMIC)
                    require(dynamic_fields(wire) == opening["robotDynamicStatus"], f"{label}: wrong opening payload")
                    await browser(form, {case.label: case.opening, "read": True})
                    await window.observe(label, **case.opening_view)
                    steps.append({"check": label, DYNAMIC: wire})

                await check_opening("opening")
                if case.check_team_counts:
                    # Use a signed sentinel distinct from both unsigned dynamic counts.
                    await command("set_basic_robot_values", robot_index=opening["robotIds"].index(robot), bullets=-17)
                    unit = await receive(len(packets), "GlobalUnitStatus",
                                         lambda data: -17 in GlobalUnitStatus.FromString(bytes.fromhex(data)).robot_bullets)
                    team_counts = list(GlobalUnitStatus.FromString(bytes.fromhex(unit)).robot_bullets)
                await command("send_robot_static_status", **case.static_edit)
                await command("send_robot_dynamic_status", **case.dynamic_edit)
                await browser(form, {"draft": case.draft})
                # Updating a different field must neither erase the draft nor get lost on save.
                await command("send_robot_dynamic_status", **case.concurrent_edit)
                saved = await state()
                static = saved["robotStaticStatus"]
                dynamic = dict(saved["robotDynamicStatus"])
                require(dynamic == {**opening["robotDynamicStatus"], **case.dynamic_edit, **case.concurrent_edit},
                        "Preparing the draft unexpectedly changed a dynamic field")
                await receive(len(packets), STATIC, lambda data: static_fields(data) == static)
                await window.observe("draft not published", **case.readings(case.opening))
                stable = len(packets)
                if case.field == "current_health":
                    order = [1, 3, 4, 7, 101, 103, 104, 107]
                    if robot == 103:
                        order = order[4:] + order[:4]
                    health = dict(zip(saved["robotIds"], saved["globalUnitStatus"]["robot_health"], strict=True))

                async def check_saved(label, value, **options):
                    await browser(form, {case.label: value, **options})
                    if value is None:
                        dynamic.pop(case.field, None)
                    else:
                        dynamic[case.field] = value
                    snapshot = await state()
                    require(snapshot["robotDynamicStatus"] == dynamic, f"{label}: dynamic snapshot changed")
                    require(snapshot["robotStaticStatus"] == static, f"{label}: static snapshot changed")
                    wire = await receive(len(packets), DYNAMIC)
                    require(dynamic_fields(wire) == dynamic, f"{label}: unexpected dynamic payload {wire}")
                    readings = case.readings(value)
                    step = {"check": label, case.label: value, DYNAMIC: wire}
                    if case.field == "current_health":
                        if value is not None:
                            health[robot] = value
                        require(snapshot["globalUnitStatus"]["robot_health"] == [health[r] for r in saved["robotIds"]],
                                f"{label}: unexpected change to shared HP")
                        units = await receive(len(packets), "GlobalUnitStatus")
                        require(list(GlobalUnitStatus.FromString(bytes.fromhex(units)).robot_health)
                                == [health[r] for r in order], f"{label}: team HP changed")
                        readings["unitsSummary"] = rf"\b{robot}: {health[robot]}\s+·"
                        step["GlobalUnitStatus"] = units
                    await window.observe(label, **readings)
                    steps.append(step)
                    json_file(directory / "steps.json", steps)

                await check_saved("keep concurrent edit", case.draft, submitDraft=True, saved=case.opening,
                                  neighbors=case.concurrent_edit)
                if boolean:
                    await check_saved("explicit true", True, capture="true")
                if case.field == "current_health":
                    await check_saved("omit without changing team HP", None)
                await check_saved("explicit false" if boolean else "explicit zero", zero, capture="zero")
                await check_saved("absent", None, capture="omitted")
                await check_saved("discard draft on round edit", None, round=2)
                if boolean:
                    # Pair each bad flag with a valid edit to exercise atomic rejection.
                    revert = {key: opening["robotDynamicStatus"].get(key) for key in case.concurrent_edit}
                    for bad in (1, 2, "false", [], {}):
                        reply = await command("send_robot_dynamic_status", ok=False, **{case.field: bad, **revert})
                        require("布尔值" in reply.get("error", ""), f"Missing boolean diagnostic: {reply}")
                        await check_saved(f"reject {bad!r}", None, read=True)
                    await check_saved("reject invalid option", None, invalid="2")
                else:
                    await check_saved("uint32 maximum", 4294967295, capture="maximum")
                    for bad in ("-1", "1.5", "1e2", "4294967296", "abc"):
                        await check_saved(f"reject {bad}", 4294967295, invalid=bad)
                await check_saved("corrected", case.corrected)
                await check_saved("keep saved value on round edit", case.corrected, round=1)
                if boolean:
                    await check_saved("omit before next round", None)
                await receive(len(packets), STATIC)
                reports = [p for p in packets[stable:] if p["kind"] == "broker-publish" and p["clientId"] == str(robot)]
                fixed = [static_fields(p["hex"]) for p in reports if p["topic"] == STATIC]
                require(fixed and all(row == static for row in fixed), "Dynamic edit changed static data")
                neighbors = {k: v for k, v in dynamic.items() if k != case.field}
                samples = [dynamic_fields(p["hex"]) for p in reports if p["topic"] == DYNAMIC]
                for row in samples:
                    row.pop(case.field, None)
                    require(row == neighbors, f"Dynamic edit changed another field: {row}")
                if case.check_team_counts:
                    units = [GlobalUnitStatus.FromString(bytes.fromhex(p["hex"])) for p in reports
                             if p["topic"] == "GlobalUnitStatus"]
                    require(units and all(list(row.robot_bullets) == team_counts for row in units),
                            "Dynamic edit changed the signed team list")
                    steps.append({"check": "unchanged team counts", "counts": team_counts, "reports": len(units)})
                await command("set_match_stage", stage=5)
                await command("start")
                await receive(len(packets), "GameStatus",
                              lambda data: GameStatus.FromString(bytes.fromhex(data)).current_round == 2)
                await check_opening("normal next round")
                if case.after_reset:
                    await case.after_reset(browser, command, state, window, steps)
                team_intervals = intervals(packets[start:], "GlobalUnitStatus")
                if case.field == "current_health":
                    require(len(team_intervals) >= 8 and .95 <= sum(team_intervals) / len(team_intervals) <= 1.05,
                            f"Unexpected 1 Hz timing: {team_intervals}")
                dyn = intervals(packets[start:], DYNAMIC)
                require(len(dyn) >= 20 and .095 <= sum(dyn) / len(dyn) <= .105, f"Unexpected 10 Hz timing: {dyn}")

        check_closed(int(url.rsplit(":", 1)[-1]))
        await window.observe("stale after service stop", connectionValue="^订阅就绪$", dynamicSummary="数据已过期")
        identity = {3: "20032803", 103: "20672803"}[robot] + wire_case.static_suffix
        await inject(STATIC, identity)
        for raw, value in ((wire_case.zero, zero), (wire_case.missing, None), (wire_case.draft, case.draft)):
            await inject(DYNAMIC, raw)
            await window.observe(f"literal {value}", **case.readings(value))
        for bad, reason in wire_case.malformed.items():
            await inject(DYNAMIC, bad)
            await window.observe(f"reject {bad}", **case.readings(case.draft),
                                 diagnosticLabel=rf"RobotDynamicStatus.*坏包.*{reason}")
        await inject(DYNAMIC, wire_case.corrected)
        await window.observe("last valid occurrence wins", **case.readings(case.corrected))
        await inject(STATIC, {3: "2067", 103: "2003"}[robot])
        await window.observe("wrong identity", staticSummary="静态报文|尚未收到本会话的数据",
                             dynamicSummary=waiting["dynamicSummary"])

        async def check_unbound(label):
            await inject(DYNAMIC, wire_case.draft)
            await inject(STATIC, identity)
            await window.observe(label, staticSummary=case.readings(zero)["staticSummary"],
                                 dynamicSummary=waiting["dynamicSummary"])

        await check_unbound("matched again")
        fresh, value = wire_case.fresh
        await inject(DYNAMIC, fresh)
        await window.observe("fresh sample", **case.readings(value))
        await broker._sessions[str(robot)][1].writer.close()
        await window.observe("resubscribed", **waiting)
        await check_unbound("unbound sample ignored")
        await inject(DYNAMIC, wire_case.zero)
        await window.observe("zero on new connection", **case.readings(zero))
        await window.action("stopButton")
        await window.observe("stopped", **{**waiting, "connectionValue": "^已停止$"})

    json_file(directory / "steps.json", steps)
    return {"wireAndStateChecks": len(steps), "dynamicIntervalsSeconds": dyn,
            "teamIntervalsSeconds": team_intervals,
            "unchangedStaticReports": len(fixed), "unchangedNeighborReports": len(samples),
            "windowObservations": len((directory / "window.jsonl").read_text(encoding="utf-8").splitlines())}


def run_dynamic_check(description, case, wire_case):
    verify = partial(verify_seat, case=case, wire_case=wire_case)
    topics = (STATIC, DYNAMIC, "GlobalUnitStatus") if case.field == "current_health" or case.check_team_counts else (STATIC, DYNAMIC)
    run_limit_check(case.field.replace("_", "-"), description, verify, topics, acceptance="AT-020")
