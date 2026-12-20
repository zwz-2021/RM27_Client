"""AT-025/048: verify periodic readings and event retries through Edge, MQTT and Qt."""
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
from check_mqtt_receive import ROOT, RecoveryPacketLog, require
from check_outpost_event import LARGE_RUNE, ROUND_TWO_RESULT, RUNE_RESULT
from check_outpost_stopped import simulator_page
from check_robot_injury import until_packets
from check_robot_module_status import console_service
from check_udp_receive import exclusive_udp, open_window
from simulator.protocol.rm27_base_pb2 import Event


class RuneLog(RecoveryPacketLog):
    def _record(self, row, session, packet):
        if row["kind"] == "client-publish" and row["topic"] == "RuneStatusSync":
            row["hex"] = packet.payload.data.hex()
        super()._record(row, session, packet)


class RuneSubmissionFailure:
    def __init__(self):
        self._event_id = None
        self._lock = Lock()
        self.count = 0

    def arm(self, event_id=4):
        if event_id not in (3, 4):
            raise ValueError("Choose large-rune Event 3 or 4")
        with self._lock:
            self._event_id = event_id

    def consume(self, payload):
        with self._lock:
            if self._event_id is None:
                return False
            event = Event.FromString(payload)
            if event.event_id != self._event_id or (event.event_id == 4 and event.param != "2"):
                return False
            self._event_id = None
            self.count += 1
            return True


@contextmanager
def rune_failure_injection():
    """Reject one selected large-rune event at local MQTT submission in this test process."""
    failure = RuneSubmissionFailure()
    publish = mqtt.Client.publish

    def submit(client, topic, payload=None, *args, **kwargs):
        if topic == "Event" and failure.consume(payload):
            receipt = mqtt.MQTTMessageInfo(mid=0)
            receipt.rc = mqtt.MQTT_ERR_NO_CONN
            return receipt
        return publish(client, topic, payload, *args, **kwargs)

    with patch.object(mqtt.Client, "publish", submit):
        yield failure


async def verify_seat(robot, current_round, configuration, evidence, url, command, mqtt_port, packets, failure):
    team = "red" if robot == 3 else "blue"
    client_id = str(robot)
    await command("set_current_robot", robot_id=robot)
    await command("set_round_config", current_round=current_round, total_rounds=5)
    with exclusive_udp(0) as reservation:
        udp = reservation.getsockname()[1]
    directory = evidence / client_id
    directory.mkdir()
    config = directory / "infantry.json"
    title = "RM27 rune retry " + uuid.uuid4().hex
    json_file(config, {"mode": "simulation", "seat": "infantry", "window": {"title": title},
                       "mqtt": {"host": "127.0.0.1", "port": mqtt_port, "robotId": robot},
                       "video": {"bindAddress": "127.0.0.1", "port": udp}})

    history = []
    steps = []
    async with (simulator_page(url, directory, robot, True) as submit,
                open_window(config, title, configuration) as window):
        async def observe(label):
            def exact(value):
                return r"\A" + re.escape(value) + r"\Z"

            rows = {"eventHistorySummary": exact("\n".join(case[3] for case in history[-5:]) or "未收到")}
            for event_id, name in ((3, "runeResult"), (4, "rune")):
                latest = next((case[3] for case in reversed(history) if case[0] == event_id), "")
                rows[name + "EventStatus"] = r"已收到\Z" if latest else r"未收到\Z"
                rows[name + "EventSummary"] = exact(latest)
            return await window.observe(label, snapshot_action="runeSnapshot",
                                        connectionValue="^订阅就绪$", identityValue=f"ID {robot} ·",
                                        RuneStatusSyncStatus="^已收到$", runeFreshness="^已收到$", **rows)

        async def check_step(label, action, feedback, expected=(), *, start=False, arms=7, rings=8.25,
                             fail_event=None, sync=None):
            first = len(packets)
            rejected = failure.count
            if fail_event:
                failure.arm(fail_event)
            values = {"team": team, "size": 2, "action": action, "start": start, "arms": arms, "rings": rings,
                      "step": label, "feedback": feedback, "checkDraft": fail_event == 3}
            if action == "round":
                values.update(nextRound=current_round, totalRounds=5)
                history.clear()
            await submit("rune", values)
            require(failure.count == rejected + int(fail_event is not None), f"{label}: unexpected injected failure count")
            if sync:
                # Wait for the first complete tick after the observed web response.
                offset = len(packets)
                async with asyncio.timeout(5):
                    while True:
                        row = next((r for r in packets[offset:] if r["kind"] == "client-publish"
                                    and r["topic"] == "RuneStatusSync"), None)
                        if row is not None:
                            require(row["hex"] == sync and row["qos"] == 0 and not row["retain"],
                                    f"{label}: unexpected periodic reading {row}")
                            break
                        await asyncio.sleep(.025)
            # A later periodic packet from the same simulator on this connection bounds the observation.
            await until_packets(packets, len(packets), "GameStatus", lambda _: True, client_id=client_id)
            if sync:
                delivered = next((r for r in packets[offset:] if r["kind"] == "broker-publish"
                                  and r["topic"] == "RuneStatusSync" and r["clientId"] == client_id), None)
                require(delivered and delivered["hex"] == sync, f"{label}: missing periodic seat delivery")
            events = [r for r in packets[first:] if r.get("topic") == "Event"]
            sent = [r for r in events if r["kind"] == "client-publish"]
            received = [r["hex"] for r in events if r["kind"] == "broker-publish" and r["clientId"] == client_id]
            require(len(sent) == len(expected) and all(r["qos"] == 0 and not r["retain"] for r in sent),
                    f"{label}: unexpected MQTT publish count or flags: {sent}")
            require(received == [case[2] for case in expected], f"{label}: unexpected seat deliveries: {received}")
            history.extend(expected)
            view = await observe(label)
            steps.append({"step": label, "round": current_round, "feedbackChecked": feedback,
                          "draftChecked": {"arms": arms, "rings": rings} if values["checkDraft"] else None,
                          "localRejections": failure.count - rejected, "published": len(sent),
                          "receivedHex": received, "periodicHex": sync, "history": view["eventHistorySummary"].splitlines(),
                          "latestScore": view.get("runeResultEventSummary"), "latestActivation": view.get("runeEventSummary")})
            json_file(directory / "steps.json", steps)

        await observe("initial")
        await check_step("start", "start", "已开始模拟激活", sync="080210001d00000000")
        await check_step("reset", "reset", "已重置模拟机关", sync="080110001d00000000")
        partial = "事件 3 已提交，事件 4 未提交，请按原值重试（7,8.25）"
        normal = "已完成激活并提交事件 3、4"
        await check_step("partial", "finish", partial, [RUNE_RESULT], start=True, fail_event=4, sync="0802")
        changed = "本次结果 7,8.25 已提交，请按原值补发机关通知"
        await check_step("changed-draft", "reject-draft", changed, rings=8.75)
        await check_step("changed", "finish", changed, rings=8.75)
        await check_step("retry", "finish", "已按原成绩补发事件 4", [LARGE_RUNE], sync="080310001d00000000")
        await check_step("repeat", "repeat", "机关已处于已激活状态")
        await check_step("new-equal-score", "finish", normal, [RUNE_RESULT, LARGE_RUNE], start=True)
        await check_step("partial-before-round", "finish", partial, [RUNE_RESULT], start=True, fail_event=4)
        current_round += 1
        await check_step("round", "round", "")
        await check_step("old-retry", "idle", "请先开始激活大能量机关")
        await check_step("new-round-score", "finish", normal, [RUNE_RESULT, LARGE_RUNE], start=True)
        await check_step("score-refused", "finish", "成绩未提交（事件 3），激活通知未发送（事件 4），可修改成绩后重试",
                         start=True, arms=8, rings=8.5, fail_event=3)
        await check_step("corrected-score", "finish", normal, [ROUND_TWO_RESULT, LARGE_RUNE], arms=10, rings=9.6)
        await check_step("repeat-corrected", "repeat", "机关已处于已激活状态")
    with exclusive_udp(udp):
        pass
    return steps


async def verify(configuration, evidence):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{__name__}.RuneLog": {}}})
    async with AsyncExitStack() as services:
        await broker.start()
        services.push_async_callback(broker.shutdown)
        mqtt_port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        packets = broker.plugins_manager.get_plugin("RuneLog").packets
        services.callback(json_file, evidence / "broker.json", packets)
        url, command, _ = await services.enter_async_context(console_service(mqtt_port))
        failure = services.enter_context(rune_failure_injection())
        checks = {}
        for robot, current_round in ((3, 1), (103, 3)):
            checks[str(robot)] = await verify_seat(robot, current_round, configuration, evidence, url, command,
                                                   mqtt_port, packets, failure)
    sent = [row for row in packets if row["kind"] == "client-publish"]
    require(not any(row["clientId"] in checks for row in sent), "Read-only infantry seat published")
    recorded = sum(step["published"] for steps in checks.values() for step in steps)
    require(sum(row["topic"] == "Event" for row in sent) == recorded, "Event arrived outside checked actions")
    return {"seats": checks, "eventPublications": recorded, "localRejections": failure.count,
            "clientBusinessPublishes": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-rune-retry-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"AT-025 evidence: {evidence}", flush=True)
    logging.basicConfig(level=logging.ERROR)
    result = {"passed": False, "configuration": args.configuration}
    try:
        result.update(asyncio.run(verify(args.configuration, evidence)))
        result["passed"] = True
        print("PASS: both seats, first-score refusal and correction, partial submission, original-score retry and round reset.")
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"])
    json_file(evidence / "summary.json", result)
    raise SystemExit(0 if result["passed"] else 1)
