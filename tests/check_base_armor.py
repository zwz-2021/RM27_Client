"""AT-025 Event 13: actual web form -> MQTT -> both production infantry windows."""
import argparse
import asyncio
from contextlib import AsyncExitStack, contextmanager
from datetime import datetime
import logging
import re
from threading import Lock
import traceback
from unittest.mock import patch
import uuid

from amqtt.broker import Broker
import paho.mqtt.client as mqtt

from check_hevc_decode import json_file
from check_mqtt_receive import ROOT, INFANTRY_TOPICS, require
from check_outpost_event import BLUE_BASE_CONTROLS, RED_BASE_CONTROLS, RED_CONTROLS, SMALL_RUNE
from check_outpost_stopped import simulator_page
from check_robot_injury import until_packets
from check_robot_module_status import console_service
from check_udp_receive import exclusive_udp, open_window
from simulator.protocol.rm27_base_pb2 import Event


# Fixed communication PDF §2.2.7: optional int32 event_id = 1; optional string param = 2.
# Event 13 is opponent base armor opening, with no parameter value.
OPEN = "080d"
EMPTY = "080d1200"


class BaseArmorSubmissionFailure:
    def __init__(self):
        self._armed = False
        self._lock = Lock()
        self.count = 0

    def arm(self):
        with self._lock:
            self._armed = True

    def consume(self, payload):
        with self._lock:
            if not self._armed or Event.FromString(payload).event_id != 13:
                return False
            self._armed = False
            self.count += 1
            return True


@contextmanager
def base_armor_failure_injection():
    """Reject exactly one local Event 13 submission without disconnecting any real service."""
    failure = BaseArmorSubmissionFailure()
    publish = mqtt.Client.publish

    def submit(client, topic, payload=None, *args, **kwargs):
        if topic == "Event" and failure.consume(payload):
            receipt = mqtt.MQTTMessageInfo(mid=0)
            receipt.rc = mqtt.MQTT_ERR_NO_CONN
            return receipt
        return publish(client, topic, payload, *args, **kwargs)

    with patch.object(mqtt.Client, "publish", submit):
        yield failure


def exact(value):
    return r"\A" + re.escape(value) + r"\Z"


async def verify_seat(robot, current_round, configuration, evidence, broker, url, command, state,
                      mqtt_port, packets, failure):
    own, opponent, color = ("red", "blue", "蓝方") if robot == 3 else ("blue", "red", "红方")
    client_id = str(robot)
    armor = (13, None, OPEN, color + "基地护甲展开")
    await command("set_current_robot", robot_id=robot)
    await command("set_round_config", current_round=current_round, total_rounds=5)
    # Existing simulator-only shield inputs must not be overwritten by the armor button.
    for team, shield in ((own, 37), (opponent, 41)):
        await command("set_base_protocol_state", team=team, shield=shield,
                      expected_round=current_round, expected_robot_id=robot)
    with exclusive_udp(0) as reservation:
        udp = reservation.getsockname()[1]
    directory = evidence / client_id
    directory.mkdir()
    config = directory / "infantry.json"
    title = "RM27 base armor " + uuid.uuid4().hex
    json_file(config, {"mode": "simulation", "seat": "infantry", "window": {"title": title},
                       "mqtt": {"host": "127.0.0.1", "port": mqtt_port, "robotId": robot},
                       "video": {"bindAddress": "127.0.0.1", "port": udp}})
    history, steps = [], []
    async with (simulator_page(url, directory, robot, True) as submit,
                open_window(config, title, configuration) as window):
        async def observe(label, **extra):
            rows = {"eventHistorySummary": exact("\n".join(case[3] for case in history[-5:]) or "未收到")}
            for ids, name in (((13,), "baseArmor"), ((7, 8), "base"), ((5, 6), "outpost"), ((4,), "rune")):
                latest = next((case[3] for case in reversed(history) if case[0] in ids), "")
                rows[name + "EventStatus"] = ("已收到" if latest else "未收到") + r"\Z"
                rows[name + "EventSummary"] = exact(latest)
            return await window.observe(label, connectionValue="^订阅就绪$", identityValue=f"ID {robot} ·",
                                        **rows, **extra)

        async def record(label, first, expected=(), **extra):
            await until_packets(packets, len(packets), "GameStatus", lambda _: True, client_id=client_id)
            events = [row for row in packets[first:] if row.get("topic") == "Event"]
            sent = [row for row in events if row["kind"] == "client-publish"]
            received = [row["hex"] for row in events if row["kind"] == "broker-publish" and row["clientId"] == client_id]
            require(len(sent) == len(expected) and all(row["qos"] == 0 and not row["retain"] for row in sent),
                    f"{label}: unexpected Event publications or flags: {sent}")
            require(received == [case[2] for case in expected], f"{label}: unexpected delivered bytes: {received}")
            history.extend(expected)
            view = await observe(label)
            steps.append({"step": label, "round": current_round, "published": len(sent),
                          "receivedHex": received, "history": view["eventHistorySummary"].splitlines(),
                          "latestArmor": view.get("baseArmorEventSummary", ""),
                          "latestBase": view.get("baseEventSummary", ""), **extra})
            json_file(directory / "steps.json", steps)

        async def click_armor(label, team, feedback, expected=(), *, fail=False):
            first, rejected = len(packets), failure.count
            prior = (await state())["globalUnitStatus"]
            before = prior[team + "_base_status"]
            if fail:
                failure.arm()
            await submit("base-armor", {"step": label, "robot": robot, "team": team, "feedback": feedback})
            require(failure.count == rejected + int(fail), f"{label}: injected rejection was not consumed")
            updated = (await state())["globalUnitStatus"]
            after = updated[team + "_base_status"]
            require(after == (before if fail else 2), f"{label}: incorrect simulator base status {before} -> {after}")
            require(updated[team + "_base_shield"] == prior[team + "_base_shield"],
                    f"{label}: armor button overwrote the unrelated simulator shield fixture")
            await record(label, first, expected, feedbackChecked=feedback, stateBefore=before,
                         stateAfter=after, localRejections=failure.count - rejected)

        async def notice(case, label):
            first = len(packets)
            await submit("outpost-event", {"id": case[0], "param": case[1]})
            await record(label, first, [case])

        await observe("initial matching identity has no armor or base-control notice")
        await notice(RED_BASE_CONTROLS[0], "a base-control event does not imply armor opening")
        await click_armor("own-base-open", own, "己方基地", [])
        await click_armor("opponent-refused", opponent, "MQTT 未接受事件", [], fail=True)
        await click_armor("retry", opponent, "已提交事件 13", [armor])
        await click_armor("repeat", opponent, "护甲已处于展开状态", [])
        for wire in ("080d120131", "080d1000", "080d12001000", "080d1201"):
            await broker.internal_message_broadcast("Event", bytes.fromhex(wire), qos=0)
            await observe("malformed armor notice preserves all previous data: " + wire,
                          diagnosticLabel="Event.*坏包")
        await broker.internal_message_broadcast("Event", bytes.fromhex(EMPTY), qos=0)
        history.append(armor)
        await observe("explicit empty parameter is valid and clears the diagnostic",
                      diagnosticLabel=r"^(?!.*Event.*坏包)")
        for case in (BLUE_BASE_CONTROLS[1], RED_CONTROLS[0], SMALL_RUNE,
                     RED_BASE_CONTROLS[1], BLUE_BASE_CONTROLS[0], RED_CONTROLS[1]):
            await notice(case, "mixed history evicts armor while preserving its independent row: " + case[3])
        await asyncio.sleep(3.5)
        await observe("silence does not expire an already received match notice")
        await window.action("captureDiagnostics")

        previous_round = current_round
        current_round += 1
        first = len(packets)
        await submit("base-armor", {"action": "round", "robot": robot, "step": "new-round",
                                    "nextRound": current_round, "totalRounds": 5})
        history.clear()
        await record("round change clears history and independent notices", first)
        first = len(packets)
        await command("set_base_protocol_state", team=opponent, status=2,
                      expected_round=previous_round, expected_robot_id=robot, ok=False)
        require((await state())["globalUnitStatus"][opponent + "_base_status"] == 0,
                "An old-round command changed the new-round base")
        await record("old-round request cannot populate or mutate the new round", first)
        await click_armor("new-round-open", opponent, "已提交事件 13", [armor])

        first = len(packets)
        await broker._sessions[client_id][1].writer.close()
        history.clear()
        await observe("MQTT reconnect waits for a fresh armor notice")
        require(any(row["kind"] == "connect" and row["clientId"] == client_id for row in packets[first:]),
                "Expected a new client MQTT connection")
        await broker.internal_message_broadcast("Event", bytes.fromhex(OPEN), qos=0)
        history.append(armor)
        await observe("new notification after reconnect maps to the opponent color")

        if robot == 3:
            await command("set_current_robot", robot_id=103)
            await window.observe("mismatched identity clears armor notice", baseArmorEventStatus="等待本机器人身份",
                                 baseArmorEventSummary="^$", eventHistorySummary="^等待本机器人身份$")
            first = len(packets)
            await broker.internal_message_broadcast("Event", bytes.fromhex(OPEN), qos=0)
            await until_packets(packets, first, "Event", lambda wire: wire == OPEN, client_id=client_id)
            await window.observe("wrong identity cannot consume an armor notice", baseArmorEventStatus="等待本机器人身份",
                                 baseArmorEventSummary="^$", eventHistorySummary="^等待本机器人身份$")
            await command("set_current_robot", robot_id=3)
            history.clear()
            await observe("return to the correct identity does not restore an old notification")

        await window.action("stopButton")
        await window.observe("manual stop clears armor", connectionValue="已停止", baseArmorEventSummary="^$",
                             eventHistorySummary="^等待本机器人身份$")
        history.clear()
        await window.action("startButton")
        await observe("manual restart waits for a new notification")
        await broker.internal_message_broadcast("Event", bytes.fromhex(OPEN), qos=0)
        history.append(armor)
        await observe("new notification after manual restart reaches the normal window")
        await window.action("stopButton")
    with exclusive_udp(udp):
        pass
    return steps


async def verify(configuration, evidence):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 "check_mqtt_receive.RecoveryPacketLog": {}}})
    async with AsyncExitStack() as services:
        await broker.start()
        services.push_async_callback(broker.shutdown)
        mqtt_port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        packets = broker.plugins_manager.get_plugin("RecoveryPacketLog").packets
        services.callback(json_file, evidence / "broker.json", packets)
        url, command, state = await services.enter_async_context(console_service(mqtt_port))
        failure = services.enter_context(base_armor_failure_injection())
        checks = {}
        for robot, current_round in ((3, 1), (103, 3)):
            checks[str(robot)] = await verify_seat(robot, current_round, configuration, evidence, broker, url,
                                                   command, state, mqtt_port, packets, failure)
    sent = [row for row in packets if row["kind"] == "client-publish"]
    require(not any(row["clientId"] in checks for row in sent), "Read-only infantry seat published")
    for robot in checks:
        subscriptions = [tuple(pair) for row in packets if row["kind"] == "subscribe" and row["clientId"] == robot
                         for pair in row["topics"]]
        require(sorted(subscriptions) == sorted([(name, 1) for name in INFANTRY_TOPICS] * 3),
                f"Unexpected subscription set for the three connections on {robot}")
    recorded = sum(step["published"] for steps in checks.values() for step in steps)
    require(sum(row["topic"] == "Event" for row in sent) == recorded, "Event published outside checked actions")
    return {"seats": checks, "eventPublications": recorded, "localRejections": failure.count,
            "qtConnections": 6, "clientBusinessPublishes": 0, "historyCapacity": 5}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-base-armor-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"AT-025 evidence: {evidence}", flush=True)
    logging.basicConfig(level=logging.ERROR)
    result = {"passed": False, "configuration": args.configuration}
    try:
        result.update(asyncio.run(verify(args.configuration, evidence)))
        result["passed"] = True
        print("PASS: both seats, armor notice, failed submission and retry, duplicate action, history and session clearing.")
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"])
    json_file(evidence / "summary.json", result)
    raise SystemExit(0 if result["passed"] else 1)
