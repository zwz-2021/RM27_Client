"""Check referee controls and actual Event publications on an isolated loopback broker."""

import asyncio
import queue
import threading
import time
import unittest
from unittest.mock import Mock, patch

from amqtt.events import BrokerEvents
from amqtt.plugins.manager import PluginManager
import paho.mqtt.client as mqtt
import requests
import socketio

from simulator.server.match_simulation_engine import MatchSimulationEngine
from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.rune_result import validate_rune_result
from simulator.server.state_manager import StateManager
from simulator.tools.smoke_test import run_smoke

OUTPOST_WIRES = {
    "red": bytes.fromhex("08 02 12 02 31 31"),
    "blue": bytes.fromhex("08 02 12 03 31 31 31"),
}
STOPPED_PACKET = (bytes.fromhex("08 0c"), 0, False)
BASE_ARMOR_PACKET = (bytes.fromhex("08 0d"), 0, False)
HEAVY_BUFFER_PACKET = (bytes.fromhex("08 0e"), 0, False)
MODULE_INSTALLATION_PACKET = (bytes.fromhex("08 10"), 0, False)
LARGE_SCORE_PACKET = (bytes.fromhex("08 03 12 06 31 30 2c 39 2e 36"), 0, False)
LARGE_ACTIVATION_PACKET = (bytes.fromhex("08 04 12 01 32"), 0, False)
ELIMINATION_PACKETS = {
    "1,101": (bytes.fromhex("08 01 12 05 31 2c 31 30 31"), 0, False),
    "101,1": (bytes.fromhex("08 01 12 05 31 30 31 2c 31"), 0, False),
}


def exercise_outpost_events(url, host, port, _videos):
    response = requests.get(url + "/api/health", timeout=3)
    response.raise_for_status()
    health = response.json()
    assert len(health["basicTopics"]) == 9 and "Event" not in health["basicTopics"]
    assert health["triggeredTopics"] == {"Event": [1, 2, 3, 4, 5, 6, 7, 8, 12, 13, 14, 15, 16]}
    ready = threading.Event()
    subscribed = threading.Event()
    unsubscribed = threading.Event()
    events = queue.Queue()
    peer = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    console = socketio.Client(reconnection=False)

    def on_connect(client, userdata, flags, reason_code, properties):
        client.subscribe([("Event", 0), ("GameStatus", 1)])

    def on_message(client, userdata, message):
        if message.topic == "GameStatus":
            ready.set()
        else:
            events.put((bytes(message.payload), message.qos, message.retain))

    peer.on_connect = on_connect
    peer.on_message = on_message
    peer.on_subscribe = lambda *_: subscribed.set()
    peer.on_unsubscribe = lambda *_: unsubscribed.set()
    try:
        peer.connect(host, port)
        peer.loop_start()
        assert subscribed.wait(5) and ready.wait(5), "MQTT subscription or round missing"
        # GameStatus is only the startup signal. Finish this QoS 1 subscription
        # while the peer can still acknowledge deliveries, before testing Event.
        rc, _ = peer.unsubscribe("GameStatus")
        assert rc == mqtt.MQTT_ERR_SUCCESS and unsubscribed.wait(5)
        console.connect(url, transports=["websocket"], wait_timeout=5)

        def trigger(**fields):
            return console.call("referee_command", {"command": "send_event", **fields}, timeout=5)

        for param, packet in ELIMINATION_PACKETS.items():
            result = trigger(event_id=1, param=param, expected_round=1)
            assert result["ok"], result
            assert events.get(timeout=4) == packet
        for param in (None, "", 1, "3", "1,", ",101", "1,101,3", "1，101", "１,101",
                      "1, 101", "0,1", "1,0", "2,101", "1,102", "42,101", "1,257"):
            result = trigger(event_id=1, param=param, expected_round=1)
            assert not result["ok"] and "参数" in result["error"], (param, result)
        for fields in ({}, {"expected_round": 2}):
            result = trigger(event_id=1, param="1,101", **fields)
            assert not result["ok"] and "局次" in result["error"], result
        snapshot = requests.get(url + "/api/state", timeout=3).json()
        assert snapshot["lastEventCommand"] == {"event_id": 1, "param": "101,1"}
        assert snapshot["eliminationRobotIds"] == [str(team + number) for team in (0, 100)
                                                  for number in (1, 3, 4, 5, 6, 7, 8, 9, 10, 11)]

        module_status = console.call("referee_command", {
            "command": "send_robot_module_status", "modular_42mm": 1, "big_shooter": 1}, timeout=5)
        assert module_status["ok"], module_status
        for event_id, packet in ((14, HEAVY_BUFFER_PACKET), (16, MODULE_INSTALLATION_PACKET)):
            for fields in ({}, {"param": ""}):
                result = trigger(event_id=event_id, expected_round=1, **fields)
                assert result["ok"], result
                assert events.get(timeout=4) == packet
            for param in (None, 0, False, [], {}, " ", "0", "1", "101", "red", "1,101"):
                result = trigger(event_id=event_id, param=param, expected_round=1)
                assert not result["ok"] and "未定义参数值" in result["error"], (event_id, param, result)
            for fields in ({}, {"expected_round": 2}, {"expected_round": True}, {"expected_round": "1"}):
                result = trigger(event_id=event_id, **fields)
                assert not result["ok"] and "局次" in result["error"], (event_id, fields, result)
            snapshot = requests.get(url + "/api/state", timeout=3).json()
            assert snapshot["lastEventCommand"] == {"event_id": event_id, "param": ""}
            assert snapshot["robotModuleStatus"]["modular_42mm"] == 1
            assert snapshot["robotModuleStatus"]["big_shooter"] == 1
        # This old control reports the opponent's core state, not a defeated
        # heavy robot. It must no longer manufacture an Event 14 publication.
        result = console.call("referee_command", {
            "command": "set_tech_core_motion_state", "enemy_core_status": 1}, timeout=5)
        assert result["ok"], result

        for param in "012345678":
            result = trigger(event_id=15, param=param, expected_round=1)
            assert result["ok"], result
            assert events.get(timeout=4) == (bytes.fromhex("08 0f 12 01") + param.encode("ascii"), 0, False)
        for fields in ({}, {"param": ""}, {"param": None}, {"param": 0}, {"param": False},
                       {"param": "-1"}, {"param": "9"}, {"param": "00"}, {"param": "２"},
                       {"param": " 2"}, {"param": "2,0"}):
            result = trigger(event_id=15, expected_round=1, **fields)
            assert not result["ok"] and "参数" in result["error"], (fields, result)
        for fields in ({}, {"expected_round": 2}):
            result = trigger(event_id=15, param="0", **fields)
            assert not result["ok"] and "局次" in result["error"], (fields, result)
        snapshot = requests.get(url + "/api/state", timeout=3).json()
        assert snapshot["lastEventCommand"] == {"event_id": 15, "param": "8"}

        for team, param in (("red", "11"), ("blue", "111")):
            result = trigger(event_id=2, param=param, expected_round=1)
            assert result["ok"], result
            assert events.get(timeout=4) == (OUTPOST_WIRES[team], 0, False)
        for param in (None, 11, "", "011", "110", "11,111", " 11"):
            result = trigger(event_id=2, param=param, expected_round=1)
            assert not result["ok"] and "参数" in result["error"], param

        for event_id, params in ((5, "1234"), (7, "12"), (4, "12"), (6, "1234"), (8, "12")):
            for param in params:
                result = trigger(event_id=event_id, param=param, expected_round=1)
                assert result["ok"], result
                wire = bytes((0x08, event_id, 0x12, 0x01, ord(param)))
                assert events.get(timeout=4) == (wire, 0, False), (event_id, param)

        for bad in ({}, {"param": ""}, {"param": "100"}, {"param": 1},
                    {"param": "01"}, {"param": " 2"}, {"param": None},
                    {"param": "3", "expected_round": 2}):
            result = trigger(**{"event_id": 5, "expected_round": 1, **bad})
            assert not result["ok"] and result["error"], bad
        for event_id in (4, 7, 8):
            for fields in ({}, {"param": ""}, {"param": "3"}, {"param": "4"},
                           {"param": 1}, {"param": "01"}, {"param": None}):
                result = trigger(event_id=event_id, expected_round=1, **fields)
                assert not result["ok"] and "参数" in result["error"], (event_id, fields)
        for event_id in (2, 4, 6, 7, 8):
            for round_fields in ({}, {"expected_round": 2}, {"expected_round": True}, {"expected_round": "1"}):
                result = trigger(event_id=event_id, param="11" if event_id == 2 else "2", **round_fields)
                assert not result["ok"] and "局次" in result["error"], (event_id, round_fields)
        for command in ("start_air_support", "trigger_air_support_countered"):
            result = console.call("referee_command", {"command": command, "team": "blue"}, timeout=5)
            assert result["ok"], result
        state = requests.get(url + "/api/state", timeout=3).json()
        assert state["airSupport"]["blue_shooter_status"] == 2
        assert state["lastEventCommand"] == {"event_id": 8, "param": "2"}
        legacy = console.call("referee_command", {"command": "trigger_hero_snipe"}, timeout=5)
        assert not legacy["ok"], legacy
        check_stopped_outposts(console, events)
        check_base_armor(console, events)
        check_outpost_health(console, url, events)
        check_rune_controls(console, url, events)
        check_paho_recovery(host, port, events)

        # A new subscription would receive a previously retained Event even if
        # the broker delivered the original live message with RETAIN cleared.
        subscribed.clear()
        peer.subscribe("Event", qos=0)
        assert subscribed.wait(5)
        try:
            unexpected = events.get(timeout=1.3)
        except queue.Empty:
            pass
        else:
            raise AssertionError(f"Unexpected repeated or retained Event: {unexpected}")
    finally:
        if console.connected:
            console.disconnect()
        peer.disconnect()
        peer.loop_stop()


def check_stopped_outposts(console, events):
    def command(name, **fields):
        return console.call("referee_command", {"command": name, "team": "blue", "expected_round": 1,
                            "expected_robot_id": 1, **fields}, timeout=5)

    for fields in ({"team": "other"}, {"expected_round": 2}, {"expected_robot_id": 103}, {"param": "111"}):
        assert not command("trigger_outpost_stopped", **fields)["ok"]
    assert not command("send_event", event_id=12)["ok"]
    assert command("trigger_outpost_stopped", team="red")["outcome"] == "own_team"
    assert command("set_outpost_status", status=2)["outcome"] == "published"
    assert events.get(timeout=4) == STOPPED_PACKET
    assert command("trigger_outpost_stopped")["outcome"] == "already_stopped"
    assert not command("set_outpost_status", status=1)["ok"]


def check_base_armor(console, events):
    def command(**fields):
        return console.call("referee_command", {
            "command": "set_base_protocol_state", "team": "blue", "status": 2, "shield": 0,
            "expected_round": 1, "expected_robot_id": 1, **fields}, timeout=5)

    for fields in ({"team": "other"}, {"expected_round": 2}, {"expected_round": True},
                   {"expected_robot_id": 103}, {"expected_robot_id": True}, {"param": "110"},
                   {"status": 3}, {"status": "2"}, {"status": True}, {"shield": -1}):
        assert not command(**fields)["ok"], fields
    assert not command(command="send_event", event_id=13)["ok"]
    assert command(team="red")["outcome"] == "own_team"
    assert command()["outcome"] == "published"
    assert events.get(timeout=4) == BASE_ARMOR_PACKET
    assert command()["outcome"] == "already_open"
    assert command(shield=10)["outcome"] == "already_open"
    assert command(status=1)["outcome"] == "updated"
    assert command()["outcome"] == "published"
    assert events.get(timeout=4) == BASE_ARMOR_PACKET


def check_outpost_health(console, url, events):
    def change(team, command, **fields):
        return console.call("referee_command", {"command": command, "team": team,
                            "expected_round": 1, **fields}, timeout=5)

    for team in OUTPOST_WIRES:
        for fields in ({"hp": -1}, {"hp": 1001}, {"hp": None}, {"hp": True},
                       {"hp": 0, "expected_round": 2}):
            assert not change(team, "set_outpost_hp", **fields)["ok"]
        state = requests.get(url + "/api/state", timeout=3).json()["globalUnitStatus"]
        assert state[f"{team}_outpost_health"] == state["outpost_max_health"] == 1000
        for cmd, fields, destroyed in (("set_outpost_hp", {"hp": 0}, True),
                                       ("set_outpost_hp", {"hp": 0}, False),
                                       ("adjust_outpost_hp", {"delta": -100}, False),
                                       ("set_outpost_hp", {"hp": 500}, False),
                                       ("adjust_outpost_hp", {"delta": -550}, True)):
            reply = change(team, cmd, **fields)
            assert reply == {"ok": True, "destroyed": destroyed}, reply
            if destroyed:
                assert events.get(timeout=4) == (OUTPOST_WIRES[team], 0, False)


def check_rune_controls(console, url, events):
    def command(name, **fields):
        return console.call("referee_command", {"command": name, "team": "blue", **fields}, timeout=5)

    def rune_state(team):
        return requests.get(url + "/api/state", timeout=3).json()["refereeInfoByTeam"][team]

    assert command("activate_rune", rune_type=2)["ok"]
    assert command("set_rune_metrics", activated_arms=4, average_rings=7.25, expected_round=1)["ok"]
    assert rune_state("blue")["average_rings"] == 7.25
    assert not command("send_event", event_id=3, param="10,9.6", expected_round=1)["ok"]
    assert rune_state("blue")["rune_status"] == 2
    for fields in ({}, {"rune_type": 0}, {"rune_type": True}, {"rune_type": "unknown"},
                   {"rune_type": 2, "expected_round": 2}):
        assert not command("finish_activate_rune", **fields)["ok"], fields
    for arms, rings in ((None, 9), (5, None), (4, 7.25), (11, 1), (True, 1),
                        ("5.1", 1), (5, 0), (5, "NaN"), (5, "1,2"), (10, "10.0001")):
        assert not command("finish_activate_rune", rune_type=2, expected_round=1,
                           activated_arms=arms, average_rings=rings)["ok"], (arms, rings)
    assert rune_state("blue")["rune_status"] == 2
    metrics = dict(activated_arms=10, average_rings="9.6")

    def complete(**values):
        return command("finish_activate_rune", rune_type=2, expected_round=1, **values)

    publish = MQTTPublisher._publish

    def reject_activation(publisher, topic, payload, qos=1):
        if topic == "Event" and payload == LARGE_ACTIVATION_PACKET[0]:
            return None
        return publish(publisher, topic, payload, qos=qos)

    with patch.object(MQTTPublisher, "_publish", reject_activation):
        partial = complete(**metrics)
    assert not partial["ok"] and "按原值重试（10,9.6）" in partial["error"], partial
    assert events.get(timeout=4) == LARGE_SCORE_PACKET
    changed_metrics = {**metrics, "average_rings": "9.5"}
    for refused in (command("set_rune_metrics", expected_round=1, **changed_metrics), complete(**changed_metrics)):
        assert not refused["ok"] and "10,9.6 已提交，请按原值" in refused["error"], refused
    assert rune_state("blue")["average_rings_text"] == "9.6"
    assert complete(**metrics) == {"ok": True, "submitted_events": [4]}
    assert events.get(timeout=4) == LARGE_ACTIVATION_PACKET

    assert command("activate_rune", rune_type=2)["ok"]
    # Refuse the first submission at Paho, before any Event reaches the broker.
    original_publish = mqtt.Client.publish

    def reject_score(client, topic, payload=None, *args, **kwargs):
        if topic == "Event" and payload == bytes.fromhex("08 03 12 06 31 30 2c 39 2e 35"):
            receipt = mqtt.MQTTMessageInfo(mid=0)
            receipt.rc = mqtt.MQTT_ERR_NO_CONN
            return receipt
        return original_publish(client, topic, payload, *args, **kwargs)

    with patch.object(mqtt.Client, "publish", reject_score):
        first = complete(**changed_metrics)
    assert not first["ok"] and "成绩未提交（事件 3），激活通知未发送（事件 4），可修改成绩后重试" in first["error"], first
    assert rune_state("blue")["rune_status"] == 2
    assert command("set_rune_metrics", expected_round=1, **metrics)["ok"]
    assert rune_state("blue")["average_rings_text"] == "9.6"
    assert complete(**metrics) == {"ok": True, "submitted_events": [3, 4]}
    assert events.get(timeout=4) == LARGE_SCORE_PACKET
    assert events.get(timeout=4) == LARGE_ACTIVATION_PACKET
    assert rune_state("blue")["rune_status"] == 3
    assert rune_state("blue")["activated_arms"] == rune_state("blue")["average_rings"] == 0
    repeated = complete(**metrics)
    assert not repeated["ok"] and "已处于已激活状态" in repeated["error"], repeated
    assert command("set_round_config", current_round=2)["ok"]
    assert rune_state("blue")["rune_status"] == 1
    deadline = time.monotonic() + 5
    while True:
        result = command("finish_activate_rune", rune_type=1, expected_round=2)
        if result["ok"]:
            break
        assert "正在同步" in result["error"] and time.monotonic() < deadline, result
        time.sleep(.05)
    assert result["submitted_events"] == [4], result
    assert events.get(timeout=4) == (bytes.fromhex("08 04 12 01 31"), 0, False)
    assert rune_state("blue")["rune_status"] == 3
    assert command("reset_activate_rune", rune_type=2)["ok"]
    assert rune_state("blue")["rune_status"] == 1

    # Run the same 10 Hz event/HP timeline served to the web console.
    status = console.call("simulation_control", {"action": "start", "mode": "quick", "speed": 4}, timeout=5)
    assert status["status"] == "running", status
    assert all(status["features"].values()), status
    assert events.get(timeout=10) == (bytes.fromhex("08 04 12 01 31"), 0, False)
    assert rune_state("red")["rune_status"] == 3
    assert events.get(timeout=12) == (bytes.fromhex("08 01 12 05 31 30 33 2c 31"), 0, False)
    assert events.get(timeout=12) == (bytes.fromhex("08 01 12 05 36 2c 31 30 33"), 0, False)
    assert events.get(timeout=18) == STOPPED_PACKET
    assert events.get(timeout=6) == (OUTPOST_WIRES["blue"], 0, False)
    snapshot = requests.get(url + "/api/state", timeout=3).json()
    state = snapshot["globalUnitStatus"]
    assert state["blue_outpost_health"] == 0 < state["red_outpost_health"] <= 1000
    restore = command("set_outpost_hp", hp=500, expected_round=snapshot["gameStatus"]["current_round"])
    assert restore == {"ok": True, "destroyed": False}, restore
    assert events.get(timeout=3) == (OUTPOST_WIRES["blue"], 0, False)
    status = console.call("simulation_control", {"action": "stop"}, timeout=5)
    assert status["status"] == "stopped"


def check_paho_recovery(host, port, events):
    state = StateManager()
    publisher = MQTTPublisher(state, host, port, client_id="rm27_outpost_recovery_check")
    publisher.client.max_inflight_messages_set(1)

    check = unittest.TestCase()

    def pump_until(complete):
        deadline = time.monotonic() + 5
        while not complete():
            assert time.monotonic() < deadline, "Timed out waiting for Paho"
            assert publisher.client.loop(timeout=.05) == mqtt.MQTT_ERR_SUCCESS

    try:
        publisher.client.connect(host, port)
        pump_until(lambda: publisher.connected)
        receipt = publisher._publish_game_status(state.get_state())
        pump_until(receipt.is_published)
        publisher.disconnect()
        # Model the short interval before the application receives its loss
        # callback, with a real Paho client that already has no socket.
        publisher.connected = True
        with check.assertRaisesRegex(ValueError, "MQTT 未接受"):
            publisher.publish_event(7, "2")
        state.set_round_config(current_round=2)
        refused = publisher._publish_game_status(state.get_state())
        assert refused.rc == mqtt.MQTT_ERR_NO_CONN and publisher._published_round is None
        publisher.connected = False
        publisher.client.reconnect()
        pump_until(lambda: publisher.connected)
        # The network loop must leave CONNACK and enqueue the old QoS 1
        # backlog before this connection can establish the new round.
        if publisher._awaiting_replay:
            assert publisher._publish_game_status(state.get_state()) is None
            assert publisher._published_round is None
        pump_until(lambda: not publisher._awaiting_replay)
        # Hold PUBACK processing, with one QoS 1 packet filling the single
        # in-flight slot. GameStatus can be queued but has not reached the broker.
        blocker = publisher.client.publish("rm27_test/hold", b"hold", qos=1)
        receipt = publisher._publish_game_status(state.get_state())
        assert receipt.rc == mqtt.MQTT_ERR_SUCCESS and not receipt.is_published()
        with check.assertRaisesRegex(ValueError, "正在同步"):
            publisher.publish_event(8, "1")
        pump_until(lambda: blocker.is_published() and receipt.is_published())
        # Later periodic updates in this round do not block new events again.
        later = publisher._publish_game_status(state.get_state())
        assert not later.is_published()
        fresh = publisher.publish_event(8, "2")
        pump_until(lambda: fresh.is_published() and later.is_published())
        assert events.get(timeout=5) == (bytes.fromhex("08 08 12 01 32"), 0, False)
        publisher.select_robot(3)
        publisher.publish_robot_static_status()
        pump_until(publisher._static_identity_receipt.is_published)
        publisher.select_robot(103)
        def stop_red():
            return publisher.update_outpost_status("red", 2, expected_round=2, expected_robot_id=103)
        with check.assertRaisesRegex(ValueError, "机器人身份"):
            stop_red()
        blocker = publisher.client.publish("rm27_test/hold", b"hold static", qos=1)
        publisher.publish_robot_static_status()
        assert not publisher._static_identity_receipt.is_published()
        with check.assertRaisesRegex(ValueError, "机器人身份"):
            stop_red()
        pump_until(lambda: blocker.is_published() and publisher._static_identity_receipt.is_published())
        assert stop_red() == "published"
        assert events.get(timeout=5) == STOPPED_PACKET
    finally:
        publisher.disconnect()


class ControlEventChecks(unittest.TestCase):
    def test_result_decimal_boundaries(self):
        for param in ("5,1", "10,10", "10,9.6", "7,8.250", "7,+9.6", "7,9.6e+0"):
            validate_rune_result(param)
        for param in (None, "10", "7,", "7, 9", "7,9,6", "7,Inf", "7,10.00000000000000001",
                      "7,0.99999999999999999", "4,9", "１１,9"):
            with self.subTest(param=param), self.assertRaises(ValueError):
                validate_rune_result(param)

    def test_console_and_real_broker(self):
        incoming = []
        radar = []
        fire_event = PluginManager.fire_event

        async def record(manager, event_name, **kwargs):
            if event_name == BrokerEvents.MESSAGE_RECEIVED:
                msg = kwargs.get("message")
                if msg is not None and msg.topic == "Event":
                    incoming.append((bytes(msg.data), msg.qos, bool(msg.retain)))
                if msg is not None and msg.topic == "RadarInfoToClient":
                    radar.append(bytes(msg.data))
            return await fire_event(manager, event_name, **kwargs)

        with patch.object(PluginManager, "fire_event", record):
            asyncio.run(run_smoke(exercise=exercise_outpost_events))
        expected = [(bytes((8, event_id, 18, 1, ord(param))), 0, False)
                    for event_id, params in ((5, "1234"), (7, "12"), (4, "12"), (6, "1234"), (8, "12"))
                    for param in params]
        direct = [(wire, 0, False) for wire in OUTPOST_WIRES.values()]
        hp_changes = [packet for packet in direct for _ in range(2)]
        self.assertEqual(radar, [], "网页演示触发了旧雷达报文")
        large_events = [LARGE_SCORE_PACKET, LARGE_ACTIVATION_PACKET] * 2
        demo_and_recovery = [(bytes.fromhex(wire), 0, False) for wire in (
            "0804120131", "0804120131", "080112053130332c31", "08011205362c313033",
            "080c", "08021203313131", "08021203313131", "0808120132", "080c")]
        assembly = [(bytes((8, 15, 18, 1, code)), 0, False) for code in range(0x30, 0x39)]
        parameterless_notices = [HEAVY_BUFFER_PACKET] * 2 + [MODULE_INSTALLATION_PACKET] * 2
        self.assertEqual(incoming, list(ELIMINATION_PACKETS.values()) + parameterless_notices + assembly + direct
                         + expected + [STOPPED_PACKET] + [BASE_ARMOR_PACKET] * 2 + hp_changes + large_events
                         + demo_and_recovery)

    def test_base_armor_failed_publish_identity_and_round(self):
        for robot, own, opponent in ((3, "red", "blue"), (103, "blue", "red")):
            with self.subTest(robot=robot):
                state = StateManager()
                publisher = MQTTPublisher(state)
                publisher.select_robot(robot)
                publisher.client = Mock()
                original_shield = state.global_unit_status[f"{opponent}_base_shield"]

                def change(**fields):
                    return publisher.update_base_protocol_state(
                        fields.get("team", opponent), fields.get("status", 2), fields.get("shield", 0),
                        expected_round=fields.get("expected_round", 1), expected_robot_id=fields.get("expected_robot_id", robot))

                with self.assertRaisesRegex(ValueError, "MQTT 未连接"):
                    change()
                publisher.connected = True
                with self.assertRaisesRegex(ValueError, "正在同步新局"):
                    change()
                publisher.client.publish.return_value.rc = mqtt.MQTT_ERR_SUCCESS
                publisher._publish_game_status(state.get_state())
                with self.assertRaisesRegex(ValueError, "机器人身份"):
                    change()
                publisher.client.publish.return_value = Mock(rc=mqtt.MQTT_ERR_SUCCESS)
                publisher.publish_robot_static_status()
                publisher._static_identity_receipt.is_published.return_value = False
                with self.assertRaisesRegex(ValueError, "机器人身份"):
                    change()
                publisher._static_identity_receipt.is_published.return_value = True
                for refusal in (mqtt.MQTT_ERR_NO_CONN, mqtt.MQTT_ERR_QUEUE_SIZE):
                    publisher.client.publish.return_value.rc = refusal
                    with self.assertRaisesRegex(ValueError, "MQTT 未接受"):
                        change(shield=123)
                    self.assertEqual(state.global_unit_status[f"{opponent}_base_status"], 0)
                    self.assertEqual(state.global_unit_status[f"{opponent}_base_shield"], original_shield)
                publisher.client.publish.return_value.rc = mqtt.MQTT_ERR_SUCCESS
                publisher.client.publish.reset_mock()
                original_hp = state.global_unit_status[f"{opponent}_base_health"]
                self.assertEqual(change(shield=None), "published")
                self.assertEqual(state.global_unit_status[f"{opponent}_base_shield"], original_shield)
                self.assertEqual(state.global_unit_status[f"{opponent}_base_health"], original_hp)
                self.assertEqual(change(shield=123), "already_open")
                self.assertEqual(change(team=own), "own_team")
                publisher.client.publish.assert_called_once_with("Event", BASE_ARMOR_PACKET[0], qos=0)
                self.assertEqual(state.get_events(), [], "base armor notice entered legacy automatic event queue")
                state.set_round_config(current_round=2)
                self.assertEqual(state.global_unit_status[f"{opponent}_base_status"], 0)
                with self.assertRaisesRegex(ValueError, "局次"):
                    change()
                with self.assertRaisesRegex(ValueError, "正在同步新局"):
                    change(expected_round=2)
                publisher._publish_game_status(state.get_state())
                self.assertEqual(change(expected_round=2), "published")
                for param in ("", "1", None, False):
                    with self.assertRaisesRegex(ValueError, "事件 13"):
                        publisher.publish_event(13, param, expected_round=2)

    def test_parameterless_notice_failure_and_explicit_retry(self):
        for event_id, packet in ((14, HEAVY_BUFFER_PACKET), (16, MODULE_INSTALLATION_PACKET)):
            with self.subTest(event_id=event_id):
                self.check_parameterless_notice_retry(event_id, packet[0])

    def check_parameterless_notice_retry(self, event_id, payload):
        state = StateManager()
        publisher = MQTTPublisher(state)
        publisher.client = Mock()
        with self.assertRaisesRegex(ValueError, "MQTT 未连接"):
            publisher.publish_event(event_id, expected_round=1)
        publisher.connected = True
        with self.assertRaisesRegex(ValueError, "正在同步"):
            publisher.publish_event(event_id, expected_round=1)
        publisher._published_round = 1
        publisher._round_status_receipt = Mock()
        publisher._round_status_receipt.is_published.return_value = False
        with self.assertRaisesRegex(ValueError, "正在同步"):
            publisher.publish_event(event_id, expected_round=1)
        publisher._round_status_receipt.is_published.return_value = True
        with self.assertRaisesRegex(ValueError, "局次"):
            publisher.publish_event(event_id, expected_round=2)
        publisher.client.publish.assert_not_called()
        for result_code in (mqtt.MQTT_ERR_QUEUE_SIZE, mqtt.MQTT_ERR_NO_CONN):
            publisher.client.publish.return_value.rc = result_code
            with self.assertRaisesRegex(ValueError, "MQTT 未接受"):
                publisher.publish_event(event_id, expected_round=1)
            publisher.client.publish.assert_called_with("Event", payload, qos=0)
        publisher.client.publish.reset_mock()
        publisher.client.publish.return_value.rc = mqtt.MQTT_ERR_SUCCESS
        publisher.publish_event(event_id, expected_round=1)
        publisher.client.publish.assert_called_once_with("Event", payload, qos=0)
        self.assertEqual(state.get_events(), [], "one-shot notice scheduled another event")

    def test_health_change_without_eliminator_only_starts_respawn(self):
        for action, value in (("set_robot_hp", 0), ("adjust_robot_hp", -10000), ("apply_penalty", 10000)):
            with self.subTest(action=action):
                state = StateManager()
                state.game_status["current_stage"] = 4
                getattr(state, action)(0, value)
                self.assertEqual(state.get_state()["globalUnitStatus"]["robot_health"][0], 0)
                self.assertTrue(state.respawn_info[1]["is_pending"])
                self.assertEqual([event["type"] for event in state.get_events()], ["robot_respawn_status"])

    def test_elimination_preserves_defined_ids_and_original_text(self):
        publisher = MQTTPublisher(StateManager())
        publisher.connected = True
        publisher._published_round = 1
        publisher._round_status_receipt = Mock()
        publisher.client = Mock()
        publisher.client.publish.return_value.rc = mqtt.MQTT_ERR_SUCCESS
        for param in ("001,101", "5,5", "104,105", "8,109", "110,11", "111,10"):
            with self.subTest(param=param):
                publisher.publish_event(1, param, expected_round=1)
                wire = bytes((8, 1, 18, len(param))) + param.encode("ascii")
                publisher.client.publish.assert_called_with("Event", wire, qos=0)

    def test_demo_elimination_uses_current_round_and_emits_once(self):
        for robot, expected in ((3, ["103,1", "6,103"]), (103, ["3,101", "106,3"])):
            with self.subTest(robot=robot):
                state = StateManager()
                state.select_robot(robot)
                publisher = Mock()
                engine = MatchSimulationEngine(state, mqtt_publisher=publisher, clock=lambda: 0)
                engine.control("start", mode="quick")
                engine.tick(now=61)
                engine.tick(now=62)
                calls = [call for call in publisher.publish_event.call_args_list if call.args[0] == 1]
                self.assertEqual([call.args[1] for call in calls], expected)
                self.assertTrue(all(call.kwargs == {"expected_round": 1} for call in calls))
                self.assertEqual([event["param"] for event in engine.get_status()["recent_events"]
                                  if event["event_id"] == 1], expected)

    def test_outpost_refused_publish_can_retry(self):
        state = StateManager()
        publisher = MQTTPublisher(state)
        publisher.client = Mock()
        def change(hp):
            return publisher.update_outpost_health("blue", hp, relative=False, expected_round=1)

        state.update_outpost_status("blue", 2, expected_round=1, expected_robot_id=1, notify_stopped=Mock())
        self.assertFalse(change(500))
        self.assertEqual(state.get_state()["globalUnitStatus"]["blue_outpost_status"], 2)
        with self.assertRaisesRegex(ValueError, "MQTT 未连接"):
            change(0)
        publisher.connected = True
        with self.assertRaisesRegex(ValueError, "正在同步"):
            change(0)
        publisher._published_round = 1
        publisher._round_status_receipt = Mock()
        publisher.client.publish.return_value.rc = mqtt.MQTT_ERR_NO_CONN
        with self.assertRaisesRegex(ValueError, "MQTT 未接受"):
            change(0)
        self.assertEqual(state.get_state()["globalUnitStatus"]["blue_outpost_health"], 500)
        self.assertEqual(state.get_events(), [])
        publisher.client.publish.return_value.rc = mqtt.MQTT_ERR_SUCCESS
        publisher.client.publish.reset_mock()
        self.assertTrue(change(0))
        self.assertEqual(state.get_state()["globalUnitStatus"]["blue_outpost_status"], 3)
        self.assertFalse(change(0))
        publisher._publish_pending_events()
        publisher.client.publish.assert_called_once_with("Event", OUTPOST_WIRES["blue"], qos=0)
        self.assertFalse(change(500))
        self.assertEqual(state.get_state()["globalUnitStatus"]["blue_outpost_status"], 2)

    def test_stop_requires_current_broker_identity(self):
        state = StateManager()
        publisher = MQTTPublisher(state)
        publisher.connected = True
        publisher.client = Mock()
        publisher.client.publish.return_value.rc = mqtt.MQTT_ERR_SUCCESS
        publisher._publish_game_status(state.get_state())
        publisher.select_robot(3)
        publisher.publish_robot_static_status()
        publisher.select_robot(103)

        def stop():
            return publisher.update_outpost_status("red", 2, expected_round=1, expected_robot_id=103)

        with self.assertRaisesRegex(ValueError, "机器人身份"):
            stop()
        snapshot = state.get_state()
        snapshot["robotStaticStatus"]["robot_id"] = 3
        publisher.publish_robot_static_status(snapshot)
        with self.assertRaisesRegex(ValueError, "机器人身份"):
            stop()
        receipt = Mock(rc=mqtt.MQTT_ERR_SUCCESS)
        receipt.is_published.return_value = False
        publisher.client.publish.return_value = receipt
        publisher.publish_robot_static_status()
        with self.assertRaisesRegex(ValueError, "机器人身份"):
            stop()
        receipt.is_published.return_value = True
        later = Mock(rc=mqtt.MQTT_ERR_SUCCESS)
        later.is_published.return_value = False
        publisher.client.publish.return_value = later
        publisher.publish_robot_static_status()
        publisher.client.publish.return_value = Mock(rc=mqtt.MQTT_ERR_NO_CONN)
        with self.assertRaisesRegex(ValueError, "MQTT 未接受"):
            stop()
        self.assertEqual(state.get_state()["globalUnitStatus"]["red_outpost_status"], 1)
        publisher.client.publish.return_value = later
        self.assertEqual(stop(), "published")
        publisher.client.publish.assert_called_with("Event", STOPPED_PACKET[0], qos=0)
        self.assertEqual(stop(), "already_stopped")
        publisher._on_connect(publisher.client, None, {}, 0)
        self.assertIsNone(publisher._static_identity_receipt)

    def test_failed_demo_stop_needs_explicit_current_retry(self):
        for next_action in ("retry", "switch", "new_round", "destroy"):
            with self.subTest(next_action=next_action):
                state = StateManager()
                publisher = MQTTPublisher(state)
                publisher.select_robot(3)
                publisher.client = Mock()
                engine = MatchSimulationEngine(state, mqtt_publisher=publisher, clock=lambda: 0)
                engine.control("start", features={"hp": False})
                engine.tick(now=66)
                ticket = state.pending_outpost_stops["blue"]
                publisher.connected = True
                publisher.client.publish.return_value.rc = mqtt.MQTT_ERR_SUCCESS
                publisher._publish_game_status(state.get_state())
                publisher.publish_robot_static_status()
                publisher.client.publish.reset_mock()
                engine.tick(now=67)
                publisher.client.publish.assert_not_called()
                if next_action == "retry":
                    self.assertEqual(publisher.update_outpost_status(
                        "blue", 2, expected_round=1, expected_robot_id=3), "published")
                    publisher.client.publish.assert_called_once_with("Event", STOPPED_PACKET[0], qos=0)
                elif next_action == "switch":
                    publisher.select_robot(103)
                elif next_action == "new_round":
                    state.set_round_config(current_round=2)
                else:
                    publisher.update_outpost_health("blue", 0, relative=False, expected_round=1)
                publisher.client.publish.reset_mock()
                self.assertFalse(publisher.publish_demo_outpost_stop("blue", ticket))
                publisher.client.publish.assert_not_called()

    def test_demo_outpost_transition(self):
        for robot, events, hp, already_zero, offline, expected in (
                (3, True, True, False, False, ["111"]), (103, True, True, False, False, ["11"]),
                (3, True, True, False, True, ["111"]), (3, False, True, False, False, []),
                (3, True, False, False, False, []), (3, True, True, True, False, [])):
            with self.subTest(robot=robot, events=events, hp=hp, already_zero=already_zero, offline=offline):
                state = StateManager()
                state.select_robot(robot)
                publisher = Mock()
                engine = MatchSimulationEngine(state, mqtt_publisher=publisher, clock=lambda: 0)
                engine.control("start", mode="quick", features={"positions": False, "hp": hp, "events": events})
                engine.tick(now=68)
                if already_zero:
                    state.update_outpost_health("blue", 0, relative=False, expected_round=1, notify_destroyed=Mock())
                if offline:
                    publisher.publish_event.side_effect = ValueError("MQTT 未连接")
                engine.tick(now=71)
                publisher.publish_event.side_effect = None
                engine.tick(now=72)
                calls = [call for call in publisher.publish_event.call_args_list if call.args[0] == 2]
                self.assertEqual([call.args[1] for call in calls], expected)
                self.assertTrue(all(call.kwargs == {"expected_round": 1} for call in calls))
                recent = engine.get_status()["recent_events"]
                self.assertEqual([item["param"] for item in recent if item["event_id"] == 2], expected)

    def test_default_demo_preserves_non_participating_robots(self):
        state = StateManager()
        engine = MatchSimulationEngine(state, clock=lambda: 0)
        engine.control("start")
        for robot_id in (4, 5, 104, 105):
            index = state.robot_ids.index(robot_id)
            state.set_robot_position(index, 9.0, 7.5, 123)
            state.set_robot_hp(index, 141)
        frame = engine.tick(now=71)
        snapshot = state.get_state()
        self.assertEqual([row["robot_id"] for row in frame["robots"]],
                         [1, 3, 6, 7, 101, 103, 106, 107])
        for row in frame["robots"]:
            index = state.robot_ids.index(row["robot_id"])
            self.assertEqual(row["index"], index)
            self.assertEqual(row["hp"], snapshot["globalUnitStatus"]["robot_health"][index])
            self.assertEqual(row["x"], snapshot["positions"][index]["x"])
        for robot_id in (4, 5, 104, 105):
            index = state.robot_ids.index(robot_id)
            self.assertEqual(snapshot["globalUnitStatus"]["robot_health"][index], 141)
            self.assertEqual(snapshot["positions"][index], {"x": 9.0, "y": 7.5, "angle": 123})

    def test_demo_reports_new_zero_after_manual_restore(self):
        for enabled in (True, False):
            with self.subTest(events=enabled):
                state = StateManager()
                publisher = Mock()
                engine = MatchSimulationEngine(state, mqtt_publisher=publisher, clock=lambda: 0)
                engine.control("start", features={"events": enabled})
                engine.tick(now=71)
                self.assertEqual(state.get_state()["globalUnitStatus"]["blue_outpost_health"], 0)
                state.update_outpost_health("blue", 500, relative=False, expected_round=1, notify_destroyed=Mock())
                engine.tick(now=72)
                engine.tick(now=73)
                calls = [call for call in publisher.publish_event.call_args_list if call.args[0] == 2]
                self.assertEqual([call.args for call in calls], [(2, "111")] * (2 if enabled else 0))
                recent = [item["id"] for item in engine.get_status()["recent_events"] if item["event_id"] == 2]
                self.assertEqual(len(set(recent)), 2 if enabled else 0)

    def test_can_correct_result_after_first_publish_fails(self):
        state = StateManager()
        state.activate_rune(2, "blue")
        state.set_rune_metrics(6, "7.5", "blue", expected_round=1)
        before = state.get_rune_status("blue")
        reject = Mock(side_effect=ValueError("MQTT 未接受事件"))
        with self.assertRaisesRegex(ValueError, "成绩未提交（事件 3），激活通知未发送（事件 4）"):
            state.finish_activate_rune(2, "blue", expected_round=1, arms=7, rings="8.25", publish=reject)
        reject.assert_called_once_with(3, "7,8.25")
        self.assertEqual(state.get_rune_status("blue"), before)

        publish = Mock()
        corrected = dict(expected_round=1, arms=8, rings="9", publish=publish)
        state.finish_activate_rune(2, "blue", **corrected)
        with self.assertRaisesRegex(ValueError, "已处于已激活状态"):
            state.finish_activate_rune(2, "blue", **corrected)
        self.assertEqual([entry.args for entry in publish.call_args_list], [(3, "8,9"), (4, "2")])
        self.assertEqual(state.get_rune_status("blue")["rune_status"], 3)

    def test_result_retry_after_partial_publish(self):
        state = StateManager()
        state.activate_rune(2, "blue")
        published = []

        def send(event_id, param):
            if event_id == 4:
                raise ValueError("MQTT 未接受事件")
            published.append((event_id, param))

        fields = dict(expected_round=1, arms="07", rings="8.250")
        with self.assertRaisesRegex(ValueError, "事件 3 已提交"):
            state.finish_activate_rune(2, "blue", publish=send, **fields)
        self.assertEqual(state.get_state()["refereeInfo"]["average_rings_text"], "8.250")
        with self.assertRaisesRegex(ValueError, "7,8.250 已提交"):
            state.set_rune_metrics(8, "9", "blue", expected_round=1)
        self.assertEqual(state.get_rune_status("blue")["average_rings_text"], "8.250")
        with self.assertRaisesRegex(ValueError, "按原值"):
            state.finish_activate_rune(2, "blue", publish=send, **{**fields, "arms": 10})
        state.finish_activate_rune(2, "blue", publish=lambda *packet: published.append(packet),
                                   **{**fields, "arms": 7})
        self.assertEqual(published, [(3, "7,8.250"), (4, "2")])
        self.assertEqual(state.get_rune_status("blue")["rune_status"], 3)

    def test_round_change_discards_partial_result(self):
        state = StateManager()
        state.activate_rune(2, "red")
        send = Mock(side_effect=[None, ValueError("连接断开")])
        with self.assertRaisesRegex(ValueError, "事件 3 已提交"):
            state.finish_activate_rune(2, "red", expected_round=1, arms=5, rings=1, publish=send)
        state.set_round_config(current_round=2)
        state.activate_rune(2, "red")
        packets = []
        with self.assertRaisesRegex(ValueError, "局次已变化"):
            state.finish_activate_rune(2, "red", expected_round=1, arms=5, rings=1,
                                       publish=lambda *packet: packets.append(packet))
        state.finish_activate_rune(2, "red", expected_round=2, arms=10, rings=10,
                                   publish=lambda *packet: packets.append(packet))
        self.assertEqual(packets, [(3, "10,10"), (4, "2")])

    def test_automatic_air_support_only_updates_local_state(self):
        state = StateManager()
        engine = MatchSimulationEngine(state, clock=lambda: 0)
        engine.control("start", mode="quick", features={"positions": False, "hp": False})
        engine.tick(now=30)
        self.assertEqual(state.get_state()["airSupport"]["active_team"], "blue")
        recent = engine.get_status()["recent_events"]
        self.assertIsNone(next(event["event_id"] for event in recent if event["key"] == "air_support"))
        published = [event["id"] for event in state.get_events()]
        self.assertIn(4, published)
        self.assertNotIn(3, published)
        self.assertNotIn(7, published)
        self.assertNotIn(8, published)

    def test_unavailable_broker_and_round_transition(self):
        state = StateManager()
        publisher = MQTTPublisher(state)
        publisher.client = Mock()
        with self.assertRaisesRegex(ValueError, "MQTT 未连接"):
            publisher.publish_event(5, "1")
        publisher.connected = True
        with self.assertRaisesRegex(ValueError, "正在同步"):
            publisher.publish_event(6, "2")
        publisher.client.publish.assert_not_called()
        publisher._published_round = 1
        publisher._round_status_receipt = Mock()
        publisher._round_status_receipt.is_published.return_value = True
        publisher.client.publish.return_value.rc = mqtt.MQTT_ERR_QUEUE_SIZE
        with self.assertRaisesRegex(ValueError, "MQTT 未接受"):
            publisher.publish_event(5, "3")
        publisher.client.publish.assert_called_once_with("Event", bytes.fromhex("08 05 12 01 33"), qos=0)
        publisher.client.publish.reset_mock()
        with self.assertRaisesRegex(ValueError, "MQTT 未接受"):
            publisher.publish_event(15, "0", expected_round=1)
        publisher.client.publish.assert_called_once_with("Event", bytes.fromhex("08 0f 12 01 30"), qos=0)

    def test_demo_activation_is_sent_once_or_skipped(self):
        for events_enabled, fail_publish, already_active, attempts in (
                (True, False, False, 1), (True, True, False, 1),
                (False, False, False, 0), (True, False, True, 0)):
            with self.subTest(events=events_enabled, offline=fail_publish, already_active=already_active):
                state = StateManager()
                publisher = Mock()
                if fail_publish:
                    publisher.publish_event.side_effect = ValueError("MQTT 未连接")
                engine = MatchSimulationEngine(state, mqtt_publisher=publisher, clock=lambda: 0)
                engine.control("start", mode="quick", features={
                    "positions": False, "hp": False, "events": events_enabled})
                if already_active:
                    state.finish_activate_rune(1, "red")
                engine.tick(now=24)
                publisher.publish_event.side_effect = None
                engine.tick(now=25)
                self.assertEqual(publisher.publish_event.call_count, attempts)
                if attempts:
                    publisher.publish_event.assert_called_with(4, "1", expected_round=1)
                self.assertEqual(state.get_rune_status("red")["rune_status"],
                                 3 if events_enabled else 1)


if __name__ == "__main__":
    unittest.main(verbosity=2)
