"""AT-019: compare optional heat limits and fractional current heat on both Qt seats."""
import re

from check_hevc_decode import json_file
from check_mqtt_receive import require
from check_outpost_stopped import simulator_page
from check_robot_injury import until_packets
from check_robot_module_status import console_service
from simulator.protocol.rm27_base_pb2 import GameStatus, RobotDynamicStatus
from static_limits import DYNAMIC, STATIC, check_closed, limit_window, run_limit_check, static_fields


def current_heat(wire):
    message = RobotDynamicStatus.FromString(bytes.fromhex(wire))
    return message.current_heat if message.HasField("current_heat") else None


def pattern(label, value):
    return rf"{label}\s+{re.escape(str(value)) if value is not None else '—'}\s+·"


def intervals(packets, topic):
    times = [p["at"] for p in packets if p["kind"] == "client-publish" and p["topic"] == topic]
    return [round(b - a, 6) for a, b in zip(times, times[1:])]


async def verify_seat(robot, configuration, directory, broker, port, packets):
    client_id = str(robot)
    waiting = {"connectionValue": "^订阅就绪$", "staticSummary": "尚未收到本会话的数据",
               "dynamicSummary": "尚未收到本会话的数据"}
    steps = []

    async def received(start, topic, matches):
        rows = await until_packets(packets, start, topic, matches, client_id=client_id)
        return rows[0]["hex"]

    async def inject(topic, wire):
        start = len(packets)
        await broker.internal_message_broadcast(topic, bytes.fromhex(wire), qos=0)
        await received(start, topic, lambda data: data == wire)
        steps.append({"injected": topic, "wire": wire})

    async with limit_window(robot, configuration, directory, port) as window:
        await window.observe("waiting for first matching status", **waiting)
        async with console_service(port) as (url, command, state):
            await command("set_current_robot", robot_id=robot)
            async with simulator_page(url, directory, robot, True) as browser:
                start = len(packets)
                wire = await received(start, STATIC, lambda data: static_fields(data).get("robot_id") == robot)
                initial = static_fields(wire)
                require(initial.get("max_heat") == 40, f"Wrong opening limit: {initial}")
                await browser("max-heat", {"expected": 40})
                await window.observe("opening sample", staticSummary=pattern("热量上限", 40),
                                     dynamicSummary=pattern("当前热量", 0))
                first = len(packets)
                await browser("current-heat", {"heat": 65.625})
                await received(first, DYNAMIC, lambda data: current_heat(data) == 65.625)
                stable = len(packets)

                async def check_saved(label, limit, heat=65.625, **options):
                    await browser("max-heat", {"expected": limit, **options})
                    expected = {**initial, "max_heat": limit}
                    if limit is None:
                        del expected["max_heat"]
                    snapshot = await state()
                    require(snapshot["robotStaticStatus"] == expected, f"{label}: unexpected static edit")
                    require(snapshot["robotDynamicStatus"]["current_heat"] == heat, f"{label}: heat changed")
                    cursor = len(packets)
                    static = await received(cursor, STATIC, lambda _: True)
                    dynamic = await received(cursor, DYNAMIC, lambda _: True)
                    require(static_fields(static) == expected, f"{label}: wrong static report: {static}")
                    require(current_heat(dynamic) == heat, f"{label}: wrong dynamic report: {dynamic}")
                    await window.observe(label, staticSummary=pattern("热量上限", limit),
                                         dynamicSummary=pattern("当前热量", heat))
                    steps.append({"check": label, "limit": limit, "heat": heat, STATIC: static, DYNAMIC: dynamic})
                    json_file(directory / "steps.json", steps)

                await check_saved("fractional heat above opening limit", 40)
                await check_saved("edit only the limit", 104, edit="104")
                await check_saved("explicit zero", 0, edit="0", capture="zero")
                await check_saved("omit field 10", None, edit="", capture="omitted")
                await check_saved("uint32 maximum", 4294967295, edit="4294967295", capture="maximum")
                for bad in ("-1", "1.5", "1e2", "4294967296"):
                    await check_saved(f"reject {bad}", 4294967295, edit=bad, invalid=True)
                await check_saved("correct after invalid input", 48, edit="48")
                await check_saved("discard draft on round edit", 48, round=2)
                await check_saved("accept a fresh draft", 56, edit="56")
                reports = [p for p in packets[stable:] if p["kind"] == "broker-publish"
                           and p["clientId"] == client_id and p["topic"] == DYNAMIC]
                require(reports and all(current_heat(p["hex"]) == 65.625 for p in reports),
                        "Dynamic heat changed during a static edit")
                await command("set_match_stage", stage=5)
                new_round = len(packets)
                await command("start")
                await received(new_round, "GameStatus", lambda data: GameStatus.FromString(bytes.fromhex(data)).current_round == 3)
                await check_saved("normal new round restores defaults", 40, heat=0)
                stat = intervals(packets[start:], STATIC)
                dyn = intervals(packets[start:], DYNAMIC)
                require(len(stat) >= 10 and all(.75 <= sec <= 1.5 for sec in stat), f"Static timing: {stat}")
                require(len(dyn) >= 100 and .095 <= sum(dyn) / len(dyn) <= .105, f"Dynamic timing: {dyn}")

        check_closed(int(url.rsplit(":", 1)[-1]))
        await window.observe("both streams stale", connectionValue="^订阅就绪$",
                             staticSummary="数据已过期", dynamicSummary="数据已过期")

        # Hand-written fields 4, 5 and 10, unrelated to the simulator's encoder.
        identity = {3: "20032803", 103: "20672803"}[robot]
        for suffix, limit in (("5000", 0), ("", None), ("5068", 104)):
            await inject(STATIC, identity + suffix)
            await window.observe(f"literal limit {limit}", staticSummary=pattern("热量上限", limit))
        for bad, reason in (("520101", "第 10 字段"), ("5080", "格式错误"), ("508080808010", "第 10 字段")):
            await inject(STATIC, identity + bad)
            await window.observe(f"reject {bad}", staticSummary=pattern("热量上限", 104),
                                 diagnosticLabel=rf"RobotStaticStatus.*坏包.*{reason}")
        await inject(STATIC, identity + "5030")
        for wire, heat in (("1500408342", 65.625), ("1500000000", 0), ("0801", None)):
            await inject(DYNAMIC, wire)
            await window.observe(f"literal heat {heat}", staticSummary=pattern("热量上限", 48),
                                 dynamicSummary=pattern("当前热量", heat))
        await inject(DYNAMIC, "1500004841")
        await inject(STATIC, {3: "2067", 103: "2003"}[robot] + "5001")
        await window.observe("wrong identity clears readings", staticSummary="静态报文|尚未收到本会话的数据",
                             dynamicSummary=waiting["dynamicSummary"])
        await inject(STATIC, identity + "5068")
        await window.observe("identity restored", staticSummary=pattern("热量上限", 104),
                             dynamicSummary=waiting["dynamicSummary"])
        await broker._sessions[client_id][1].writer.close()
        await window.observe("resubscribed without old values", **waiting)
        await inject(DYNAMIC, "1500004841")
        await window.observe("unbound heat ignored", **waiting)
        await inject(STATIC, identity + "5028")
        await window.observe("fresh static only", staticSummary=pattern("热量上限", 40),
                             dynamicSummary=waiting["dynamicSummary"])
        await inject(DYNAMIC, "1500004841")
        await window.observe("fresh dynamic", staticSummary=pattern("热量上限", 40),
                             dynamicSummary=pattern("当前热量", 12.5))
        await window.action("stopButton")
        await window.observe("stopped", **{**waiting, "connectionValue": "^已停止$"})

    json_file(directory / "steps.json", steps)
    return {"wireAndStateChecks": len(steps), "staticIntervalsSeconds": stat, "dynamicIntervalsSeconds": dyn,
            "unchangedHeatReports": len(reports),
            "windowObservations": len((directory / "window.jsonl").read_text(encoding="utf-8").splitlines())}


if __name__ == "__main__":
    run_limit_check("max-heat", __doc__, verify_seat, (STATIC, DYNAMIC))
