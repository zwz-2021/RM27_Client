"""AT-006/050/062/063. Exercise the simulator's Paho callback without a broker."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from simulator.protocol.sentry_ctrl import decode_sentry_ctrl_command
from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.state_manager import StateManager


COMMAND = "SentryCtrlCommand"
RESULT = "SentryCtrlResult"


class SentryCtrlReceiveTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))
        self.state = StateManager()
        self.open_publisher()
        self.save_sample()

    def open_publisher(self):
        with patch("simulator.server.mqtt_publisher.mqtt.Client"):
            self.pub = MQTTPublisher(self.state)
        self.client = self.pub.client
        self.client.is_connected.return_value = True
        self.client.publish.return_value = SimpleNamespace(rc=0, is_published=lambda: True)
        self.connect()
        self.pub.select_robot(6)

    def connect(self):
        self.client.on_connect(self.client, None, {}, 0)
        self.client.on_subscribe(self.client, None, 1, (0,))

    def save_sample(self):
        view = self.state.get_state()
        self.state.set_sentry_status_sample(
            dict(posture_id=4294967295, is_powered=True),
            expected_robot_id=view["currentRobotId"], expected_round=view["gameStatus"]["current_round"],
            expected_generation=view["sentryStatusGeneration"])

    def snapshot(self):
        view = self.state.get_state()
        return {name: view[name] for name in ("sentryStatusSync", "lastSentryCtrlResult",
                                             "sentryStatusSample", "sentryStatusGeneration")}

    def receive(self, payload, *, topic=COMMAND, retain=False, qos=0, client=None):
        msg = SimpleNamespace(topic=topic, payload=payload, retain=retain, qos=qos)
        self.client.on_message(self.client if client is None else client, None, msg)

    def accept(self, payload, command_id, posture=None):
        # The legacy demo's effect and one response do not establish official permission or success.
        self.state.set_sentry_status_sync(2 if posture != 2 else 1, True, True)
        self.client.publish.reset_mock()
        before = self.snapshot()
        self.receive(payload)
        after = self.snapshot()
        self.client.publish.assert_called_once()
        self.assertEqual(self.client.publish.call_args.args[0], RESULT)
        self.assertEqual(after["lastSentryCtrlResult"]["command_id"], command_id)
        if posture is None:
            self.assertEqual(after["sentryStatusSync"], before["sentryStatusSync"])
        else:
            self.assertEqual(after["sentryStatusSync"]["posture_id"], posture)
        for key in ("sentryStatusSample", "sentryStatusGeneration"):
            self.assertEqual(after[key], before[key])

    def reject(self, payload, **options):
        self.client.publish.reset_mock()
        before = self.snapshot()
        self.receive(payload, **options)
        self.assertEqual(self.snapshot(), before)
        self.client.publish.assert_not_called()

    def test_defined_requests_only_change_the_demo(self):
        # §2.2.31 lists no command 2. Each hand-written request is independent of the encoder.
        for raw, number, posture in (
                ("0801", 1, None), ("0803", 3, None), ("0804", 4, None),
                ("0805", 5, None), ("0806", 6, None), ("0807", 7, 1), ("0808", 8, 2),
                ("0809", 9, 3), ("080a", 10, 1), ("080b", 11, 2), ("080c", 12, 3),
                ("0800080c0807", 7, 1), ("088700", 7, 1), ("120208011080808080100808", 8, 2),
                ("1b" * 100 + "0802" + "1c" * 100 + "0809", 9, 3)):
            with self.subTest(raw=raw):
                self.accept(bytes.fromhex(raw), number, posture)

    def test_missing_invalid_unknown_and_broken_requests_do_nothing(self):
        self.accept(bytes.fromhex("0809"), 9, 3)
        for raw in ("", "1000", "0800", "0802", "080d", "08ffffffff0f", "08070800", "08070802",
                    "0a000807", "08070d00000000", "088780808010", "0887808080100807",
                    "0807088780808010", "08878080808080808080020807", "08070880", "080700",
                    "08071880", "08071a02ff", "08071b24", "1b" * 101 + "1c" * 101 + "0807"):
            with self.subTest(raw=raw):
                self.reject(bytes.fromhex(raw))
        self.accept(bytes.fromhex("0807"), 7, 1)

    def test_complete_extensions_across_the_local_limit(self):
        padding = bytes((1 << 20) - 6)
        self.reject(bytes.fromhex("08071afbff3f") + padding + b"\0")
        self.accept(bytes.fromhex("08071afaff3f") + padding, 7, 1)

    def test_wrong_topic_replay_or_disconnected_client_cannot_act(self):
        wire = bytes.fromhex("0807")
        for topic in (COMMAND.lower(), COMMAND + "/6", RESULT):
            self.reject(wire, topic=topic)
        self.reject(wire, retain=True)
        self.reject(wire, qos=2)
        self.reject(wire, client=SimpleNamespace(is_connected=lambda: True))
        self.client.is_connected.return_value = False
        self.reject(wire)
        self.client.is_connected.return_value = True
        self.client.on_disconnect(self.client, None, 1)
        self.reject(wire)
        self.connect()
        self.accept(wire, 7, 1)

    def test_periodic_sample_edit_does_not_discard_or_duplicate_a_request(self):
        def edit_sample(payload):
            view = self.state.get_state()
            self.state.set_sentry_status_sample(
                dict(posture_id=3), expected_robot_id=view["currentRobotId"],
                expected_round=view["gameStatus"]["current_round"],
                expected_generation=view["sentryStatusGeneration"])
            return decode_sentry_ctrl_command(payload)

        self.client.publish.reset_mock()
        with patch("simulator.server.mqtt_publisher.decode_sentry_ctrl_command", edit_sample):
            self.receive(bytes.fromhex("0807"), qos=1)
        self.client.publish.assert_called_once()
        after = self.snapshot()
        self.assertEqual(after["sentryStatusSample"], dict(posture_id=3))
        self.assertEqual(after["sentryStatusSync"]["posture_id"], 1)
        self.assertEqual(after["lastSentryCtrlResult"], dict(command_id=7, result_code=0))
        self.client.publish.assert_called_once_with(RESULT, bytes.fromhex("08071000"), qos=0)

    def test_submit_error_does_not_apply_success_or_leave_a_reply_for_later(self):
        self.state.set_sentry_status_sync(2, True, True)
        view = self.pub.console_state()
        form = dict(command="send_sentry_ctrl_result", command_id=7, result_code=0,
                    expected_generation=view["sentryCtrlGeneration"],
                    expected_mqtt_generation=view["mqttGeneration"])
        before = self.snapshot()
        for error in (None, SimpleNamespace(), SimpleNamespace(rc=1), SimpleNamespace(rc=False),
                      SimpleNamespace(rc="0"), OSError("unavailable"), RuntimeError("queue error")):
            with self.subTest(error=error), patch.object(self.client, "publish") as submit:
                if isinstance(error, Exception):
                    submit.side_effect = error
                else:
                    submit.return_value = error
                self.receive(bytes.fromhex("0807"))
                self.assertEqual(self.snapshot(), before)
                with self.assertRaisesRegex(ValueError, "哨兵演示结果"):
                    self.pub.submit_sentry_ctrl_result(form)
                self.assertEqual(self.snapshot(), before)
                self.assertEqual(submit.call_count, 2)
                for call in submit.call_args_list:
                    self.assertEqual(call.args, (RESULT, bytes.fromhex("08071000")))
                    self.assertEqual(call.kwargs, {"qos": 0})

        self.client.publish.reset_mock()
        self.client.on_disconnect(self.client, None, 1)
        self.connect()
        with self.assertRaisesRegex(ValueError, "重连"):
            self.pub.submit_sentry_ctrl_result(form)
        self.client.publish.assert_not_called()
        form.update(result_code=4294967295, expected_mqtt_generation=self.pub.connection_generation)
        self.assertEqual(self.pub.submit_sentry_ctrl_result(form), "submitted")
        self.client.publish.assert_called_once_with(RESULT, bytes.fromhex("080710ffffffff0f"), qos=0)
        self.assertEqual(self.snapshot()["sentryStatusSync"], before["sentryStatusSync"])
        self.accept(bytes.fromhex("0807"), 7, 1)

    def test_old_request_does_not_survive_context_changes_during_decode(self):
        def change_context(change):
            if change == "seat":
                self.pub.select_robot(106)
                self.pub.select_robot(6)
            elif change == "round":
                self.state.set_round_config(current_round=2)
                self.state.set_round_config(current_round=1)
            elif change == "reset":
                self.state.reset_all()
            elif change == "reconnect":
                self.client.on_disconnect(self.client, None, 1)
                self.connect()
            elif change == "stop":
                self.pub.stop()

        for change in ("seat", "round", "reset", "reconnect", "stop"):
            with self.subTest(change=change):
                entered, release, timeout = Event(), Event(), Event()

                def delayed(payload):
                    entered.set()
                    if not release.wait(5):
                        timeout.set()
                    return decode_sentry_ctrl_command(payload)

                self.client.publish.reset_mock()
                with patch("simulator.server.mqtt_publisher.decode_sentry_ctrl_command", delayed), \
                        ThreadPoolExecutor(max_workers=1) as worker:
                    future = worker.submit(self.receive, bytes.fromhex("0807"))
                    try:
                        self.assertTrue(entered.wait(5))
                        change_context(change)
                        before = self.snapshot()
                    finally:
                        release.set()
                    future.result(timeout=5)
                self.assertFalse(timeout.is_set(), "a lock prevented the change while decoding")
                self.assertEqual(self.snapshot(), before)
                self.client.publish.assert_not_called()
                if change == "stop":
                    self.reject(bytes.fromhex("0807"))
                    self.open_publisher()
                self.save_sample()
                self.accept(bytes.fromhex("0809"), 9, 3)


if __name__ == "__main__":
    unittest.main()
