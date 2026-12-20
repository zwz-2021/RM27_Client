"""Offline checks for the simulated §2.2.27 downlink and its input boundaries."""

import contextlib
import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.state_manager import StateManager


TOPIC = "RuneStatusSync"
IDLE = "080110001d00000000"
PROGRESS = "080210041d0000e840"
FINISHED = "080310001d00000000"


class RuneStatusChecks(unittest.TestCase):
    def setUp(self):
        self.output = self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.state = StateManager()
        with patch("simulator.server.mqtt_publisher.mqtt.Client"):
            self.pub = MQTTPublisher(self.state)
        self.pub.connected = True
        self.pub.client.is_connected.return_value = True
        self.submit = self.pub.client.publish
        self.submit.return_value = SimpleNamespace(rc=0, is_published=lambda: True)
        self.pub.select_robot(3)

    def sample(self, snapshot, expected=None):
        self.submit.reset_mock()
        accepted = self.pub._publish_rune_status_sync(snapshot)
        if expected is None:
            self.assertFalse(accepted)
            self.submit.assert_not_called()
        else:
            self.assertTrue(accepted)
            self.submit.assert_called_once_with(TOPIC, bytes.fromhex(expected), qos=0)

    def test_all_infantry_take_only_their_own_detached_reading(self):
        self.state.activate_rune(2, "red")
        self.state.set_rune_metrics(4, "7.25", "red")
        self.state.activate_rune(1, "blue")
        self.state.finish_activate_rune(1, "blue")
        for robot in (3, 4, 5, 103, 104, 105):
            with self.subTest(robot=robot):
                self.pub.select_robot(robot)
                state = self.state.get_state()
                self.sample(state, PROGRESS if robot < 100 else FINISHED)
                del state["refereeInfoByTeam"]["red" if robot < 100 else "blue"]
                self.sample(state)
        old = self.state.get_state()
        self.state.set_round_config(current_round=2)
        self.sample(old, FINISHED)  # Serialization uses only this snapshot, never a second read.
        self.sample(self.state.get_state(), IDLE)

    def test_one_snapshot_per_tick_and_no_new_round_reading_before_game_status(self):
        def tick():
            self.submit.reset_mock()
            self.pub.running = True
            with (patch.object(self.pub._stop_event, "wait", side_effect=lambda _: setattr(self.pub, "running", False)),
                  patch.object(self.state, "get_state", wraps=self.state.get_state) as reads):
                self.pub._publish_loop_1hz()
                reads.assert_called_once_with(include_rune_action=True)
            topics = [c.args[0] for c in self.submit.call_args_list]
            self.assertIn("RobotStaticStatus", topics)
            if TOPIC in topics:
                self.assertLess(topics.index("RobotStaticStatus"), topics.index(TOPIC))
            return [c.args[1].hex() for c in self.submit.call_args_list if c.args[0] == TOPIC]

        self.assertEqual(tick(), [])
        self.pub._publish_game_status(self.state.get_state())
        self.state.activate_rune(2, "red")
        self.state.set_rune_metrics(4, "7.25", "red")
        # A console edit between two publications cannot tear one sampled tick.
        publish_static = self.pub._publish_robot_static_status

        def change_after_identity(snapshot):
            publish_static(snapshot)
            self.state.set_rune_metrics(2, "8.5", "red")

        with patch.object(self.pub, "_publish_robot_static_status", side_effect=change_after_identity):
            self.assertEqual(tick(), [PROGRESS])
        self.assertEqual(tick(), ["080210021d00000841"])
        self.state.set_round_config(current_round=2)
        self.assertEqual(tick(), [])
        self.pub._publish_game_status(self.state.get_state())
        self.assertEqual(tick(), [IDLE])
        self.assertNotIn("1Hz 发布错误", self.output.getvalue())

    def test_rejected_or_invalid_prerequisite_cannot_release_a_reading(self):
        def tick():
            self.pub.running = True
            self.submit.reset_mock()
            with patch.object(self.pub._stop_event, "wait", side_effect=lambda _: setattr(self.pub, "running", False)):
                self.pub._publish_loop_1hz()
            return [c.args[0] for c in self.submit.call_args_list]

        for topic in ("GameStatus", "RobotStaticStatus"):
            for receipt in (None, SimpleNamespace(), SimpleNamespace(rc=False),
                            SimpleNamespace(rc=0.0), SimpleNamespace(rc=15)):
                with self.subTest(topic=topic, receipt=receipt):
                    self.state.set_round_config(current_round=3 - self.state.get_state()["gameStatus"]["current_round"])
                    self.submit.side_effect = lambda name, *_a, **_k: receipt if name == topic else SimpleNamespace(rc=0, is_published=lambda: True)
                    self.pub._publish_game_status(self.state.get_state())
                    self.assertNotIn(TOPIC, tick())
                    self.submit.side_effect = None
                    self.pub._publish_game_status(self.state.get_state())
                    self.assertEqual(tick().count(TOPIC), 1)
        self.assertNotIn("1Hz 发布错误", self.output.getvalue())

    def test_unknown_scenario_is_not_a_zero_or_manual_reading(self):
        def context():
            return dict(expected_round=1, expected_generation=self.state.get_state()["runeScenario"]["generation"])

        self.state.activate_rune(2, "red")
        self.state.set_rune_metrics(4, "7.25", "red")
        self.state.begin_rune_scenario(**context())
        self.state.set_base_game_status(dict(stage_elapsed_sec=160, is_paused=True))
        self.state.start_scenario_rune(1, "red", **context())
        self.sample(self.state.get_state(), "080210001d00000000")
        self.state.set_base_game_status(dict(stage_elapsed_sec=180, is_paused=True))
        self.sample(self.state.get_state())
        self.pub.select_robot(103)
        self.sample(self.state.get_state(), IDLE)
        self.state.set_base_game_status(dict(stage_elapsed_sec=179, is_paused=True))
        self.sample(self.state.get_state())
        self.pub.select_robot(3)
        self.sample(self.state.get_state())
        self.state.end_rune_scenario(**context())
        self.sample(self.state.get_state(), PROGRESS)

    def test_no_fallback_to_console_or_other_roles(self):
        state = self.state.get_state()
        for key in ("robotStaticStatus", "refereeInfoByTeam", "currentRobotId"):
            self.sample({k: v for k, v in state.items() if k != key})
        for bad in (None, 3.0, True, "3", 103):
            self.sample(dict(state, currentRobotId=bad))
            self.sample(dict(state, robotStaticStatus={"robot_id": bad}))
            self.pub.current_robot_id = bad
            self.sample(state)
            self.pub.current_robot_id = 3
        for robot in (1, 6, 7, 101, 106, 107, 0, 2, 102, 203):
            self.pub.current_robot_id = robot
            self.sample(dict(state, currentRobotId=robot, robotStaticStatus={"robot_id": robot}))

    def test_optional_fields_preserve_zeros_and_skip_missing_reading(self):
        state = self.state.get_state()
        values = [("rune_status", 1, "0801"), ("activated_arms", 0, "1000"), ("average_rings", 0.0, "1d00000000")]
        for mask in range(8):
            fields = {k: v if mask & (1 << i) else None for i, (k, v, _) in enumerate(values)}
            wire = "".join(raw for k, _, raw in values if fields[k] is not None)
            for record in (fields, {k: v for k, v in fields.items() if v is not None}):
                with self.subTest(record=record):
                    state["refereeInfoByTeam"]["red"] = record
                    self.sample(state, wire or None)
        self.assertEqual(self.pub._format_publish_payload_for_log(TOPIC, b"\x08\x02"), '{"rune_status":2}')

    def test_bad_process_values_do_not_mutate_or_leak(self):
        self.state.activate_rune(2, "red")
        self.state.set_rune_metrics(4, "7.25", "red")
        state = self.state.get_state()
        valid = state["refereeInfoByTeam"]["red"]
        for key, invalid in {
            "rune_status": [False, 0, 4, 2.0, "2", None, 1, 3],
            "activated_arms": [-1, 11, 1.5, True, "1"],
            "average_rings": [-1, 11, float("inf"), float("nan"), 1e-50, True, "7.25"],
            "last_rune_activation": ["小能量机关", None],
            "result_pending": ["false", 0],
        }.items():
            for bad in invalid:
                with self.subTest(key=key, value=bad):
                    state["refereeInfoByTeam"]["red"] = dict(valid, **{key: bad})
                    self.sample(state)
        for rings in ("1e-50", "1e-1000", "NaN", "∞", "11", -1, True):
            with self.assertRaises(ValueError):
                self.state.set_rune_metrics(1, rings, "red")
        self.sample(self.state.get_state(), PROGRESS)
        self.state.set_rune_metrics(1, 2**-149, "red")
        self.sample(self.state.get_state(), "080210011d01000000")

    def test_pending_result_is_not_the_progress_and_does_not_block_other_team(self):
        self.state.activate_rune(2, "red")
        self.state.set_rune_metrics(4, 7.25, "red")
        previous = self.state.get_state()

        def send(event_id, param):
            if event_id == 4:
                raise ValueError("refused")

        with self.assertRaisesRegex(ValueError, "10,9.6"):
            self.state.finish_activate_rune(2, "red", arms=10, rings="9.6", publish=send)
        pending = self.state.get_state()
        self.sample(previous, PROGRESS)
        self.sample(pending, "0802")
        self.assertEqual(pending["refereeInfoByTeam"]["red"]["average_rings_text"], "9.6")
        legacy = SimpleNamespace(topic="RuneActivateCommand", payload=b"\x08\x01", retain=False)
        self.submit.reset_mock()
        self.pub._on_message(self.pub.client, None, legacy)
        self.submit.assert_not_called()
        self.sample(self.state.get_state(), "0802")
        with self.assertRaisesRegex(ValueError, "补发"):
            self.state.activate_rune(1, "red")
        self.assertEqual(self.state.get_state()["refereeInfoByTeam"], pending["refereeInfoByTeam"])
        self.pub.select_robot(103)
        self.sample(self.state.get_state(), IDLE)
        self.pub.select_robot(3)
        events = []
        self.state.finish_activate_rune(2, "red", arms=10, rings="9.6", publish=lambda *p: events.append(p))
        self.assertEqual(events, [(4, "2")])
        self.sample(pending, "0802")
        self.sample(self.state.get_state(), FINISHED)

    def test_invalid_round_never_changes_process_state(self):
        self.state.activate_rune(2, "red", expected_round=1)
        self.state.set_rune_metrics(4, 7.25, "red", expected_round=1)
        for wrong in (True, "1", 1.0, 2):
            for action, args in ((self.state.activate_rune, (1, "red")),
                                 (self.state.reset_activate_rune, (2, "red")),
                                 (self.state.set_rune_metrics, (1, 9, "red"))):
                with self.assertRaisesRegex(ValueError, "局次"):
                    action(*args, expected_round=wrong)
                self.sample(self.state.get_state(), PROGRESS)

    def test_disconnect_stop_refusal_and_exception(self):
        state = self.state.get_state()
        with patch.object(self.pub, "connected", False):
            self.sample(state)
        with patch.object(self.pub, "_stopping", True):
            self.sample(state)
        self.pub.client.is_connected.return_value = False
        self.sample(state)
        self.pub.client.is_connected.return_value = True
        for receipt in (None, SimpleNamespace(), SimpleNamespace(rc=False), SimpleNamespace(rc=15),
                        RuntimeError("connection dropped")):
            self.submit.side_effect = [receipt]
            with self.pub._periodic_publish_log_scope():
                self.assertFalse(self.pub._publish_rune_status_sync(state))
        self.assertIn("提交失败 rc=15", self.output.getvalue())
        self.assertIn("connection dropped", self.output.getvalue())
        self.submit.side_effect = None
        self.sample(state, IDLE)

    def test_legacy_input_never_publishes_out_of_cycle(self):
        def receive(raw, retained=False):
            message = SimpleNamespace(topic="RuneActivateCommand", payload=bytes.fromhex(raw), retain=retained)
            self.pub._on_message(self.pub.client, None, message)
            self.submit.assert_not_called()

        receive("0801", retained=True)
        with patch.object(self.pub, "_stopping", True):
            receive("0801")
        with patch.object(self.pub, "connected", False):
            receive("0801")
        for invalid in ("", "0800", "0802", "08", "088180808010", "08000801", "0d000000000801"):
            receive(invalid)
            self.assertEqual(self.state.get_rune_status("red")["rune_status"], 1)
        receive("0801")
        self.sample(self.state.get_state(), "080210001d00000000")


if __name__ == "__main__":
    unittest.main(verbosity=2)
