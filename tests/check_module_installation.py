"""AT-025 Event 16 through the web console, MQTT and both production infantry windows."""
import argparse
import asyncio
from contextlib import AsyncExitStack, contextmanager
from datetime import datetime
import logging
import re
from threading import Event as ThreadEvent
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


# Independent samples from communication §2.2.7: optional int32 event_id (1), optional string param (2).
INSTALLATION = (16, None, "0810", "重装机器人成功安装模块化 42 mm 发射机构")
EXPLICIT_EMPTY = "08101200"


@contextmanager
def reject_one_installation_submission():
    """Inject one local publish rejection and leave the simulator's normal connection intact."""
    armed = ThreadEvent()
    publish = mqtt.Client.publish

    def submit(client, topic, payload=None, *args, **kwargs):
        if armed.is_set() and topic == "Event" and payload == bytes.fromhex(INSTALLATION[2]):
            armed.clear()
            receipt = mqtt.MQTTMessageInfo(mid=0)
            receipt.rc = mqtt.MQTT_ERR_NO_CONN
            return receipt
        return publish(client, topic, payload, *args, **kwargs)

    with patch.object(mqtt.Client, "publish", submit):
        yield armed


def exact(text):
    return r"\A" + re.escape(text) + r"\Z"


async def verify_seat(robot, round_number, configuration, directory, broker, url, command, state,
                      mqtt_port, packets, failure):
    client_id = str(robot)
    await command("set_current_robot", robot_id=robot)
    await command("set_round_config", current_round=round_number, total_rounds=5)
    with exclusive_udp(0) as reservation:
        udp = reservation.getsockname()[1]
    directory.mkdir()
    title = "RM27 module installation notice " + uuid.uuid4().hex
    config = directory / "infantry.json"
    json_file(config, {"mode": "simulation", "seat": "infantry", "window": {"title": title},
                       "mqtt": {"host": "127.0.0.1", "port": mqtt_port, "robotId": robot},
                       "video": {"bindAddress": "127.0.0.1", "port": udp}})
    history, steps = [], []

    async with (simulator_page(url, directory, robot, True) as submit,
                open_window(config, title, configuration) as window):
        async def observe(label, **other):
            rows = {"eventHistorySummary": exact("\n".join(case[3] for case in history[-5:]) or "未收到")}
            for name, ids in (("moduleInstalled", (16,)), ("base", (7, 8))):
                latest = next((case[3] for case in reversed(history) if case[0] in ids), "")
                rows[name + "EventStatus"] = ("已收到" if latest else "未收到") + r"\Z"
                rows[name + "EventSummary"] = exact(latest)
            return await window.observe(label, connectionValue="^订阅就绪$", identityValue=f"ID {robot} ·",
                                        **rows, **other)

        async def record(label, start, expected=(), **extra):
            if expected:
                await until_packets(packets, start, "Event", lambda wire: wire == expected[-1][2],
                                    client_id=client_id)
            await until_packets(packets, len(packets), "GameStatus", lambda _: True, client_id=client_id)
            sent = [row for row in packets[start:] if row["kind"] == "client-publish" and row["topic"] == "Event"]
            received = [row["hex"] for row in packets[start:] if row["kind"] == "broker-publish"
                        and row["clientId"] == client_id and row["topic"] == "Event"]
            require(len(sent) == len(expected) and all(row["qos"] == 0 and not row["retain"] for row in sent),
                    f"{label}: unexpected Event publications or flags: {sent}")
            require(received == [case[2] for case in expected], f"{label}: unexpected delivered bytes: {received}")
            history.extend(expected)
            view = await observe(label)
            steps.append({"step": label, "round": round_number, "published": len(sent), "receivedHex": received,
                          "history": view["eventHistorySummary"].splitlines(),
                          "latestInstallation": view.get("moduleInstalledEventSummary", ""), **extra})
            json_file(directory / "steps.json", steps)

        async def click_installation(label, *, fail=False, check_form=False):
            start = len(packets)
            if fail:
                failure.set()
            feedback = "MQTT 未接受事件" if fail else f"已提交第 {round_number} 局事件 16"
            before = (await state())["robotModuleStatus"]
            await submit("module-installation", {"step": label, "feedback": feedback, "checkForm": check_form})
            require(not failure.is_set(), f"{label}: the injected rejection was not consumed")
            require((await state())["robotModuleStatus"] == before, f"{label}: module fixture changed")
            await record(label, start, [] if fail else [INSTALLATION], feedback=feedback)

        async def inject(wire, label, **other):
            start = len(packets)
            await broker.internal_message_broadcast("Event", bytes.fromhex(wire), qos=0)
            await until_packets(packets, start, "Event", lambda sample: sample == wire, client_id=client_id)
            return await observe(label, **other)

        await observe("initial matching identity without installation notice")
        start = len(packets)
        await command("send_robot_module_status", modular_42mm=1, big_shooter=1, expected_robot_id=robot)
        await command("set_robot_module_publishing", enabled=True)
        await until_packets(packets, start, "RobotModuleStatus", lambda wire: wire == "28015801", client_id=client_id)
        await record("module status and permission alone do not create a notice", start)

        async def submit_other(case):
            start = len(packets)
            await submit("outpost-event", {"id": case[0], "param": case[1]})
            await record("mixed history: " + case[3], start, [case])

        await submit_other(RED_BASE_CONTROLS[0])
        await click_installation("refused", fail=True, check_form=True)
        await click_installation("retry")
        await click_installation("another-explicit-notice")
        await inject("0810120131", "undefined nonempty parameter leaves previous valid notice and history intact",
                     diagnosticLabel=r"Event.*坏包.*重装安装 42 mm 模块事件未定义非空参数")
        await inject("081012001000", "incorrect param wire type is rejected even beside a valid empty field",
                     diagnosticLabel=r"Event.*坏包.*param 类型错误")
        await inject("08101201", "truncated parameter leaves previous valid notice and history intact",
                     diagnosticLabel=r"Event.*坏包.*Protobuf")
        history.append(INSTALLATION)
        await inject(EXPLICIT_EMPTY, "explicit empty parameter is accepted",
                     diagnosticLabel=r"^(?!.*Event.*坏包)")

        for case in (BLUE_BASE_CONTROLS[1], RED_CONTROLS[0], SMALL_RUNE, RED_BASE_CONTROLS[1], RED_CONTROLS[1]):
            await submit_other(case)
        await observe("five newer notices evict installation from history and preserve its independent row")
        await window.action("captureDiagnostics")

        previous_round = round_number
        round_number += 1
        start = len(packets)
        await submit("module-installation", {"action": "round", "step": "round-change",
                                             "nextRound": round_number, "totalRounds": 5})
        history.clear()
        await record("new round clears independent rows and history", start)
        start = len(packets)
        await command("send_event", event_id=16, expected_round=previous_round, ok=False)
        await record("old-round request cannot repopulate the new round", start)
        await click_installation("next-round")

        start = len(packets)
        await broker._sessions[client_id][1].writer.close()
        history.clear()
        await observe("reconnect waits for a fresh notice")
        require(any(row["kind"] == "connect" and row["clientId"] == client_id for row in packets[start:]),
                "Expected a new MQTT session after closing the seat's connection")
        history.append(INSTALLATION)
        await inject(INSTALLATION[2], "new notice after reconnect")

        if robot == 3:
            await command("set_current_robot", robot_id=103)
            identity_wait = {"moduleInstalledEventStatus": "等待本机器人身份",
                             "moduleInstalledEventSummary": "^$",
                             "eventHistorySummary": "^等待本机器人身份$"}
            await window.observe("a mismatching identity clears the installation notification", **identity_wait)
            start = len(packets)
            await broker.internal_message_broadcast("Event", bytes.fromhex(INSTALLATION[2]), qos=0)
            await until_packets(packets, start, "Event", lambda wire: wire == INSTALLATION[2], client_id=client_id)
            await window.observe("wrong-identity event does not refill the latest row", **identity_wait)
            await command("set_current_robot", robot_id=robot)
            history.clear()
            await observe("restored identity still waits for fresh data")
            history.append(INSTALLATION)
            await inject(INSTALLATION[2], "new notice after identity recovery")

        await window.action("stopButton")
        await window.observe("manual stop clears installation notice", connectionValue="^已停止$",
                             moduleInstalledEventSummary="^$", eventHistorySummary="^等待本机器人身份$")
        await window.action("startButton")
        history.clear()
        await observe("manual restart waits for a new notice")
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
        failure = services.enter_context(reject_one_installation_submission())
        checks = {}
        for robot, round_number in ((3, 1), (103, 3)):
            checks[str(robot)] = await verify_seat(robot, round_number, configuration, evidence / str(robot),
                                                   broker, url, command, state, mqtt_port, packets, failure)

    sent = [row for row in packets if row["kind"] == "client-publish"]
    require(not any(row["clientId"] in checks for row in sent), "A read-only seat published MQTT business data")
    for client_id in checks:
        subscriptions = [tuple(pair) for row in packets if row["kind"] == "subscribe" and row["clientId"] == client_id
                         for pair in row["topics"]]
        require(sorted(subscriptions) == sorted([(topic, 1) for topic in INFANTRY_TOPICS] * 3),
                f"Unexpected subscriptions across initial connection, reconnect and restart for {client_id}")
    recorded = sum(step["published"] for steps in checks.values() for step in steps)
    require(sum(row["topic"] == "Event" for row in sent) == recorded, "Event published outside checked actions")
    return {"seats": checks, "eventPublications": recorded, "qtConnections": 6, "clientBusinessPublishes": 0,
            "historyCapacity": 5}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-module-installation-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"AT-025 evidence: {evidence}", flush=True)
    logging.basicConfig(level=logging.ERROR)
    result = {"passed": False, "configuration": args.configuration}
    try:
        result.update(asyncio.run(verify(args.configuration, evidence)))
        result["passed"] = True
        print("PASS: both seats, exact notice, failure and retry, independent latest row and round/session cleanup.")
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"])
    json_file(evidence / "summary.json", result)
    raise SystemExit(0 if result["passed"] else 1)
