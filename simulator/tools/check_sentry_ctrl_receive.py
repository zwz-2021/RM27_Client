"""AT-006/050/062/063. Exercise the simulator's Paho callback without a broker."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from threading import Event
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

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
        self.prerequisites()

    def prerequisites(self):
        view = self.state.get_state()
        self.pub._publish_game_status(view)
        self.pub._publish_robot_static_status(view)
        self.client.publish.reset_mock()
        self.assertEqual(self.pub.console_state()["sentryCtrlWait"], "")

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
        self.prerequisites()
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
        self.prerequisites()
        form.update(result_code=4294967295, expected_mqtt_generation=self.pub.connection_generation)
        self.assertEqual(self.pub.submit_sentry_ctrl_result(form), "submitted")
        self.client.publish.assert_called_once_with(RESULT, bytes.fromhex("080710ffffffff0f"), qos=0)
        self.assertEqual(self.snapshot()["sentryStatusSync"], before["sentryStatusSync"])
        self.accept(bytes.fromhex("0807"), 7, 1)

    def blocked(self, reason):
        view = self.pub.console_state()
        self.assertIn(reason, view["sentryCtrlWait"])
        form = dict(command="send_sentry_ctrl_result", command_id=7, result_code=0,
                    expected_generation=view["sentryCtrlGeneration"],
                    expected_mqtt_generation=view["mqttGeneration"])
        self.reject(bytes.fromhex("0807"))
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, reason):
            self.pub.submit_sentry_ctrl_result(form)
        self.assertEqual(self.snapshot(), before)
        self.client.publish.assert_not_called()

    def test_first_receipts_are_polled_without_waiting_or_replaying(self):
        self.state.set_round_config(current_round=2)
        self.state.set_round_config(current_round=1)
        view = self.state.get_state()
        self.blocked("局次")
        game, identity = (Mock(rc=0) for _ in range(2))
        game.is_published.return_value = identity.is_published.return_value = False
        with patch.object(self.client, "publish", side_effect=[game, identity]):
            self.pub._publish_game_status(view)
            self.pub._publish_robot_static_status(view)
        self.blocked("局次")
        game.is_published.return_value = True
        self.blocked("身份")
        identity.is_published.return_value = True
        # A new ordinary tick in the same epoch cannot hide the confirmed prerequisites.
        pending = Mock(rc=0)
        pending.is_published.return_value = False
        with patch.object(self.client, "publish", return_value=pending) as publish:
            self.pub._publish_game_status(view)
            self.pub._publish_robot_static_status(view)
            self.assertEqual([call.args[0] for call in publish.call_args_list], ["GameStatus", "RobotStaticStatus"])
        self.client.publish.assert_not_called()
        self.accept(bytes.fromhex("0807"), 7, 1)
        for receipt in (game, identity, pending):
            receipt.wait_for_publish.assert_not_called()

    def test_late_confirmation_does_not_rescue_input_waiting_for_the_publish_lock(self):
        self.state.reset_all()
        view = self.pub.console_state()
        form = dict(command="send_sentry_ctrl_result", command_id=7, result_code=0,
                    expected_generation=view["sentryCtrlGeneration"],
                    expected_mqtt_generation=view["mqttGeneration"])
        self.pub._publish_game_status(view)
        polled, confirmed = Event(), Event()

        def check_ack():
            value = confirmed.is_set()
            polled.set()
            return value

        with patch.object(self.client, "publish", return_value=SimpleNamespace(rc=0, is_published=check_ack)):
            self.pub._publish_robot_static_status(view)
        self.client.publish.reset_mock()
        before = self.snapshot()
        with ThreadPoolExecutor(max_workers=1) as worker:
            with self.pub._status_publish_lock:
                early = worker.submit(self.pub.submit_sentry_ctrl_result, form)
                try:
                    self.assertTrue(polled.wait(3), "did not check readiness on entry")
                finally:
                    confirmed.set()
            with self.assertRaisesRegex(ValueError, "身份"):
                early.result(timeout=3)
        self.client.publish.assert_not_called()
        self.assertEqual(self.snapshot(), before)
        self.assertEqual(self.pub.submit_sentry_ctrl_result(form), "submitted")
        self.client.publish.assert_called_once_with(RESULT, bytes.fromhex("08071000"), qos=0)

    def test_bad_or_wrong_prerequisites_invalidate_only_the_affected_receipt(self):
        view = self.state.get_state()
        for name, send, wrong in (
                ("局次", self.pub._publish_game_status, dict(view, gameStatus={"current_round": 2})),
                ("身份", self.pub._publish_robot_static_status, dict(view, robotStaticStatus={"robot_id": 106}))):
            for invalid in (wrong, dict(view, sentryCtrlGeneration="old"), {}):
                with self.subTest(name=name, invalid=list(invalid)):
                    send(invalid)
                    self.blocked(name)
                    send(view)
                    self.assertEqual(self.pub.console_state()["sentryCtrlWait"], "")
            for error in (None, SimpleNamespace(rc=4), OSError("failed")):
                with self.subTest(name=name, error=error), patch.object(self.client, "publish") as submit:
                    if isinstance(error, Exception):
                        submit.side_effect = error
                        with self.assertRaises(OSError):
                            send(view)
                    else:
                        submit.return_value = error
                        send(view)
                self.blocked(name)
                send(view)
                self.assertEqual(self.pub.console_state()["sentryCtrlWait"], "")
            for invalid_ack in (1, None, ValueError(), RuntimeError()):
                with self.subTest(name=name, ack=invalid_ack):
                    send(wrong)
                    with patch.object(self.client, "publish", return_value=Mock(rc=0)) as submit:
                        submit.return_value.is_published.side_effect = [invalid_ack] * 10
                        send(view)
                    self.blocked(name)
                    send(view)
                    self.assertEqual(self.pub.console_state()["sentryCtrlWait"], "")
        self.accept(bytes.fromhex("0807"), 7, 1)

    def test_ack_from_an_old_epoch_cannot_open_the_new_one(self):
        for change in ("seat", "reset", "reconnect"):
            with self.subTest(change=change):
                self.state.reset_all()
                stale = Mock(rc=0)
                stale.is_published.return_value = False
                view = self.state.get_state()
                with patch.object(self.client, "publish", return_value=stale):
                    self.pub._publish_game_status(view)
                    self.pub._publish_robot_static_status(view)
                if change == "seat":
                    self.pub.select_robot(106)
                    self.pub.select_robot(6)
                elif change == "reset":
                    self.state.reset_all()
                else:
                    self.client.on_disconnect(self.client, None, 1)
                    self.client.on_connect(self.client, None, {}, 0)
                    self.pub._publish_game_status(view)
                    self.pub._publish_robot_static_status(view)
                    self.client.on_subscribe(self.client, None, 1, (0,))
                stale.is_published.return_value = True
                self.blocked("局次")
                self.pub._publish_game_status(self.state.get_state())
                self.blocked("身份")
                self.prerequisites()
                self.accept(bytes.fromhex("0808"), 8, 2)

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
                else:
                    self.prerequisites()
                self.save_sample()
                self.accept(bytes.fromhex("0809"), 9, 3)


if __name__ == "__main__":
    unittest.main()
