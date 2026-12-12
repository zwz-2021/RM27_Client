"""AT-020: compare optional current buffer energy in Edge, live MQTT and both infantry windows."""
from check_hevc_decode import json_file
from check_max_heat import intervals, pattern
from check_max_power import limits
from check_mqtt_receive import require
from check_outpost_stopped import simulator_page
from check_robot_injury import until_packets
from check_robot_module_status import console_service
from simulator.protocol.rm27_base_pb2 import GameStatus, RobotDynamicStatus
from static_limits import DYNAMIC, STATIC, check_closed, limit_window, run_limit_check, static_fields


def dynamic_fields(wire):
    sample = RobotDynamicStatus.FromString(bytes.fromhex(wire))
    return {field.name: value for field, value in sample.ListFields()}


def energy_pattern(joules):
    text = "—" if joules is None else f"{joules} J"
    return rf"当前缓冲能量\s+{text}(?=\r?\n|$)"


async def verify_seat(robot, configuration, directory, broker, port, packets):
    waiting = {"connectionValue": "^订阅就绪$", "staticSummary": "尚未收到本会话的数据",
               "dynamicSummary": "尚未收到本会话的数据"}
    steps = []

    async def received(start, topic, matches=lambda _: True):
        rows = await until_packets(packets, start, topic, matches, client_id=str(robot))
        return rows[0]["hex"]

    async def inject(topic, wire):
        start = len(packets)
        await broker.internal_message_broadcast(topic, bytes.fromhex(wire), qos=0)
        await received(start, topic, lambda data: data == wire)
        steps.append({"injected": topic, "wire": wire})

    async with limit_window(robot, configuration, directory, port) as window:
        await window.observe("waiting for identity", **waiting)
        async with console_service(port) as (url, command, state):
            await command("set_current_robot", robot_id=robot)
            async with simulator_page(url, directory, robot, True) as browser:
                start = len(packets)
                await received(start, STATIC, lambda wire: static_fields(wire).get("robot_id") == robot)
                await browser("current-buffer-energy", {"joules": 60, "read": True})
                await window.observe("opening", staticSummary=limits(45, 60, None), dynamicSummary=energy_pattern(60))
                opening = await state()
                await command("send_robot_static_status", max_power=80, max_buffer_energy=52, max_chassis_energy=137)
                await command("send_robot_dynamic_status", current_experience=17, current_heat=12.5)
                # A concurrent edit to heat must neither erase the draft nor be overwritten on save.
                await browser("current-buffer-energy", {"draft": "300"})
                await command("send_robot_dynamic_status", current_heat=65.625)
                saved = await state()
                static = saved["robotStaticStatus"]
                dynamic = dict(saved["robotDynamicStatus"])
                require(dynamic["reserved"] == 0 and dynamic["current_experience"] == 17, "Wrong adjacent fields")
                await received(len(packets), STATIC, lambda wire: static_fields(wire) == static)
                stable = len(packets)

                async def check_saved(label, joules, **options):
                    await browser("current-buffer-energy", {"joules": joules, **options})
                    if joules is None:
                        dynamic.pop("current_buffer_energy", None)
                    else:
                        dynamic["current_buffer_energy"] = joules
                    snapshot = await state()
                    require(snapshot["robotDynamicStatus"] == dynamic, f"{label}: dynamic snapshot changed")
                    require(snapshot["robotStaticStatus"] == static, f"{label}: static snapshot changed")
                    wire = await received(len(packets), DYNAMIC)
                    require(dynamic_fields(wire) == dynamic, f"{label}: unexpected dynamic payload {wire}")
                    await window.observe(label, staticSummary=limits(80, 52, 137),
                                         dynamicSummary=pattern("当前热量", 65.625) + r"[\s\S]*" + energy_pattern(joules))
                    steps.append({"check": label, "joules": joules, DYNAMIC: wire})
                    json_file(directory / "steps.json", steps)

                await check_saved("above limit during a heat update", 300, submitDraft=True, heat=65.625)
                await check_saved("explicit zero", 0, capture="zero")
                await check_saved("absent", None, capture="omitted")
                await check_saved("discard draft after round change", None, round=2)
                await check_saved("uint32 maximum", 4294967295, capture="maximum")
                for bad in ("-1", "1.5", "1e2", "4294967296", "abc"):
                    await check_saved(f"reject {bad}", 4294967295, invalid=bad)
                await check_saved("corrected", 27)
                await check_saved("keep saved value on round edit", 27, round=1)
                await received(len(packets), STATIC)
                reports = [p for p in packets[stable:] if p["kind"] == "broker-publish"
                           and p["clientId"] == str(robot)]
                fixed = [static_fields(p["hex"]) for p in reports if p["topic"] == STATIC]
                require(fixed and all(row == static for row in fixed), "Dynamic edits changed a static limit")
                neighbors = {k: v for k, v in dynamic.items() if k != "current_buffer_energy"}
                samples = [dynamic_fields(p["hex"]) for p in reports if p["topic"] == DYNAMIC]
                for row in samples:
                    row.pop("current_buffer_energy", None)
                    require(row == neighbors, f"Unexpected change to adjacent dynamic fields: {row}")
                await command("set_match_stage", stage=5)
                next_round = len(packets)
                await command("start")
                await received(next_round, "GameStatus",
                               lambda data: GameStatus.FromString(bytes.fromhex(data)).current_round == 2)
                await received(next_round, DYNAMIC, lambda wire: dynamic_fields(wire) == opening["robotDynamicStatus"])
                await browser("current-buffer-energy", {"joules": 60, "read": True})
                await window.observe("normal next round", staticSummary=limits(45, 60, None),
                                     dynamicSummary=energy_pattern(60))
                dyn = intervals(packets[start:], DYNAMIC)
                require(len(dyn) >= 20 and .095 <= sum(dyn) / len(dyn) <= .105, f"Unexpected 10 Hz timing: {dyn}")

        check_closed(int(url.rsplit(":", 1)[-1]))
        await window.observe("stale after service stop", connectionValue="^订阅就绪$", dynamicSummary="数据已过期")
        identity = {3: "20032803", 103: "20672803"}[robot] + "60506834708901"
        await inject(STATIC, identity)
        for suffix, joules in (("2800", 0), ("", None), ("28ac02", 300)):
            await inject(DYNAMIC, "2000" + suffix + "3011")
            await window.observe(f"literal {joules}", dynamicSummary=energy_pattern(joules))
        for bad, reason in (("2a0101", "第 5 字段"), ("2880", "格式错误"), ("2880808080102801", "第 5 字段")):
            await inject(DYNAMIC, "2801" + bad)
            await window.observe(f"reject {bad}", dynamicSummary=energy_pattern(300),
                                 diagnosticLabel=rf"RobotDynamicStatus.*坏包.*{reason}")
        await inject(DYNAMIC, "2800281b")
        await window.observe("last valid energy wins", dynamicSummary=energy_pattern(27))
        await inject(STATIC, {3: "2067", 103: "2003"}[robot])
        await window.observe("wrong identity", staticSummary="静态报文|尚未收到本会话的数据",
                             dynamicSummary=waiting["dynamicSummary"])
        await inject(DYNAMIC, "2801")
        await inject(STATIC, identity)
        await window.observe("matched again", staticSummary=limits(80, 52, 137), dynamicSummary=waiting["dynamicSummary"])
        await inject(DYNAMIC, "2813")
        await window.observe("fresh energy", dynamicSummary=energy_pattern(19))
        await broker._sessions[str(robot)][1].writer.close()
        await window.observe("resubscribed", **waiting)
        await inject(DYNAMIC, "2801")
        await inject(STATIC, identity)
        await window.observe("unbound energy ignored", staticSummary=limits(80, 52, 137),
                             dynamicSummary=waiting["dynamicSummary"])
        await inject(DYNAMIC, "2800")
        await window.observe("zero on new connection", dynamicSummary=energy_pattern(0))
        await window.action("stopButton")
        await window.observe("stopped", **{**waiting, "connectionValue": "^已停止$"})

    json_file(directory / "steps.json", steps)
    return {"wireAndStateChecks": len(steps), "dynamicIntervalsSeconds": dyn,
            "unchangedStaticReports": len(fixed), "unchangedNeighborReports": len(samples),
            "windowObservations": len((directory / "window.jsonl").read_text(encoding="utf-8").splitlines())}


if __name__ == "__main__":
    run_limit_check("current-buffer-energy", __doc__, verify_seat, (STATIC, DYNAMIC), acceptance="AT-020")
