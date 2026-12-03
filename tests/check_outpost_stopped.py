"""AT-025: verify the opponent-outpost stop notification from the simulator to both infantry seats."""
import argparse
import asyncio
from contextlib import AsyncExitStack
from datetime import datetime
import json
import logging
import sys
import traceback
import uuid

from amqtt.broker import Broker

from check_hevc_decode import json_file
from check_mqtt_receive import ROOT, TOPICS, require
from check_robot_injury import submit_form, until_packets
from check_robot_module_status import console_service
from check_udp_receive import exclusive_udp, open_window
from simulator.protocol.rm27_base_pb2 import RobotStaticStatus


# Fixed communication PDF §2.2.7 (reader page 58). Event 12 has no parameter value.
STOPPED = "080c"
EXPLICIT_EMPTY = "080c1200"


async def verify(configuration, evidence, browser):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 "check_mqtt_receive.RecoveryPacketLog": {}}})
    actions = []
    async with AsyncExitStack() as services:
        await broker.start()
        services.push_async_callback(broker.shutdown)
        mqtt = broker._servers["default"].instance.sockets[0].getsockname()[1]
        packets = broker.plugins_manager.get_plugin("RecoveryPacketLog").packets
        services.callback(json_file, evidence / "broker.json", packets)
        url, command, state = await services.enter_async_context(console_service(mqtt))
        with exclusive_udp(0) as reservation:
            udp = reservation.getsockname()[1]

        for robot, own, opponent, enemy_name, destroyed_param in (
                (3, "red", "blue", "蓝方前哨站停转", "11"),
                (103, "blue", "red", "红方前哨站停转", "111")):
            client_id = str(robot)
            current_round = 1 if robot == 3 else 3
            destroyed_name = "红方前哨站被摧毁" if robot == 3 else "蓝方前哨站被摧毁"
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
            async with open_window(config, title, configuration) as window:
                async def observe(label, *, stopped=False, destroyed=False, **other):
                    await window.observe(label, connectionValue="^订阅就绪$", identityValue=f"ID {robot} ·",
                                         stoppedOutpostEventStatus="已收到" if stopped else "未收到",
                                         stoppedOutpostEventSummary=enemy_name + "$" if stopped else "^$",
                                         destroyedOutpostEventStatus="已收到" if destroyed else "未收到",
                                         destroyedOutpostEventSummary=destroyed_name + "$" if destroyed else "^$",
                                         **other)

                async def submit_status(step, team, action, feedback, expected_wire, *, stopped, destroyed=True,
                                        status=2, ok=True):
                    first = len(packets)
                    if browser:
                        await submit_form(url, directory, {"step": step, "robot": robot, "team": team, "action": action,
                                                          "status": status, "feedback": feedback}, form="outpost-status")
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
                    await observe(step, stopped=stopped, destroyed=destroyed)
                    sent = [row for row in packets[first:] if row["kind"] == "client-publish" and row["topic"] == "Event"]
                    delivered = [row["hex"] for row in packets[first:] if row["kind"] == "broker-publish"
                                 and row["clientId"] == client_id and row["topic"] == "Event"]
                    require(delivered == expected_wire and len(sent) == len(expected_wire),
                            f"{client_id}/{step} expected {expected_wire}, got {delivered} ({len(sent)} published)")
                    require(all(row["qos"] == 0 and not row["retain"] for row in sent),
                            f"Unexpected Event publish flags: {sent}")
                    actions.append({"seat": robot, "step": step, "outpost": team, "wire": delivered})

                await until_packets(packets, first, "RobotStaticStatus", lambda wire:
                                    RobotStaticStatus.FromString(bytes.fromhex(wire)).robot_id == robot,
                                    client_id=client_id)
                await observe("matching static identity reached the seat before its first event")
                await command("send_event", event_id=2, param=destroyed_param, expected_round=current_round)
                await observe("destruction alone does not imply a stop", destroyed=True)
                await broker.internal_message_broadcast("Event", bytes.fromhex("080c120131"), qos=0)
                await observe("a valued stop is rejected before the first valid notice", destroyed=True,
                              diagnosticLabel="Event.*坏包.*对方前哨站停转事件")
                await submit_status("own-stop", own, "stop", "己方前哨站", [], stopped=False)
                await submit_status("opponent-stop", opponent, "stop", "已提交事件 12", [STOPPED], stopped=True)
                await submit_status("repeat-stop", opponent, "stop", "已处于停转状态", [], stopped=True)
                await submit_status("repeat-via-status", opponent, "set", "已处于停转状态", [], stopped=True)
                await submit_status("reject-rotation", opponent, "set", "当局不能恢复旋转", [],
                                    stopped=True, status=1, ok=False)
                for wire, diagnosis in (("080c1000", "param 类型错误"), ("080c1201", "Protobuf")):
                    await broker.internal_message_broadcast("Event", bytes.fromhex(wire), qos=0)
                    await observe("bad wire " + wire + " preserves both notifications", stopped=True, destroyed=True,
                                  diagnosticLabel="Event.*坏包.*" + diagnosis)

                current_round += 1
                await command("set_round_config", current_round=current_round, total_rounds=5)
                await observe("round change clears both notices")
                await broker.internal_message_broadcast("Event", bytes.fromhex(EXPLICIT_EMPTY), qos=0)
                await observe("explicitly empty string is a valid stop in the new round", stopped=True)
                await submit_status("new-round-via-status", opponent, "set", "已提交事件 12", [STOPPED],
                                    stopped=True, destroyed=False)
                first = len(packets)
                await broker._sessions[client_id][1].writer.close()
                await observe("reconnect clears the non-retained notice")
                require(any(row["kind"] == "connect" and row["clientId"] == client_id
                            for row in packets[first:]), f"{client_id} has not established a new MQTT connection")
                await broker.internal_message_broadcast("Event", bytes.fromhex(STOPPED), qos=0)
                await observe("omitted parameter starts this connection's first notice", stopped=True)
                if robot == 3:
                    await command("set_current_robot", robot_id=103)
                    await window.observe("blue static identity clears the old red seat",
                                         stoppedOutpostEventStatus="等待本机器人身份", stoppedOutpostEventSummary="^$")
                    first = len(packets)
                    await broker.internal_message_broadcast("Event", bytes.fromhex(STOPPED), qos=0)
                    await until_packets(packets, first, "Event", lambda wire: wire == STOPPED, client_id=client_id)
                    await window.observe("a delivered stop cannot populate the mismatched red seat",
                                         stoppedOutpostEventStatus="等待本机器人身份", stoppedOutpostEventSummary="^$")
                    await command("set_current_robot", robot_id=3)
                    await observe("returning red identity does not recover the blue event")
                await window.action("stopButton")
                await window.observe("manual stop clears the stop notice", connectionValue="已停止",
                                     stoppedOutpostEventSummary="^$")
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
        require(sorted(subscriptions) == sorted([(name, 1) for name in TOPICS] * 2),
                f"Unexpected subscription set across the two connections for {robot}")
        require(not any(row["kind"] == "client-publish" for row in rows), f"Read-only seat {robot} published")
    publications = [row for row in packets if row["kind"] == "client-publish" and row["topic"] == "Event"]
    expected_count = 2 + sum(len(action["wire"]) for action in actions)  # Includes the two destruction controls.
    require(len(publications) == expected_count, f"Unexpected total Event publications: {len(publications)}")
    return {"statusActions": actions, "qtConnections": 4, "clientBusinessPublishes": 0}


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
        print("PASS: both infantry perspectives, outpost controls, exact publications, bad packets and session resets.")
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"], file=sys.stderr)
    json_file(evidence / "summary.json", result)
    raise SystemExit(0 if result["passed"] else 1)
