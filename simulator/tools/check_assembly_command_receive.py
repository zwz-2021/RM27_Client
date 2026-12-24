"""AT-007/012/046/061/062/063/065. Exercise the simulator's assembly callback offline."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from copy import deepcopy
from io import StringIO
import json
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from simulator.protocol.assembly_command import decode_assembly_command
from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.state_manager import StateManager


COMMAND = "AssemblyCommand"
ACCEPT = "AssemblyCommand 格式通过，"
REJECT = "MQTTPublisher: 拒绝 AssemblyCommand，"
IGNORE = "MQTTPublisher: 忽略 AssemblyCommand 留存报文"
REQUEST = bytes.fromhex("08001004")


class AssemblyCommandReceiveTest(unittest.TestCase):
    def setUp(self):
        self.output = self.enterContext(redirect_stdout(StringIO()))
        self.state = StateManager()
        with patch("simulator.server.mqtt_publisher.mqtt.Client"):
            self.pub = MQTTPublisher(self.state)
        self.client = self.pub.client
        self.client.is_connected.return_value = True
        self.connect()
        self.pub.select_robot(1)
        self.save_sample(3)
        self.state.set_tech_core_motion_state(basic_state=2, remain_time_step=45)
        self.state.set_last_event_command(15, "8")

    def connect(self):
        self.client.on_connect(self.client, None, {}, 0)
        self.client.on_subscribe(self.client, None, 1, (0,))

    def save_sample(self, position):
        view = self.state.get_state()
        self.state.set_tech_core_motion_state_sample(
            dict(basic_state=position, remain_time_all=0), expected_robot_id=view["currentRobotId"],
            expected_round=view["gameStatus"]["current_round"],
            expected_generation=view["techCoreMotionStateGeneration"])

    def snapshot(self):
        # Compare the whole console state, including economy, both core tools and the event draft.
        view = self.state.get_state()
        logs = [(r["source"], r["message"]) for r in view.pop("logs")]
        return deepcopy((view, self.state.event_queue, logs))

    def receive(self, payload, *, topic=COMMAND, qos=0, retain=False, client=None):
        offset = self.output.tell()
        msg = SimpleNamespace(topic=topic, payload=payload, qos=qos, retain=retain)
        self.client.on_message(self.client if client is None else client, None, msg)
        self.client.publish.assert_not_called()
        return [s for s in self.output.getvalue()[offset:].splitlines() if s.startswith((REJECT, IGNORE))]

    def check_result(self, before, errors, expected):
        view, queued, logs = before
        if expected is None:
            self.assertEqual(len(errors), 1, errors)
            self.assertTrue(errors[0].startswith(REJECT) and errors[0] != REJECT, errors)
        else:
            self.assertEqual(errors, [])
            logs.append(("MQTT", ACCEPT + json.dumps(expected, separators=(",", ":"))))
        self.assertEqual(self.snapshot(), (view, queued, logs))

    def check_request(self, payload, expected=None, **options):
        before = self.snapshot()
        self.check_result(before, self.receive(payload, **options), expected)

    def test_raw_fields_only_and_no_implicit_sender(self):
        # §2.2.21. Handwritten bytes keep operation zero separate from an absent operation.
        for raw, expected in (
                ("", {}), ("0800", dict(operation=0)), ("1000", dict(difficulty=0)),
                ("08001000", dict(operation=0, difficulty=0)), ("10040800", dict(operation=0, difficulty=4)),
                ("08011001", dict(operation=1, difficulty=1)), ("0802", dict(operation=2)),
                ("0801100208021000", dict(operation=2, difficulty=0)),
                ("08ffffffff0f108080808008", dict(operation=4294967295, difficulty=2147483648)),
                ("080310ffffffff0f", dict(operation=3, difficulty=4294967295)),
                ("1a04080010041b080110021c", {}), ("08018001011003", dict(operation=1, difficulty=3))):
            with self.subTest(raw=raw):
                self.check_request(bytes.fromhex(raw), expected, qos=1)
        # Neither the selected seat nor duplicated bytes identify the origin of a request.
        for robot in (101, 3, 6, 1, 1):
            self.pub.select_robot(robot)
            self.check_request(bytearray(REQUEST), dict(operation=0, difficulty=4))

    def test_malformed_occurrences_and_recovery(self):
        for raw in ("00", "08", "1080", "08011080", "0a000801", "10011200", "0d000000000801", "13141002",
                    "0880808080100800", "08021081808080101001", "10010880808080808080808002",
                    "08011a02ff", "08011b0801", "1b24", "080018ffffffffffffffffff02"):
            with self.subTest(raw=raw):
                self.check_request(bytes.fromhex(raw))
        for payload in (None, 0, "0801", [8, 1]):
            self.check_request(payload)
        self.check_request(REQUEST, dict(operation=0, difficulty=4))

    def test_local_size_and_depth_limits(self):
        padding = bytes((1 << 20) - 6)
        self.check_request(bytes.fromhex("10001afbff3f") + padding + b"\0")
        self.check_request(bytes.fromhex("10001afaff3f") + padding, dict(difficulty=0))
        for depth in (101, 100):
            grouped = b"\x1b" * depth + REQUEST + b"\x1c" * depth
            self.check_request(grouped + b"\x08\x02", dict(operation=2) if depth == 100 else None)

    def test_topic_qos_and_retained_replay(self):
        before = self.snapshot()
        for topic in (COMMAND.lower(), COMMAND + "/1", COMMAND + " ", "TechCoreMotionStateSync"):
            self.assertEqual(self.receive(REQUEST, topic=topic), [])
        self.assertEqual(self.receive(REQUEST, retain=True), [IGNORE])
        self.assertEqual(self.snapshot(), before)
        for qos in (-1, 2, True, False, "0", 1.0, None):
            with self.subTest(qos=qos):
                self.check_request(REQUEST, qos=qos)
        self.check_request(REQUEST, dict(operation=0, difficulty=4))

    def test_only_the_current_connection_and_view(self):
        self.check_request(REQUEST, client=SimpleNamespace(is_connected=lambda: True))
        self.client.is_connected.return_value = False
        self.check_request(REQUEST)
        self.client.is_connected.return_value = True
        self.client.on_disconnect(self.client, None, 1)
        self.check_request(REQUEST)
        self.connect()
        self.state.select_robot(101)
        self.check_request(REQUEST)
        self.pub.select_robot(101)
        self.check_request(REQUEST, dict(operation=0, difficulty=4))

    def test_inflight_requests_and_recovery(self):
        for change in ("seat", "state-seat", "round", "reset", "reconnect", "sample", "stop"):
            with self.subTest(change=change):
                entered, resume, timed_out = Event(), Event(), Event()

                def delayed(topic, payload):
                    entered.set()
                    if not resume.wait(5):
                        timed_out.set()
                    return decode_assembly_command(topic, payload)

                with patch("simulator.server.mqtt_publisher.decode_assembly_command", delayed), \
                        ThreadPoolExecutor(max_workers=1) as worker:
                    future = worker.submit(self.receive, REQUEST)
                    try:
                        self.assertTrue(entered.wait(5))
                        # Return to the same IDs. Stale input must still be rejected.
                        if change in ("seat", "state-seat"):
                            owner = self.pub if change == "seat" else self.state
                            owner.select_robot(101)
                            owner.select_robot(1)
                        elif change == "round":
                            self.state.set_round_config(current_round=2)
                            self.state.set_round_config(current_round=1)
                        elif change == "reset":
                            self.state.reset_all()
                        elif change == "reconnect":
                            self.client.on_disconnect(self.client, None, 1)
                            self.connect()
                        elif change == "sample":
                            self.save_sample(1)
                        else:
                            self.pub.stop()
                        before = self.snapshot()
                    finally:
                        resume.set()
                    errors = future.result(timeout=5)
                self.assertFalse(timed_out.is_set(), "a lock blocked a context change during parsing")
                expected = dict(operation=0, difficulty=4) if change == "sample" else None
                self.check_result(before, errors, expected)
                if change == "stop":
                    self.check_request(REQUEST)
                else:
                    self.check_request(bytes.fromhex("1000"), dict(difficulty=0))


if __name__ == "__main__":
    unittest.main()
