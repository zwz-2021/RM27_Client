"""AT-006/029/049/062/063. Exercise the §2.2.23 Paho callback without a broker."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
import json
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from simulator.protocol.performance_command import decode_performance_command
from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.state_manager import StateManager


COMMAND = "RobotPerformanceSelectionCommand"
TABLE = "robotPerformanceSelectionSync"
ACCEPT = f"MQTTPublisher: {COMMAND} 格式通过，"
REJECT = f"MQTTPublisher: 拒绝 {COMMAND}，"
IGNORE = f"MQTTPublisher: 忽略 {COMMAND} 留存报文"
AUTOMATIC = bytes.fromhex("1800")


class PerformanceCommandReceiveTest(unittest.TestCase):
    def setUp(self):
        self.log = self.enterContext(redirect_stdout(StringIO()))
        self.state = StateManager()
        with patch("simulator.server.mqtt_publisher.mqtt.Client"):
            self.pub = MQTTPublisher(self.state)
        self.client = self.pub.client
        self.client.is_connected.return_value = True
        self.connect()
        self.pub.select_robot(3)
        self.save_sample({"chassis": 0})
        self.state.set_robot_static_status(dict(performance_system_shooter=1, performance_system_chassis=2))
        self.state.set_sentry_status_sync(3, True, False)
        self.state.set_robot_performance_selection_sync(2, 1, 1)

    def connect(self):
        self.client.on_connect(self.client, None, {}, 0)
        self.client.on_subscribe(self.client, None, 1, (0,))

    def save_sample(self, fields):
        view = self.state.get_state()
        self.state.set_performance_sample(
            fields, expected_robot_id=view["currentRobotId"], expected_round=view["gameStatus"]["current_round"],
            expected_generation=view["performanceGeneration"])

    def snapshot(self):
        view = self.state.get_state()
        return {key: view[key] for key in (
            TABLE, "robotStaticStatus", "performanceSample", "performanceGeneration", "sentryStatusSample",
            "sentryStatusGeneration", "sentryStatusSync", "lastSentryCtrlResult", "sentryCtrlGeneration")}

    def receive(self, payload, *, topic=COMMAND, qos=0, retain=False, client=None):
        start = self.log.tell()
        message = SimpleNamespace(topic=topic, payload=payload, qos=qos, retain=retain)
        self.client.on_message(self.client if client is None else client, None, message)
        self.client.publish.assert_not_called()
        return [line for line in self.log.getvalue()[start:].splitlines()
                if line.startswith((ACCEPT, REJECT, IGNORE))]

    def accept(self, payload, expected, **options):
        before = self.snapshot()
        messages = self.receive(payload, **options)
        self.assertEqual(self.snapshot(), {**before, TABLE: expected})
        fields = self.state.get_robot_performance_selection_sync()
        self.assertEqual(fields, expected)
        self.assertTrue(all(type(value) is int for value in fields.values()))
        self.assertEqual(messages, [ACCEPT + json.dumps(expected, separators=(",", ":"))])

    def reject(self, payload, **options):
        before = self.snapshot()
        messages = self.receive(payload, **options)
        self.assertEqual(self.snapshot(), before)
        if options.get("topic", COMMAND) != COMMAND:
            self.assertEqual(messages, [])
        elif options.get("retain"):
            self.assertEqual(messages, [IGNORE])
        else:
            self.assertEqual(len(messages), 1)
            self.assertTrue(messages[0].startswith(REJECT) and messages[0] != REJECT, messages)

    def test_sparse_requests_replace_the_table_without_echo_or_defaults(self):
        # Independent wire examples. A missing field does not preserve a previous value.
        for raw, expected in (
                ("080210031801", dict(shooter=2, chassis=3, sentry_control=1)),  # Legacy smoke fixture.
                ("", {}), ("1800", dict(sentry_control=0)), ("1801", dict(sentry_control=1)),
                ("0800", dict(shooter=0)), ("1000", dict(chassis=0)),
                ("08011002", dict(shooter=1, chassis=2)), ("08011800", dict(shooter=1, sentry_control=0)),
                ("1080011802", dict(chassis=128, sentry_control=2)),
                ("1801100008001800", dict(shooter=0, chassis=0, sentry_control=0)),
                ("08ffffffff0f10ffffffff0f18ffffffff0f",
                 dict(shooter=4294967295, chassis=4294967295, sentry_control=4294967295)),
                ("220408011800231001241801", dict(sentry_control=1)), ("2001", {})):
            with self.subTest(raw=raw):
                self.accept(bytes.fromhex(raw), expected, qos=1)
        self.accept(bytearray(AUTOMATIC), dict(sentry_control=0))
        # Returning a copy matters for the pre-existing local inspection API.
        self.state.get_robot_performance_selection_sync().clear()
        self.state.get_state()[TABLE].clear()
        self.assertEqual(self.snapshot()[TABLE], dict(sentry_control=0))

    def test_malformed_occurrences_never_partially_update_the_table(self):
        for raw in ("00", "0801ff", "08011880", "0a000801", "15010203041001", "1a001800",
                    "0881808080100802", "1080808080101001", "1881808080101800", "1801188080808010",
                    "18002202ff", "0801231801", "1002232c", "18002080808080808080808002"):
            with self.subTest(raw=raw):
                self.reject(bytes.fromhex(raw))
        for invalid in (None, 1, "1800", [24, 0]):
            self.reject(invalid)
        self.accept(AUTOMATIC, dict(sentry_control=0))

    def test_complete_unknown_extensions_at_the_size_limit(self):
        padding = bytes((1 << 20) - 6)
        self.reject(bytes.fromhex("180022fbff3f") + padding + b"\0")
        self.accept(bytes.fromhex("180022faff3f") + padding, dict(sentry_control=0))

    def test_topic_replay_qos_and_connection_guards(self):
        for topic in (COMMAND.lower(), COMMAND + "/3", "RobotPerformanceSelectionSync"):
            self.reject(AUTOMATIC, topic=topic)
        self.reject(AUTOMATIC, retain=True)
        for qos in (-1, 2, True, 1.0, "0"):
            with self.subTest(qos=qos):
                self.reject(AUTOMATIC, qos=qos)
        self.reject(AUTOMATIC, client=SimpleNamespace(is_connected=lambda: True))
        self.client.is_connected.return_value = False
        self.reject(AUTOMATIC)
        self.client.is_connected.return_value = True
        self.client.on_disconnect(self.client, None, 1)
        self.reject(AUTOMATIC)
        self.connect()
        self.state.select_robot(103)
        self.reject(AUTOMATIC)
        self.pub.select_robot(103)
        self.accept(AUTOMATIC, dict(sentry_control=0))
        with patch.object(self.pub, "_stopping", True):
            self.reject(bytes.fromhex("1801"))

    def test_commander_sample_and_intervention_are_independent(self):
        self.pub.select_robot(106)
        view = self.state.get_state()
        self.state.set_sentry_status_sample(
            dict(posture_id=3, is_powered=True), expected_robot_id=106,
            expected_round=view["gameStatus"]["current_round"], expected_generation=view["sentryStatusGeneration"])
        # A selection must not clear an existing demo result or alter its posture.
        results = []
        self.state.submit_sentry_result(7, 0, robot_id=106, expected_context=self.state.request_context(),
                                        enqueue=results.append)
        self.assertEqual(results, [bytes.fromhex("08071000")])
        self.assertEqual(self.snapshot()["lastSentryCtrlResult"], dict(command_id=7, result_code=0))
        self.accept(AUTOMATIC, dict(sentry_control=0))
        self.reject(bytes.fromhex("188080808010"))
        self.pub.select_robot(3)
        self.assertEqual(self.snapshot()["performanceSample"], {"chassis": 0})

    def test_context_changes_during_decode_discard_only_old_input(self):
        for change in ("seat", "state-seat", "round", "reset", "reconnect", "sample", "stop"):
            with self.subTest(change=change):
                entered, resume, timed_out = Event(), Event(), Event()

                def delayed(payload):
                    entered.set()
                    if not resume.wait(5):
                        timed_out.set()
                    return decode_performance_command(payload)

                self.state.set_robot_performance_selection_sync(2, 1, 1)
                with patch("simulator.server.mqtt_publisher.decode_performance_command", delayed), \
                        ThreadPoolExecutor(max_workers=1) as worker:
                    future = worker.submit(self.receive, AUTOMATIC)
                    try:
                        self.assertTrue(entered.wait(5))
                        if change in ("seat", "state-seat"):
                            owner = self.pub if change == "seat" else self.state
                            owner.select_robot(103)
                            owner.select_robot(3)
                        elif change == "round":
                            self.state.set_round_config(current_round=2)
                            self.state.set_round_config(current_round=1)
                        elif change == "reset":
                            self.state.reset_all()
                        elif change == "reconnect":
                            self.client.on_disconnect(self.client, None, 1)
                            self.connect()
                        elif change == "sample":
                            self.save_sample({"shooter": 7})
                        else:
                            self.pub.stop()
                        expected = self.snapshot()
                    finally:
                        resume.set()
                    messages = future.result(timeout=5)
                self.assertFalse(timed_out.is_set(), "a lock blocked a context change while parsing")
                if change == "sample":
                    expected[TABLE] = dict(sentry_control=0)
                    self.assertEqual(messages, [ACCEPT + '{"sentry_control":0}'])
                else:
                    self.assertEqual(len(messages), 1)
                    self.assertTrue(messages[0].startswith(REJECT), messages)
                self.assertEqual(self.snapshot(), expected)
                if change == "stop":
                    self.reject(AUTOMATIC)
                else:
                    self.accept(bytes.fromhex("1801"), dict(sentry_control=1))


if __name__ == "__main__":
    unittest.main()
