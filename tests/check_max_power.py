"""AT-019: verify power, buffer energy and the raw chassis limit in Edge, MQTT and both Qt seats."""
from check_hevc_decode import json_file
from check_max_heat import intervals, pattern, static_pattern
from check_mqtt_receive import require
from check_outpost_stopped import simulator_page
from check_robot_injury import until_packets
from check_robot_module_status import console_service
from simulator.protocol.rm27_base_pb2 import GameStatus, RobotDynamicStatus
from static_limits import DYNAMIC, STATIC, check_closed, limit_window, run_limit_check, static_fields


def power_pattern(watts):
    return pattern("最大功率", None if watts is None else f"{watts} W")


def buffer_pattern(joules):
    return pattern("最大缓冲能量", None if joules is None else f"{joules} J")


def limits(watts, joules, chassis):
    raw = "—" if chassis is None else chassis
    return power_pattern(watts) + r"\s+" + buffer_pattern(joules) + rf"\s+最大底盘能量\s+{raw}(?=\r?\n|$)"


def static_readings(fields):
    return (static_pattern(fields["max_heat"], format(fields["heat_cooldown_rate"], "g")) + r"\s+"
            + limits(fields.get("max_power"), fields.get("max_buffer_energy"), fields.get("max_chassis_energy")))


def dynamic_readings(wire):
    sample = RobotDynamicStatus.FromString(bytes.fromhex(wire))
    require(sample.reserved == 0, "Static energy leaked into reserved dynamic field 4")
    return tuple(getattr(sample, key) if sample.HasField(key) else None
                 for key in ("current_heat", "current_buffer_energy"))


async def verify_seat(robot, configuration, directory, broker, port, packets):
    waiting = {"connectionValue": "^订阅就绪$", "staticSummary": "尚未收到本会话的数据",
               "dynamicSummary": "尚未收到本会话的数据"}
    steps = []

    async def received(start, topic, matches=lambda _: True):
        rows = await until_packets(packets, start, topic, matches, client_id=str(robot))
        return rows[0]["hex"]

    async def inject(wire):
        start = len(packets)
        await broker.internal_message_broadcast(STATIC, bytes.fromhex(wire), qos=0)
        await received(start, STATIC, lambda data: data == wire)
        steps.append({"injected": STATIC, "wire": wire})

    async with limit_window(robot, configuration, directory, port) as window:
        await window.observe("waiting for matching identity", **waiting)
        async with console_service(port) as (url, command, state):
            await command("set_current_robot", robot_id=robot)
            async with simulator_page(url, directory, robot, True) as browser:
                start = len(packets)
                wire = await received(start, STATIC, lambda data: static_fields(data).get("robot_id") == robot)
                opening = static_fields(wire)
                require(opening.get("max_power") == 45 and opening.get("max_buffer_energy") == 60
                        and "max_chassis_energy" not in opening,
                        f"Unexpected opening limits: {opening}")
                await browser("max-power", {"expected": 45})
                await browser("max-buffer-energy", {"expected": 60})
                await browser("max-chassis-energy", {"expected": None})
                await received(start, DYNAMIC, lambda data: dynamic_readings(data) == (0, 60))
                await window.observe("opening infantry limits", staticSummary=static_readings(opening),
                                     dynamicSummary=r"当前缓冲能量\s+60 J\s")
                # Non-default samples make unintended resets or swaps of adjacent fields observable.
                await browser("current-buffer-energy", {"joules": 27})
                await received(len(packets), DYNAMIC, lambda data: dynamic_readings(data) == (0, 27))
                await command("send_robot_static_status", max_heat=91, heat_cooldown_rate=12.375,
                              max_buffer_energy=53, max_chassis_energy=137)
                await command("send_robot_dynamic_status", current_heat=65.625)
                saved = {**opening, "max_heat": 91, "heat_cooldown_rate": 12.375,
                         "max_buffer_energy": 53, "max_chassis_energy": 137}
                await received(len(packets), DYNAMIC, lambda data: dynamic_readings(data) == (65.625, 27))
                stable = len(packets)

                async def check_saved(field, label, value, *, reset=False, **options):
                    await browser(field.replace("_", "-"), {"expected": value, **options})
                    if reset:
                        require(opening.get(field) == value, f"Unexpected opening value for {field}")
                    elif value is None:
                        del saved[field]
                    else:
                        saved[field] = value
                    expected = opening if reset else saved
                    snapshot = await state()
                    require(snapshot["robotStaticStatus"] == expected, f"{label}: unexpected static fields")
                    cursor = len(packets)
                    static = await received(cursor, STATIC)
                    dynamic = await received(cursor, DYNAMIC)
                    require(static_fields(static) == expected, f"{label}: wrong static report: {static}")
                    heat, energy = (0, 60) if reset else (65.625, 27)
                    require(dynamic_readings(dynamic) == (heat, energy), f"{label}: changed dynamic report")
                    await window.observe(label, staticSummary=static_readings(expected),
                                         dynamicSummary=pattern("当前热量", heat) + rf"[\s\S]*当前缓冲能量\s+{energy} J\s")
                    steps.append({"check": label, field: value, STATIC: static, DYNAMIC: dynamic})
                    json_file(directory / "steps.json", steps)

                # Test field 13 below the current 27 J as well as above it.
                for field, first, corrected, next_value, round_no in (
                        ("max_power", 75, 65, 80, 2), ("max_buffer_energy", 19, 47, 52, 3),
                        ("max_chassis_energy", 300, 91, 138, 1)):
                    await check_saved(field, f"edit only {field}", first, edit=str(first))
                    await check_saved(field, f"{field} explicit zero", 0, edit="0", capture="zero")
                    await check_saved(field, f"omit {field}", None, edit="", capture="omitted")
                    await check_saved(field, f"{field} uint32 maximum", 4294967295, edit="4294967295", capture="maximum")
                    for bad in ("-1", "1.5", "1e2", "4294967296", "abc"):
                        await check_saved(field, f"{field} reject {bad}", 4294967295, edit=bad, invalid=True)
                    await check_saved(field, f"correct {field}", corrected, edit=str(corrected))
                    await check_saved(field, f"discard {field} draft on round edit", corrected, round=round_no)
                    await check_saved(field, f"fresh {field} after round change", next_value, edit=str(next_value))
                reports = [p for p in packets[stable:] if p["kind"] == "broker-publish"
                           and p["clientId"] == str(robot) and p["topic"] == DYNAMIC]
                require(reports and all(dynamic_readings(p["hex"]) == (65.625, 27) for p in reports),
                        "Editing static limits changed dynamic heat or buffer energy")
                await command("set_match_stage", stage=5)
                new_round = len(packets)
                await command("start")
                await received(new_round, "GameStatus",
                               lambda data: GameStatus.FromString(bytes.fromhex(data)).current_round == 2)
                await check_saved("max_chassis_energy", "next round restores opening samples", None, reset=True)
                stat = intervals(packets[start:], STATIC)
                dyn = intervals(packets[start:], DYNAMIC)
                require(len(stat) >= 10 and all(.75 <= sec <= 1.5 for sec in stat), f"Static timing: {stat}")
                require(len(dyn) >= 100 and .095 <= sum(dyn) / len(dyn) <= .105, f"Dynamic timing: {dyn}")

        check_closed(int(url.rsplit(":", 1)[-1]))
        await window.observe("both streams stale", connectionValue="^订阅就绪$",
                             staticSummary="数据已过期", dynamicSummary="数据已过期")
        identity = {3: "20032803", 103: "20672803"}[robot]
        for suffix, watts in (("6000", 0), ("", None), ("602d", 45)):
            await inject(identity + suffix)
            await window.observe(f"literal power {watts}", staticSummary=power_pattern(watts))
        for bad, reason in (("620101", "第 12 字段"), ("6080", "格式错误"),
                            ("6080808080106001", "第 12 字段")):
            await inject(identity + bad)
            await window.observe(f"reject {bad}", staticSummary=power_pattern(45),
                                 diagnosticLabel=rf"RobotStaticStatus.*坏包.*{reason}")
        await inject(identity + "6001604b")
        await window.observe("last valid power wins", staticSummary=power_pattern(75))

        for suffix, joules in (("6800", 0), ("", None), ("683c", 60)):
            await inject(identity + "604b" + suffix + "708901")
            await window.observe(f"literal buffer limit {joules}", staticSummary=limits(75, joules, 137))
        for bad, reason in (("6a0101", "第 13 字段"), ("6880", "格式错误"),
                            ("6880808080106801", "第 13 字段")):
            await inject(identity + "6001" + bad)
            await window.observe(f"reject {bad}", staticSummary=limits(75, 60, 137),
                                 diagnosticLabel=rf"RobotStaticStatus.*坏包.*{reason}")
        await inject(identity + "604b68016813708901")
        await window.observe("last valid buffer limit wins", staticSummary=limits(75, 19, 137))

        for suffix, raw in (("7000", 0), ("", None), ("70ac02", 300)):
            await inject(identity + "60506834" + suffix)
            await window.observe(f"literal chassis limit {raw}", staticSummary=limits(80, 52, raw))
        for bad, reason in (("720101", "第 14 字段"), ("7080", "格式错误"),
                            ("7080808080107001", "第 14 字段")):
            await inject(identity + "60016801" + bad)
            await window.observe(f"reject {bad}", staticSummary=limits(80, 52, 300),
                                 diagnosticLabel=rf"RobotStaticStatus.*坏包.*{reason}")
        await inject(identity + "605068347000705b")
        await window.observe("last valid chassis limit wins", staticSummary=limits(80, 52, 91))
        await inject({3: "2067", 103: "2003"}[robot] + "600168017001")
        await window.observe("wrong identity clears limits", staticSummary="静态报文|尚未收到本会话的数据")
        await inject(identity + "6041682f708901")
        await window.observe("matched again", staticSummary=limits(65, 47, 137))
        await broker._sessions[str(robot)][1].writer.close()
        await window.observe("resubscribed without old limits", **waiting)
        await inject(identity + "602d683c")
        await window.observe("new session omits chassis limit", staticSummary=limits(45, 60, None))
        await inject(identity + "602d683c7000")
        await window.observe("new session explicit zero", staticSummary=limits(45, 60, 0))
        await window.action("stopButton")
        await window.observe("stopped", **{**waiting, "connectionValue": "^已停止$"})

    json_file(directory / "steps.json", steps)
    return {"wireAndStateChecks": len(steps), "staticIntervalsSeconds": stat, "dynamicIntervalsSeconds": dyn,
            "unchangedDynamicReports": len(reports),
            "windowObservations": len((directory / "window.jsonl").read_text(encoding="utf-8").splitlines())}


if __name__ == "__main__":
    run_limit_check("max-power", __doc__, verify_seat, (STATIC, DYNAMIC))
