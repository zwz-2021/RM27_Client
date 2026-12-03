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


def exercise_outpost_events(url, host, port, _videos):
    response = requests.get(url + "/api/health", timeout=3)
    response.raise_for_status()
    health = response.json()
    assert len(health["basicTopics"]) == 9 and "Event" not in health["basicTopics"]
    assert health["triggeredTopics"] == {"Event": [3, 4, 5, 6, 7, 8]}
    ready = threading.Event()
    subscribed = threading.Event()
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
    try:
        peer.connect(host, port)
        peer.loop_start()
        assert subscribed.wait(5) and ready.wait(5), "MQTT subscription or round missing"
        console.connect(url, transports=["websocket"], wait_timeout=5)

        def trigger(**fields):
            return console.call("referee_command", {"command": "send_event", **fields}, timeout=5)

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
        for event_id in (4, 6, 7, 8):
            for round_fields in ({}, {"expected_round": 2}, {"expected_round": True}, {"expected_round": "1"}):
                result = trigger(event_id=event_id, param="2", **round_fields)
                assert not result["ok"] and "局次" in result["error"], (event_id, round_fields)
        for command in ("start_air_support", "trigger_air_support_countered"):
            result = console.call("referee_command", {"command": command, "team": "blue"}, timeout=5)
            assert result["ok"], result
        state = requests.get(url + "/api/state", timeout=3).json()
        assert state["airSupport"]["blue_shooter_status"] == 2
        assert state["lastEventCommand"] == {"event_id": 8, "param": "2"}
        legacy = console.call("referee_command", {"command": "trigger_hero_snipe"}, timeout=5)
        assert not legacy["ok"], legacy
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
    assert command("finish_activate_rune", rune_type=2, expected_round=1,
                   activated_arms=10, average_rings="9.6")["ok"]
    assert events.get(timeout=4) == (bytes.fromhex("08 03 12 06 31 30 2c 39 2e 36"), 0, False)
    assert events.get(timeout=4) == (bytes.fromhex("08 04 12 01 32"), 0, False)
    assert rune_state("blue")["rune_status"] == 3
    assert rune_state("blue")["activated_arms"] == rune_state("blue")["average_rings"] == 0
    assert not command("finish_activate_rune", rune_type=2, expected_round=1)["ok"]
    assert command("set_round_config", current_round=2)["ok"]
    assert rune_state("blue")["rune_status"] == 1
    deadline = time.monotonic() + 5
    while True:
        result = command("finish_activate_rune", rune_type=1, expected_round=2)
        if result["ok"]:
            break
        assert "正在同步" in result["error"] and time.monotonic() < deadline, result
        time.sleep(.05)
    assert events.get(timeout=4) == (bytes.fromhex("08 04 12 01 31"), 0, False)
    assert rune_state("blue")["rune_status"] == 3
    assert command("reset_activate_rune", rune_type=2)["ok"]
    assert rune_state("blue")["rune_status"] == 1

    # Exercise the real 10 Hz demo with just its event timeline enabled.
    status = console.call("simulation_control", {"action": "start", "mode": "quick", "speed": 4,
                          "features": {"positions": False, "hp": False, "events": True}}, timeout=5)
    assert status["status"] == "running", status
    assert events.get(timeout=10) == (bytes.fromhex("08 04 12 01 31"), 0, False)
    assert rune_state("red")["rune_status"] == 3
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
        fire_event = PluginManager.fire_event

        async def record(manager, event_name, **kwargs):
            if event_name == BrokerEvents.MESSAGE_RECEIVED:
                msg = kwargs.get("message")
                if msg is not None and msg.topic == "Event":
                    incoming.append((bytes(msg.data), msg.qos, bool(msg.retain)))
            return await fire_event(manager, event_name, **kwargs)

        with patch.object(PluginManager, "fire_event", record):
            asyncio.run(run_smoke(exercise=exercise_outpost_events))
        expected = [(bytes((8, event_id, 18, 1, ord(param))), 0, False)
                    for event_id, params in ((5, "1234"), (7, "12"), (4, "12"), (6, "1234"), (8, "12"))
                    for param in params]
        self.assertEqual(incoming, expected + [(bytes.fromhex(wire), 0, False) for wire in
                                               ("0803120631302c392e36", "0804120132", "0804120131",
                                                "0804120131", "0808120132")])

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
