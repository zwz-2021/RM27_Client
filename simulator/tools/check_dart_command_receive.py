"""AT-006/051/062/063. Feed §2.2.29 bytes to the simulator's Paho callback without a broker."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
import json
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from simulator.protocol.dart import decode_dart_command
from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.state_manager import StateManager


COMMAND = "DartCommand"
ACCEPT = f"{COMMAND} 格式通过，"
REJECT = f"MQTTPublisher: 拒绝 {COMMAND}，"
IGNORE = f"MQTTPublisher: 忽略 {COMMAND} 留存报文"
CONFIRM = bytes.fromhex("1801")


class DartCommandReceiveTest(unittest.TestCase):
    def setUp(self):
        self.output = self.enterContext(redirect_stdout(StringIO()))
        self.state = StateManager()
        with patch("simulator.server.mqtt_publisher.mqtt.Client"):
            self.pub = MQTTPublisher(self.state)
        self.client = self.pub.client
        self.client.is_connected.return_value = True
        self.connect()
        self.pub.select_robot(6)
        # A launch on red used to close its gate. A sparse command used to reset the target.
        self.state.set_dart_status_sync(4, 2, "red")
        self.state.set_dart_status_sync(3, 1, "blue")

    def connect(self):
        self.client.on_connect(self.client, None, {}, 0)
        self.client.on_subscribe(self.client, None, 1, (0,))

    def snapshot(self):
        view = self.state.get_state()
        demo = {k: view[k] for k in ("currentRobotId", "dartStatus", "dartStatusByTeam", "selectedDartTeam",
                                     "lastEventCommand", "sentryStatusSync", "lastSentryCtrlResult",
                                     "robotPerformanceSelectionSync")}
        demo["queued"] = list(self.state.event_queue)
        receipts = [(r["source"], r["message"]) for r in view["logs"] if r["message"].startswith(ACCEPT)]
        return demo, receipts

    def receive(self, payload, *, topic=COMMAND, client=None, qos=0, retain=False):
        offset = self.output.tell()
        msg = SimpleNamespace(topic=topic, payload=payload, retain=retain, qos=qos)
        self.client.on_message(self.client if client is None else client, None, msg)
        self.client.publish.assert_not_called()
        return [line for line in self.output.getvalue()[offset:].splitlines() if line.startswith((REJECT, IGNORE))]

    def check_receipt(self, before, errors, expected):
        demo, receipts = before
        if expected is None:
            self.assertEqual(len(errors), 1)
            self.assertTrue(errors[0].startswith(REJECT) and errors[0] != REJECT, errors)
        else:
            self.assertEqual(errors, [])
            # Check bool vs integer, field order, and omitted vs explicit false.
            receipts.append(("MQTT", ACCEPT + json.dumps(expected, separators=(",", ":"))))
        self.assertEqual(self.snapshot(), (demo, receipts))

    def check_command(self, payload, expected=None, **options):
        before = self.snapshot()
        errors = self.receive(payload, **options)
        self.check_receipt(before, errors, expected)

    def test_sparse_requests_only_record_supplied_fields(self):
        # Independent bytes, including all presence masks and the five target codes.
        for raw, expected in (
                ("080510001801", dict(target_id=5, open=False, launch_confirm=True)), ("", {}),
                ("0800", dict(target_id=0)), ("1000", dict(open=False)), ("1800", dict(launch_confirm=False)),
                ("08011001", dict(target_id=1, open=True)), ("08021801", dict(target_id=2, launch_confirm=True)),
                ("18001001", dict(open=True, launch_confirm=False)),
                ("180110000803", dict(target_id=3, open=False, launch_confirm=True)),
                ("080410011801080010001800", dict(target_id=0, open=False, launch_confirm=False)),
                ("08ffffffff0f", dict(target_id=4294967295)), ("0806", dict(target_id=6)),
                ("220410021802231002180224188100", dict(launch_confirm=True)), ("2001", {})):
            with self.subTest(raw=raw):
                self.check_command(bytes.fromhex(raw), expected, qos=1)
        for robot in (106, 3, 101):
            self.pub.select_robot(robot)
            self.check_command(bytearray(CONFIRM), dict(launch_confirm=True))

    def test_bad_occurrences_cannot_be_hidden_by_good_fields(self):
        for raw in ("1002", "1802", "08051002", "10021000", "18021801", "10011002", "18ffffffff0f1800",
                    "0a000801", "12001001", "1a001800", "0880808080100801", "08011880", "180100",
                    "18012202ff", "0801231002", "1001232c", "18012080808080808080808002"):
            with self.subTest(raw=raw):
                self.check_command(bytes.fromhex(raw))
        for payload in (None, 1, "1801", [24, 1]):
            self.check_command(payload)
        self.check_command(CONFIRM, dict(launch_confirm=True))

    def test_complete_extensions_either_side_of_the_local_limit(self):
        padding = bytes((1 << 20) - 6)
        self.check_command(bytes.fromhex("100022fbff3f") + padding + b"\0")
        self.check_command(bytes.fromhex("100022faff3f") + padding, dict(open=False))

    def test_exact_topic_replay_and_qos(self):
        before = self.snapshot()
        for topic in (COMMAND.lower(), COMMAND + "/6", "DartSelectTargetStatusSync"):
            self.assertEqual(self.receive(CONFIRM, topic=topic), [])
        self.assertEqual(self.receive(CONFIRM, retain=True), [IGNORE])
        self.assertEqual(self.snapshot(), before)
        for qos in (-1, 2, True, 1.0, "0"):
            with self.subTest(qos=qos):
                self.check_command(CONFIRM, qos=qos)
        self.check_command(CONFIRM, dict(launch_confirm=True), qos=0)

    def test_only_the_current_connection_and_view(self):
        self.check_command(CONFIRM, client=SimpleNamespace(is_connected=lambda: True))
        self.client.is_connected.return_value = False
        self.check_command(CONFIRM)
        self.client.is_connected.return_value = True
        self.client.on_disconnect(self.client, None, 1)
        self.check_command(CONFIRM)
        self.connect()
        self.state.select_robot(106)
        self.check_command(CONFIRM)
        self.pub.select_robot(106)
        self.check_command(CONFIRM, dict(launch_confirm=True))

    def test_changes_during_decode_and_recovery(self):
        for change in ("seat", "state-seat", "round", "reset", "reconnect", "edit", "stop"):
            with self.subTest(change=change):
                entered, resume, timed_out = Event(), Event(), Event()

                def delayed(payload):
                    entered.set()
                    if not resume.wait(5):
                        timed_out.set()
                    return decode_dart_command(payload)

                with patch("simulator.server.mqtt_publisher.decode_dart_command", delayed), \
                        ThreadPoolExecutor(max_workers=1) as worker:
                    future = worker.submit(self.receive, CONFIRM)
                    try:
                        self.assertTrue(entered.wait(5))
                        if change in ("seat", "state-seat"):
                            owner = self.pub if change == "seat" else self.state
                            owner.select_robot(106)
                            owner.select_robot(6)
                        elif change == "round":
                            self.state.set_round_config(current_round=2)
                            self.state.set_round_config(current_round=1)
                        elif change == "reset":
                            self.state.reset_all()
                        elif change == "reconnect":
                            self.client.on_disconnect(self.client, None, 1)
                            self.connect()
                        elif change == "edit":
                            self.state.set_dart_status_sync(5, 2, "red")
                        else:
                            self.pub.stop()
                        before = self.snapshot()
                    finally:
                        resume.set()
                    errors = future.result(timeout=5)
                self.assertFalse(timed_out.is_set(), "a lock blocked the change while parsing")
                self.check_receipt(before, errors, dict(launch_confirm=True) if change == "edit" else None)
                if change == "stop":
                    self.check_command(CONFIRM)
                else:
                    self.check_command(bytes.fromhex("1000"), dict(open=False))


if __name__ == "__main__":
    unittest.main()
