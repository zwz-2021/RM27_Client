"""AT-019: verify field 12 in the browser, actual publications and both Qt seats."""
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


def static_readings(fields):
    return (static_pattern(fields["max_heat"], format(fields["heat_cooldown_rate"], "g")) + r"\s+"
            + power_pattern(fields.get("max_power")) + r"\s+"
            + pattern("最大缓冲能量", fields["max_buffer_energy"])
            + rf"\s+最大底盘能量\s+{fields['max_chassis_energy']}(?=\s|$)")


def dynamic_readings(wire):
    sample = RobotDynamicStatus.FromString(bytes.fromhex(wire))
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
                require(opening.get("max_power") == 45, f"Unexpected opening power: {opening}")
                await browser("max-power", {"expected": 45})
                await window.observe("opening infantry power", staticSummary=static_readings(opening))
                # Non-default samples make unintended resets or swaps of adjacent fields observable.
                await command("send_robot_static_status", max_heat=91, heat_cooldown_rate=12.375,
                              max_buffer_energy=53, max_chassis_energy=137)
                await command("send_robot_dynamic_status", current_heat=65.625, current_buffer_energy=27)
                saved = {**opening, "max_heat": 91, "heat_cooldown_rate": 12.375,
                         "max_buffer_energy": 53, "max_chassis_energy": 137}
                await received(len(packets), DYNAMIC, lambda data: dynamic_readings(data) == (65.625, 27))
                stable = len(packets)

                async def check_saved(label, watts, *, reset=False, **options):
                    await browser("max-power", {"expected": watts, **options})
                    expected = dict(opening if reset else saved)
                    if watts is None:
                        del expected["max_power"]
                    else:
                        expected["max_power"] = watts
                    snapshot = await state()
                    require(snapshot["robotStaticStatus"] == expected, f"{label}: unexpected static fields")
                    cursor = len(packets)
                    static = await received(cursor, STATIC)
                    dynamic = await received(cursor, DYNAMIC)
                    require(static_fields(static) == expected, f"{label}: wrong static report: {static}")
                    heat, energy = (0, 0) if reset else (65.625, 27)
                    require(dynamic_readings(dynamic) == (heat, energy), f"{label}: changed dynamic report")
                    await window.observe(label, staticSummary=static_readings(expected),
                                         dynamicSummary=pattern("当前热量", heat) + rf"[\s\S]*缓冲能量\s+{energy}\s")
                    steps.append({"check": label, "watts": watts, STATIC: static, DYNAMIC: dynamic})
                    json_file(directory / "steps.json", steps)

                await check_saved("edit only power", 75, edit="75")
                await check_saved("explicit zero", 0, edit="0", capture="zero")
                await check_saved("omit field 12", None, edit="", capture="omitted")
                await check_saved("uint32 maximum", 4294967295, edit="4294967295", capture="maximum")
                for bad in ("-1", "1.5", "1e2", "4294967296", "abc"):
                    await check_saved(f"reject {bad}", 4294967295, edit=bad, invalid=True)
                await check_saved("correct power", 65, edit="65")
                await check_saved("discard draft on round edit", 65, round=2)
                await check_saved("fresh edit after round change", 80, edit="80")
                reports = [p for p in packets[stable:] if p["kind"] == "broker-publish"
                           and p["clientId"] == str(robot) and p["topic"] == DYNAMIC]
                require(reports and all(dynamic_readings(p["hex"]) == (65.625, 27) for p in reports),
                        "Editing static power changed dynamic heat or buffer energy")
                await command("set_match_stage", stage=5)
                new_round = len(packets)
                await command("start")
                await received(new_round, "GameStatus",
                               lambda data: GameStatus.FromString(bytes.fromhex(data)).current_round == 3)
                await check_saved("next round restores opening samples", 45, reset=True)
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
        await inject({3: "2067", 103: "2003"}[robot] + "6001")
        await window.observe("wrong identity clears power", staticSummary="静态报文|尚未收到本会话的数据")
        await inject(identity + "6041")
        await window.observe("matched again", staticSummary=power_pattern(65))
        await broker._sessions[str(robot)][1].writer.close()
        await window.observe("resubscribed without old power", **waiting)
        await inject(identity + "602d")
        await window.observe("fresh power", staticSummary=power_pattern(45))
        await window.action("stopButton")
        await window.observe("stopped", **{**waiting, "connectionValue": "^已停止$"})

    json_file(directory / "steps.json", steps)
    return {"wireAndStateChecks": len(steps), "staticIntervalsSeconds": stat, "dynamicIntervalsSeconds": dyn,
            "unchangedDynamicReports": len(reports),
            "windowObservations": len((directory / "window.jsonl").read_text(encoding="utf-8").splitlines())}


if __name__ == "__main__":
    run_limit_check("max-power", __doc__, verify_seat, (STATIC, DYNAMIC))
