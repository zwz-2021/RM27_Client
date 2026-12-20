"""AT-025: verify the five most recent match notices and the latest of each kind on both infantry seats."""
import argparse
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager
from datetime import datetime
import json
import logging
import re
import sys
import traceback
import uuid

from amqtt.broker import Broker

from check_hevc_decode import json_file
from check_mqtt_receive import ROOT, INFANTRY_TOPICS, require
from check_outpost_event import (
    BLUE_BASE_CONTROLS, BLUE_CONTROLS, BLUE_OUTPOST, LARGE_RUNE, RED_BASE_CONTROLS, RED_CONTROLS, RED_OUTPOST,
    ROUND_TWO_RESULT, RUNE_RESULT, SMALL_RUNE,
)
from check_robot_injury import until_packets
from check_robot_module_status import console_service
from check_udp_receive import exclusive_udp, open_window
from simulator.protocol.rm27_base_pb2 import RobotStaticStatus


# Fixed communication PDF §2.2.7 (reader page 58). Event 12 has no parameter value.
STOPPED = "080c"
EXPLICIT_EMPTY = "080c1200"
# §2.2.7 Event 14 reports entry; it carries neither a duration nor a robot ID.
HEAVY_BUFFER = (14, None, "080e", "重装战亡临时激活，进入强制退出缓冲期")
# §2.2.7 Event 1: the eliminated robot's ID comes before the eliminating robot's ID.
RED_ELIMINATED = (1, "1,101", "08011205312c313031", "蓝方重装（101）淘汰红方重装（1）")
BLUE_ELIMINATED = (1, "101,1", "080112053130312c31", "红方重装（1）淘汰蓝方重装（101）")
# §2.2.7 Event 15: a single string digit, with no seat, round or time value.
ASSEMBLY_RESULTS = (
    (15, "0", "080f120130", "装配结果 · 成功"),
    (15, "1", "080f120131", "装配结果 · 拔出"),
    (15, "2", "080f120132", "装配结果 · 超时"),
    (15, "3", "080f120133", "装配结果 · 离开装配区过久"),
    (15, "4", "080f120134", "装配结果 · 重装战亡"),
    (15, "5", "080f120135", "装配结果 · 四级难度未满足完成协作时限"),
    (15, "6", "080f120136", "装配结果 · 主动退出"),
    (15, "7", "080f120137", "装配结果 · 完成装配但结算时未检测到有能量单元"),
    (15, "8", "080f120138", "装配结果 · 缓冲期到期，装配流程强制结束"),
)


@asynccontextmanager
async def simulator_page(url, directory, robot, enabled):
    if not enabled:
        yield None
        return
    log = directory / "browser-driver.log"
    with log.open("wb") as errors:
        driver = await asyncio.create_subprocess_exec(
            "node", str(ROOT / "tests" / "robot_status_form.cjs"), url, "--session",
            str(directory / "web.png"), str(robot), stdin=asyncio.subprocess.PIPE,
            stdout=asyncio.subprocess.PIPE, stderr=errors)
        async def expect(reply):
            line = await asyncio.wait_for(driver.stdout.readline(), 45)
            require(line.strip() == reply, f"Unexpected browser response on seat {robot}: {line!r}; see {log}")

        async def submit(form, values):
            request = json.dumps({"form": form, "values": values}) + "\n"
            driver.stdin.write(request.encode("utf-8"))
            await driver.stdin.drain()
            await expect(b"ok")

        try:
            await expect(b"ready")
            yield submit
        finally:
            driver.stdin.close()
            try:
                await asyncio.wait_for(driver.wait(), 45)
            except TimeoutError:
                driver.kill()
                await driver.wait()
                raise
        require(driver.returncode == 0, f"Browser driver failed on seat {robot}; see {log}")


async def verify(configuration, evidence, browser):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 "check_mqtt_receive.RecoveryPacketLog": {}}})
    actions = []
    deliveries = []
    completions = []
    async with AsyncExitStack() as services:
        await broker.start()
        services.push_async_callback(broker.shutdown)
        mqtt = broker._servers["default"].instance.sockets[0].getsockname()[1]
        packets = broker.plugins_manager.get_plugin("RecoveryPacketLog").packets
        services.callback(json_file, evidence / "broker.json", packets)
        url, command, state = await services.enter_async_context(console_service(mqtt))
        with exclusive_udp(0) as reservation:
            udp = reservation.getsockname()[1]

        for robot, own, opponent, enemy_name, home_destroyed, away_destroyed in (
                (3, "red", "blue", "蓝方前哨站停转", RED_OUTPOST, BLUE_OUTPOST),
                (103, "blue", "red", "红方前哨站停转", BLUE_OUTPOST, RED_OUTPOST)):
            client_id = str(robot)
            current_round = 1 if robot == 3 else 3
            await command("set_current_robot", robot_id=robot)
            if robot == 103:
                await command("set_round_config", current_round=current_round, total_rounds=5)
            directory = evidence / client_id
            directory.mkdir()
            config = directory / "infantry.json"
            title = "RM27 stopped outpost " + uuid.uuid4().hex
            json_file(config, {"mode": "simulation", "seat": "infantry", "window": {"title": title},
                               "mqtt": {"host": "127.0.0.1", "port": mqtt, "robotId": robot},
                               "video": {"bindAddress": "127.0.0.1", "port": udp}})
            first = len(packets)
            async with (simulator_page(url, directory, robot, browser) as submit,
                        open_window(config, title, configuration) as window):
                accepted = []

                async def observe(label, **other):
                    summaries = {}
                    for row, ids in (("heavyBuffer", (14,)), ("assemblyResult", (15,)), ("elimination", (1,)),
                                     ("stoppedOutpost", (12,)), ("baseArmor", (13,)), ("destroyedOutpost", (2,)),
                                     ("outpost", (5, 6)), ("base", (7, 8)), ("rune", (4,)), ("runeResult", (3,))):
                        latest = next((name for event_id, name in reversed(accepted) if event_id in ids), None)
                        summaries[row + "EventStatus"] = "已收到" if latest else "未收到"
                        summaries[row + "EventSummary"] = r"\A" + re.escape(latest or "") + r"\Z"
                    history_entries = [name for _, name in accepted]
                    history = "\n".join(history_entries[-5:]) or "未收到"
                    await window.observe(label, connectionValue="^订阅就绪$", identityValue=f"ID {robot} ·",
                                         eventHistorySummary=r"\A" + re.escape(history) + r"\Z",
                                         **summaries, **other)

                async def trigger_notice(case, step, **expected_rows):
                    event_id, param, wire, name = case
                    first = len(packets)
                    if browser and event_id == 1:
                        victim, killer = param.split(",")
                        await submit("elimination", {"victim": victim, "killer": killer, "round": current_round})
                    elif browser and event_id == 14:
                        await submit("heavy-buffer", {"round": current_round})
                    elif browser and event_id == 15:
                        await submit("assembly-result", {"param": param, "label": name.removeprefix("装配结果 · "),
                                                         "round": current_round})
                    elif browser:
                        await submit("outpost-event", {"id": event_id, "param": param})
                    else:
                        values = {} if param is None else {"param": param}
                        await command("send_event", event_id=event_id, expected_round=current_round, **values)
                    await until_packets(packets, first, "Event", lambda data: data == wire, client_id=client_id)
                    accepted.append((event_id, name))
                    await observe(step, **expected_rows)
                    deliveries.append({"seat": robot, "step": step, "wire": wire, "shown": name})

                async def complete_rune(size, expected, step):
                    first = len(packets)
                    if browser:
                        await submit("rune", {"team": own, "size": size, "action": "finish",
                                              "start": True, "arms": 7, "rings": 8.25})
                    else:
                        args = {"team": own, "rune_type": size, "expected_round": current_round}
                        await command("activate_rune", **args)
                        metrics = {"activated_arms": 7, "average_rings": "8.25"} if size == 2 else {}
                        await command("finish_activate_rune", **args, **metrics)
                    wires = [case[2] for case in expected]
                    await until_packets(packets, first, "Event", lambda _: True, len(wires), client_id=client_id)
                    await until_packets(packets, len(packets), "GameStatus", lambda _: True, client_id=client_id)
                    sent = [row for row in packets[first:] if row["kind"] == "client-publish"
                            and row["topic"] == "Event"]
                    received = [row for row in packets[first:] if row["kind"] == "broker-publish"
                                and row["clientId"] == client_id and row["topic"] == "Event"]
                    require(len(sent) == len(wires) and all(row["qos"] == 0 and not row["retain"] for row in sent),
                            f"{client_id}/{step} unexpected publish count or flags: {sent}")
                    received_wires = [row["hex"] for row in received]
                    require(received_wires == wires, f"{client_id}/{step} expected {wires}, got {received_wires}")
                    accepted.extend((event_id, name) for event_id, _, _, name in expected)
                    await observe(step)
                    completions.append({"seat": robot, "round": current_round, "size": size,
                                        "published": len(sent), "received": received_wires})

                async def submit_status(step, team, action, feedback, expected_wire, *, status=2, ok=True):
                    first = len(packets)
                    if browser:
                        await submit("outpost-status", {"step": step, "robot": robot, "team": team, "action": action,
                                                        "status": status, "feedback": feedback})
                    else:
                        if action == "stop":
                            await command("trigger_outpost_stopped", team=team, expected_round=current_round,
                                          expected_robot_id=robot, ok=ok)
                        else:
                            await command("set_outpost_status", team=team, status=status, expected_round=current_round,
                                          expected_robot_id=robot, ok=ok)
                    require((await state())["globalUnitStatus"][team + "_outpost_status"] == 2,
                            f"{team} outpost status did not change to 2")
                    # Observe the next periodic packet after the command receipt so zero-send checks
                    # also cover the broker having had a chance to deliver any queued notification.
                    await until_packets(packets, len(packets), "GameStatus", lambda _: True, client_id=client_id)
                    sent = [row for row in packets[first:] if row["kind"] == "client-publish" and row["topic"] == "Event"]
                    delivered = [row["hex"] for row in packets[first:] if row["kind"] == "broker-publish"
                                 and row["clientId"] == client_id and row["topic"] == "Event"]
                    require(delivered == expected_wire and len(sent) == len(expected_wire),
                            f"{client_id}/{step} expected {expected_wire}, got {delivered} ({len(sent)} published)")
                    require(all(row["qos"] == 0 and not row["retain"] for row in sent),
                            f"Unexpected Event publish flags: {sent}")
                    if expected_wire:
                        accepted.append((12, enemy_name))
                    await observe(step)
                    actions.append({"seat": robot, "step": step, "outpost": team, "wire": delivered})

                await until_packets(packets, first, "RobotStaticStatus", lambda wire:
                                    RobotStaticStatus.FromString(bytes.fromhex(wire)).robot_id == robot,
                                    client_id=client_id)
                await observe("matching static identity reached the seat before its first event")
                await trigger_notice(HEAVY_BUFFER, "entry into forced-exit buffer is a separate received notice")
                for wire in ("080e120131", "080e1000", "080e12001000", "080e1201"):
                    await broker.internal_message_broadcast("Event", bytes.fromhex(wire), qos=0)
                    await observe("malformed buffer entry preserves the last notice: " + wire,
                                  diagnosticLabel="Event.*坏包")
                await broker.internal_message_broadcast("Event", bytes.fromhex("080e1200"), qos=0)
                accepted.append((14, HEAVY_BUFFER[3]))
                await observe("explicit empty parameter is valid and clears the error",
                              diagnosticLabel=r"^(?!.*Event.*坏包)")
                await trigger_notice(ASSEMBLY_RESULTS[8], "buffer expiry follows entry without replacing its independent row")
                await trigger_notice(ASSEMBLY_RESULTS[0], "a present string zero is assembly success")
                for wire, cause in (("080f", "缺少 param"), ("080f120139", '"9"'),
                                    ("080f1201321002", "param 类型错误")):
                    await broker.internal_message_broadcast("Event", bytes.fromhex(wire), qos=0)
                    await observe("malformed assembly result preserves success: " + wire,
                                  diagnosticLabel="Event.*坏包.*装配结果.*" + cause)
                await trigger_notice(ASSEMBLY_RESULTS[2], "a valid timeout follows success and clears the error",
                                     diagnosticLabel=r"^(?!.*Event.*坏包)")
                for index in (1, 3, 4, 5, 6, 7, 8):
                    await trigger_notice(ASSEMBLY_RESULTS[index], f"assembly result {index} matches the protocol")
                await trigger_notice(RED_ELIMINATED, "protocol example: blue 101 eliminates red 1")
                if browser:
                    for victim, killer in (("1", ""), ("", "101")):
                        first = len(packets)
                        await submit("elimination", {"victim": victim, "killer": killer, "round": current_round})
                        await until_packets(packets, len(packets), "GameStatus", lambda _: True, client_id=client_id)
                        require(not any(row["topic"] == "Event" for row in packets[first:]
                                        if row["kind"] in ("broker-publish", "client-publish")),
                                "Incomplete elimination form published an event")
                        await observe(f"missing ID on the form ({victim},{killer}) preserves the previous notice")
                await broker.internal_message_broadcast("Event", bytes.fromhex("0801120131"), qos=0)
                await observe("a one-ID wire cannot replace the previous notice",
                              diagnosticLabel="Event.*坏包.*淘汰")
                await trigger_notice(BLUE_ELIMINATED, "the reversed IDs swap the robots and clear the bad-packet report",
                                     diagnosticLabel=r"^(?!.*Event.*坏包)")
                await trigger_notice(SMALL_RUNE, "a small-rune activation follows the two eliminations")
                await trigger_notice(RED_BASE_CONTROLS[0], "red fully controls the red base")
                await trigger_notice(LARGE_RUNE, "large rune activation follows the base notice")
                await trigger_notice(BLUE_CONTROLS[1], "red fully controls the blue outpost position")
                await trigger_notice(RED_OUTPOST, "destruction alone does not imply a stop")
                await trigger_notice(BLUE_BASE_CONTROLS[1], "blue base notice evicts only the small rune")
                await broker.internal_message_broadcast("Event", bytes.fromhex("080c120131"), qos=0)
                await observe("a valued stop is rejected before the first valid notice",
                              diagnosticLabel="Event.*坏包.*对方前哨站停转事件")
                await submit_status("own-stop", own, "stop", "己方前哨站", [])
                await submit_status("opponent-stop", opponent, "stop", "已提交事件 12", [STOPPED])
                await trigger_notice(RED_BASE_CONTROLS[1], "blue temporarily controls the red base")
                await submit_status("repeat-stop", opponent, "stop", "已处于停转状态", [])
                await submit_status("repeat-via-status", opponent, "set", "已处于停转状态", [])
                await submit_status("reject-rotation", opponent, "set", "当局不能恢复旋转", [], status=1, ok=False)
                for case in [RED_CONTROLS[2], BLUE_BASE_CONTROLS[0], RED_CONTROLS[0], away_destroyed, BLUE_CONTROLS[3],
                             RED_CONTROLS[1], BLUE_CONTROLS[0], RED_CONTROLS[3], BLUE_CONTROLS[2]]:
                    await trigger_notice(case, f"accepted notice {len(accepted) + 1} in local arrival order")
                await complete_rune(2, [RUNE_RESULT, LARGE_RUNE],
                                    "large completion places score then activation in history and updates both rows")
                await complete_rune(1, [SMALL_RUNE],
                                    "small completion adds one activation and preserves the large score")
                for wire, diagnosis in (("080c1000", "param 类型错误"), ("080c1201", "Protobuf"),
                                        ("080212023130", '"10"'), ("0805", "前哨阵地事件缺少 param"),
                                        ("0806120130", '"0"'), ("0807", "基地阵地事件缺少 param"),
                                        ("0808120133", '"3"'), ("0804", "能量机关激活事件缺少 param"),
                                        ("0804120133", '能量机关激活事件.*"3"'), ("0804120231", "Protobuf"),
                                        ("08031202372c", '"7,"'), ("08031208372c31302e303031", r'"7,10\.001"')):
                    await broker.internal_message_broadcast("Event", bytes.fromhex(wire), qos=0)
                    await observe("bad wire " + wire + " preserves the full list and all summaries",
                                  diagnosticLabel="Event.*坏包.*" + diagnosis)
                for case in (RED_OUTPOST, BLUE_CONTROLS[0], RED_BASE_CONTROLS[0]):
                    await trigger_notice(case, f"score eviction: accept {case[3]} while the score row stays visible")

                current_round += 1
                await command("set_round_config", current_round=current_round, total_rounds=5)
                accepted.clear()
                await observe("round change clears history and independent summaries")
                await trigger_notice(HEAVY_BUFFER, "a new-round entry has no previous-round assembly outcome")
                await trigger_notice(ASSEMBLY_RESULTS[0], "the new round accepts its own assembly success")
                await trigger_notice(SMALL_RUNE, "a small rune follows new-round assembly success")
                await trigger_notice(RED_ELIMINATED, "new-round elimination follows the new-round rune")
                await broker.internal_message_broadcast("Event", bytes.fromhex(ROUND_TWO_RESULT[2]), qos=0)
                accepted.append((3, ROUND_TWO_RESULT[3]))
                await observe("fresh score enters the new round without changing the small rune activation")
                await broker.internal_message_broadcast("Event", bytes.fromhex(EXPLICIT_EMPTY), qos=0)
                accepted.append((12, enemy_name))
                await observe("explicitly empty string is a valid stop in the new round")
                await submit_status("new-round-via-status", opponent, "set", "已提交事件 12", [STOPPED])

                async def receive_burst(cases, step):
                    # Do not wait for the GUI between deliveries.
                    first = len(packets)
                    wires = [case[2] for case in cases]
                    for wire in wires:
                        await broker.internal_message_broadcast("Event", bytes.fromhex(wire), qos=0)
                    rows = await until_packets(packets, first, "Event", lambda _: True, len(cases), client_id=client_id)
                    require([row["hex"] for row in rows] == wires, f"Unexpected burst delivery order for {robot}")
                    accepted.extend((event_id, text) for event_id, _, _, text in cases
                                    if text is not None)
                    await observe(step)

                stopped = (12, None, STOPPED, enemy_name)
                invalid_control = (6, "0", "0806120130", None)
                await receive_burst([home_destroyed, SMALL_RUNE, RED_BASE_CONTROLS[1], stopped, away_destroyed,
                                     BLUE_CONTROLS[3], invalid_control, LARGE_RUNE, home_destroyed,
                                     BLUE_BASE_CONTROLS[0], stopped, RED_CONTROLS[1]],
                                    "mixed burst retains rune, base and outpost notices in local arrival order")
                await receive_burst([away_destroyed, stopped, home_destroyed, stopped, away_destroyed],
                                    "latest rune, base and outpost control survive eviction from history")
                await asyncio.sleep(3.5)
                await observe("event silence preserves all five entries")
                first = len(packets)
                await broker._sessions[client_id][1].writer.close()
                accepted.clear()
                await observe("reconnect clears the non-retained history")
                require(any(row["kind"] == "connect" and row["clientId"] == client_id
                            for row in packets[first:]), f"{client_id} has not established a new MQTT connection")
                await broker.internal_message_broadcast("Event", bytes.fromhex(STOPPED), qos=0)
                accepted.append((12, enemy_name))
                await observe("omitted parameter starts this connection's first notice")
                await trigger_notice(HEAVY_BUFFER, "entry can be received again after reconnect")
                await trigger_notice(LARGE_RUNE, "new rune activation is visible after reconnect")
                await trigger_notice(BLUE_CONTROLS[0], "blue position accepts a new control notice after reconnect")
                await trigger_notice(BLUE_BASE_CONTROLS[1], "blue base accepts a new notice after reconnect")
                await trigger_notice(BLUE_ELIMINATED, "a fresh elimination is accepted after reconnect")
                await trigger_notice(ASSEMBLY_RESULTS[2], "a fresh assembly timeout is accepted after reconnect")
                await broker.internal_message_broadcast("Event", bytes.fromhex(RUNE_RESULT[2]), qos=0)
                accepted.append((3, RUNE_RESULT[3]))
                await observe("the reconnected seat accepts a fresh score")
                if robot == 3:
                    await command("set_current_robot", robot_id=103)
                    await window.observe("blue static identity clears the old red seat",
                                         eventHistorySummary="^等待本机器人身份$",
                                         heavyBufferEventStatus="等待本机器人身份", heavyBufferEventSummary="^$",
                                         assemblyResultEventStatus="等待本机器人身份", assemblyResultEventSummary="^$",
                                         eliminationEventStatus="等待本机器人身份", eliminationEventSummary="^$",
                                         runeEventStatus="等待本机器人身份", runeEventSummary="^$",
                                         runeResultEventStatus="等待本机器人身份", runeResultEventSummary="^$",
                                         baseEventStatus="等待本机器人身份", baseEventSummary="^$",
                                         stoppedOutpostEventStatus="等待本机器人身份", stoppedOutpostEventSummary="^$",
                                         outpostEventStatus="等待本机器人身份", outpostEventSummary="^$")
                    first = len(packets)
                    await broker.internal_message_broadcast("Event", bytes.fromhex(STOPPED), qos=0)
                    await broker.internal_message_broadcast("Event", bytes.fromhex(HEAVY_BUFFER[2]), qos=0)
                    await broker.internal_message_broadcast("Event", bytes.fromhex(RED_ELIMINATED[2]), qos=0)
                    await broker.internal_message_broadcast("Event", bytes.fromhex(ASSEMBLY_RESULTS[1][2]), qos=0)
                    await broker.internal_message_broadcast("Event", bytes.fromhex(RED_CONTROLS[1][2]), qos=0)
                    await broker.internal_message_broadcast("Event", bytes.fromhex(SMALL_RUNE[2]), qos=0)
                    await broker.internal_message_broadcast("Event", bytes.fromhex(ROUND_TWO_RESULT[2]), qos=0)
                    await broker.internal_message_broadcast("Event", bytes.fromhex(BLUE_BASE_CONTROLS[0][2]), qos=0)
                    await until_packets(packets, first, "Event", lambda wire: wire == BLUE_BASE_CONTROLS[0][2],
                                        client_id=client_id)
                    await window.observe("delivered stop, rune, score and control cannot populate the mismatched red seat",
                                         eventHistorySummary="^等待本机器人身份$",
                                         heavyBufferEventStatus="等待本机器人身份", heavyBufferEventSummary="^$",
                                         assemblyResultEventStatus="等待本机器人身份", assemblyResultEventSummary="^$",
                                         eliminationEventStatus="等待本机器人身份", eliminationEventSummary="^$",
                                         runeEventStatus="等待本机器人身份", runeEventSummary="^$",
                                         runeResultEventStatus="等待本机器人身份", runeResultEventSummary="^$",
                                         baseEventStatus="等待本机器人身份", baseEventSummary="^$",
                                         stoppedOutpostEventStatus="等待本机器人身份", stoppedOutpostEventSummary="^$",
                                         outpostEventStatus="等待本机器人身份", outpostEventSummary="^$")
                    await command("set_current_robot", robot_id=3)
                    accepted.clear()
                    await observe("returning red identity does not recover the blue event")
                await window.action("stopButton")
                await window.observe("manual stop clears notices and history", connectionValue="已停止",
                                     heavyBufferEventSummary="^$",
                                     assemblyResultEventSummary="^$",
                                     eliminationEventSummary="^$",
                                     stoppedOutpostEventSummary="^$", outpostEventSummary="^$",
                                     baseEventSummary="^$", runeEventSummary="^$", runeResultEventSummary="^$",
                                     eventHistorySummary="^等待本机器人身份$")
            with exclusive_udp(udp):
                pass
            client_log, = directory.glob("client-*.jsonl")
            records = [json.loads(line) for line in client_log.read_text(encoding="utf-8").splitlines()]
            states = [row["detail"] for row in records if row["event"] == "session.state"]
            ready = [i for i, text in enumerate(states) if "订阅就绪" in text]
            retries = [i for i, text in enumerate(states) if "自动重连" in text]
            require(len(ready) == 2 and len(retries) == 1 and ready[0] < retries[0] < ready[1],
                    f"Unexpected session lifecycle for {robot}: {states}")

    for robot in ("3", "103"):
        rows = [row for row in packets if row["clientId"] == robot]
        subscriptions = [tuple(pair) for row in rows if row["kind"] == "subscribe" for pair in row["topics"]]
        require(sorted(subscriptions) == sorted([(name, 1) for name in INFANTRY_TOPICS] * 2),
                f"Unexpected subscription set across the two connections for {robot}")
        require(not any(row["kind"] == "client-publish" for row in rows), f"Read-only seat {robot} published")
    publications = [row for row in packets if row["kind"] == "client-publish" and row["topic"] == "Event"]
    expected_count = len(deliveries) + sum(len(action["wire"]) for action in actions)
    expected_count += sum(action["published"] for action in completions)
    require(len(publications) == expected_count, f"Unexpected total Event publications: {len(publications)}")
    require(all(row["qos"] == 0 and not row["retain"] for row in publications), "Unexpected Event flags")
    return {"statusActions": actions, "formNotifications": deliveries, "runeCompletions": completions, "capacity": 5,
            "qtConnections": 4, "clientBusinessPublishes": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    parser.add_argument("--browser", action="store_true", help="Use the actual simulator outpost panel in Edge")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-outpost-stopped-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"AT-025 evidence: {evidence}", flush=True)
    logging.basicConfig(level=logging.ERROR)
    result = {"passed": False, "configuration": args.configuration, "browser": args.browser}
    try:
        result.update(asyncio.run(verify(args.configuration, evidence, args.browser)))
        result["passed"] = True
        print("PASS: both seats, ordered five-entry history, overflow, mixed bursts, invalid events and session resets.")
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"], file=sys.stderr)
    json_file(evidence / "summary.json", result)
    raise SystemExit(0 if result["passed"] else 1)
