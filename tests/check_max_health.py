"""AT-019: verify static max_health independently of current and team HP, on both Qt seats."""
from check_hevc_decode import json_file
from check_mqtt_receive import require
from check_outpost_stopped import simulator_page
from check_robot_injury import until_packets
from check_robot_module_status import console_service
from simulator.protocol.rm27_base_pb2 import GameStatus, GlobalUnitStatus, RobotDynamicStatus
from static_limits import DYNAMIC, STATIC, check_closed, limit_window, run_limit_check, static_fields


UNITS = "GlobalUnitStatus"


def limit_pattern(limit):
    value = "—" if limit is None else f"{limit} 点"
    return rf"血量上限\s+{value}\s+·"


async def verify_seat(robot, configuration, directory, broker, port, packets):
    client_id = str(robot)
    waiting = {"connectionValue": "^订阅就绪$", "staticSummary": "尚未收到本会话的数据", "healthValue": "^—$"}
    steps = []

    async def received(start, topic, matches):
        result = await until_packets(packets, start, topic, matches, client_id=client_id)
        return result[0]["hex"]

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
                require(initial.get("max_health") == 200, f"Wrong default infantry limit: {initial}")
                await browser("max-health", {"expected": 200})
                await window.observe("default infantry HP", staticSummary=limit_pattern(200), healthValue="^200$")
                snapshot = await state()
                index = snapshot["robotIds"].index(robot)
                await command("set_basic_robot_values", robot_index=index, health=137)

                # §2.2.4: own 1, 3, 4, 7 then opponent 1, 3, 4, 7. Check all eight positions.
                order = [1, 3, 4, 7, 101, 103, 104, 107]
                if robot == 103:
                    order = order[4:] + order[:4]
                snapshot = await state()
                hp = dict(zip(snapshot["robotIds"], snapshot["globalUnitStatus"]["robot_health"], strict=True))
                team_hp = [hp[rid] for rid in order]
                require(team_hp[1] == 137, "Current HP fixture not applied to own second slot")

                async def check_saved(label, limit, **options):
                    await browser("max-health", {"expected": limit, **options})
                    expected = {**initial, "max_health": limit}
                    if limit is None:
                        del expected["max_health"]
                    current = (await state())["robotStaticStatus"]
                    require(current == expected, f"{label}: unexpected saved fields: {current}")
                    first = len(packets)
                    static = await received(first, STATIC, lambda _: True)
                    dynamic = await received(first, DYNAMIC, lambda _: True)
                    units = await received(first, UNITS, lambda _: True)
                    require(static_fields(static) == expected, f"{label}: wrong static report: {static}")
                    require(RobotDynamicStatus.FromString(bytes.fromhex(dynamic)).current_health == 137,
                            f"{label}: static edit changed current HP")
                    require(list(GlobalUnitStatus.FromString(bytes.fromhex(units)).robot_health) == team_hp,
                            f"{label}: static edit changed the team HP list")
                    await window.observe(label, staticSummary=limit_pattern(limit), healthValue="^137$",
                                         unitsSummary=rf"\b{robot}: 137\s+·")
                    steps.append({"check": label, "limit": limit, STATIC: static, DYNAMIC: dynamic, UNITS: units})
                    json_file(directory / "steps.json", steps)

                await check_saved("only current HP changed", 200)
                await check_saved("edit limit", 275, edit="275")
                await check_saved("explicit zero", 0, edit="0", capture="zero")
                await check_saved("omit field 9", None, edit="", capture="omitted")
                await check_saved("uint32 maximum", 4294967295, edit="4294967295", capture="maximum")
                for bad in ("-1", "1.5", "4294967296"):
                    await check_saved(f"reject {bad}", 4294967295, edit=bad, invalid=True)
                await check_saved("correct the value", 225, edit="225")
                before_round = len(packets)
                await check_saved("discard draft on round change", 225, round=2)
                await received(before_round, "GameStatus", lambda data: GameStatus.FromString(bytes.fromhex(data)).current_round == 2)
                await check_saved("save in the new round", 250, edit="250")

                reports = [p["at"] for p in packets[start:] if p["kind"] == "broker-publish"
                           and p["clientId"] == client_id and p["topic"] == STATIC]
                intervals = [b - a for a, b in zip(reports, reports[1:])]
                require(len(intervals) >= 10 and all(.75 <= n <= 1.50 for n in intervals),
                        f"Expected 1 Hz while editing: {intervals}")

        check_closed(int(url.rsplit(":", 1)[-1]))
        await window.observe("no new reports", connectionValue="^订阅就绪$", staticSummary="数据已过期")

        # Stop the simulator before injecting fixed fields 4, 5 and 9. Alternate
        # diagnostic texts so an earlier rejection cannot satisfy the next check.
        identity = {3: "20032803", 103: "20672803"}[robot]
        for suffix, limit in (("4800", 0), ("", None), ("489302", 275)):
            await inject(STATIC, identity + suffix)
            await window.observe(f"literal limit {limit}", staticSummary=limit_pattern(limit))
        for bad, reason in (("4a0101", "第 9 字段"), ("4880", "格式错误"), ("488080808010", "第 9 字段")):
            await inject(STATIC, identity + bad)
            await window.observe(f"reject {bad} without replacing 275", staticSummary=limit_pattern(275),
                                 diagnosticLabel=rf"RobotStaticStatus.*坏包.*{reason}")
        await inject(STATIC, identity + "489003")
        await inject(UNITS, "5a080102030405060708")
        await inject(DYNAMIC, "08bc03")
        await window.observe("independent corrected reports", staticSummary=limit_pattern(400),
                             healthValue="^444$", unitsSummary=rf"\b{robot}: 2\s+·")
        await broker._sessions[client_id][1].writer.close()
        await window.observe("resubscribed and waiting for new reports", **waiting)
        await inject(DYNAMIC, "08bc03")
        await window.observe("unbound current HP ignored", **waiting)
        await inject(STATIC, identity + "489601")
        await window.observe("fresh report after reconnect", staticSummary=limit_pattern(150), healthValue="^—$")
        await window.action("stopButton")
        await window.observe("stop clears the sample", connectionValue="^已停止$", staticSummary="尚未收到本会话的数据")

    json_file(directory / "steps.json", steps)
    return {"wireAndStateChecks": len(steps), "intervalsSeconds": intervals,
            "windowObservations": len((directory / "window.jsonl").read_text(encoding="utf-8").splitlines())}


if __name__ == "__main__":
    run_limit_check("max-health", __doc__, verify_seat, (STATIC, DYNAMIC, UNITS))
