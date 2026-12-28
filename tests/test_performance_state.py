"""AT-029/062/063. Per-seat §2.2.24 samples, without a broker or a game clock."""

import unittest
from collections import UserString
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from threading import Barrier
from types import SimpleNamespace
from unittest.mock import patch

from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.performance_sync import encode_performance_sync
from simulator.server.state_manager import StateManager


# Hand-coded fields 1, 2, 3. The robot ID is local context, never part of the packet.
SAMPLES = {
    3: ({}, ""),
    4: ({"shooter": 0}, "0800"),
    5: ({"chassis": 4294967295}, "10ffffffff0f"),
    103: ({"sentry_control": 0}, "1800"),
    104: ({"shooter": 1, "chassis": 2, "sentry_control": 0}, "080110021800"),
    105: ({"shooter": 4294967295, "chassis": 0, "sentry_control": 128}, "08ffffffff0f1000188001"),
}


class PerformanceStateTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))
        self.state = StateManager()
        self.state.select_robot(3)

    def context(self):
        view = self.state.get_state()
        return dict(expected_robot_id=view["currentRobotId"], expected_round=view["gameStatus"]["current_round"],
                    expected_generation=view["performanceGeneration"])

    def save(self, sample):
        before = self.context()
        self.state.set_performance_sample(sample, **before)
        after = self.context()["expected_generation"]
        self.assertIsInstance(after, str)
        self.assertTrue(after)
        self.assertNotEqual(after, before["expected_generation"])
        self.assertEqual(self.state.get_state()["performanceSample"], sample)

    def reject(self, sample, **overrides):
        before = self.context()
        saved = self.state.get_state()["performanceSample"]
        with self.assertRaises(ValueError):
            self.state.set_performance_sample(sample, **(before | overrides))
        self.assertEqual(self.context(), before)
        self.assertEqual(self.state.get_state()["performanceSample"], saved)

    def test_six_independent_packets_and_clear(self):
        for robot, (sample, _) in SAMPLES.items():
            self.state.select_robot(robot)
            self.assertIsNone(self.state.get_state()["performanceSample"])
            self.save(sample.copy())
        for robot, (sample, hex_bytes) in reversed(SAMPLES.items()):
            self.state.select_robot(robot)
            saved = self.state.get_state()["performanceSample"]
            self.assertEqual(saved, sample)
            self.assertEqual(encode_performance_sync(**saved), bytes.fromhex(hex_bytes))
            self.save(None)
        for robot in SAMPLES:
            self.state.select_robot(robot)
            self.assertIsNone(self.state.get_state()["performanceSample"])

    def test_whole_packet_replacement_and_detached_snapshots(self):
        source = dict(shooter=0, chassis=0, sentry_control=4294967295)
        self.save(source)
        source.clear()
        old = self.state.get_state()["performanceSample"]
        self.assertEqual(encode_performance_sync(**old), bytes.fromhex("0800100018ffffffff0f"))
        self.state.get_state()["performanceSample"].clear()
        self.assertEqual(self.state.get_state()["performanceSample"], old)
        self.save({"chassis": 127})
        self.save({})
        self.state.get_state()["performanceSample"]["shooter"] = 1
        self.assertEqual(self.state.get_state()["performanceSample"], {})
        self.assertEqual(old, dict(shooter=0, chassis=0, sentry_control=4294967295))

    def test_bad_fields_reject_whole_edit(self):
        self.save({"chassis": 2})
        for bad in ([], False, 0, 1, "", b"", [("shooter", 1)], {"shooter": 1, "robot_id": 3}, {1: 2},
                    {UserString('shooter'): 1}, dict(shooter=1, chassis=2, sentry_control=0, extra=1)):
            with self.subTest(sample=bad):
                self.reject(bad)
        for field in ("shooter", "chassis", "sentry_control"):
            for value in (None, False, True, -1, 4294967296, 1.0, 1.5, "0", {}, []):
                with self.subTest(field=field, value=value):
                    self.reject(dict(shooter=1, chassis=2, sentry_control=0) | {field: value})

    def test_only_current_seat_with_exact_context_can_edit_or_clear(self):
        self.save({"shooter": 1})
        for field, invalid in (
            ("expected_round", [0, 2, True, 1.0, "1", None]),
            ("expected_robot_id", [4, 103, 203, 2, 102, 3.0, "3", None, True]),
            ("expected_generation", [None, "", 0, False, {}, []]),
        ):
            for value in invalid:
                with self.subTest(field=field, value=value):
                    self.reject({}, **{field: value})
                    self.reject(None, **{field: value})
        old = self.context()
        for robot in (6, 106):
            self.state.select_robot(robot)
            self.reject({"shooter": 1, "sentry_control": 0})
            self.save({"sentry_control": 0})
            self.save(None)
        for robot in (1, 7, 101, 107):
            self.state.select_robot(robot)
            self.assertIsNone(self.state.get_state()["performanceSample"])
            self.reject({"sentry_control": 1})
            self.reject(None)
        self.state.select_robot(3)
        self.reject(None, **old)
        self.assertEqual(self.state.get_state()["performanceSample"], {"shooter": 1})

    def test_old_requests_do_not_revive_after_equal_values_or_seat_round_trips(self):
        self.save({})
        old = self.context()
        self.save({})
        self.reject({"shooter": 2}, **old)
        old = self.context()
        self.save(None)
        self.reject({}, **old)
        for robot in (4, 103):
            old = self.context()
            self.state.select_robot(robot)
            self.reject({}, **old)
            self.state.select_robot(3)
            self.reject({"chassis": 1}, **old)
            self.assertIsNone(self.state.get_state()["performanceSample"])

    def test_static_status_and_legacy_selection_are_independent_in_both_directions(self):
        self.state.set_robot_static_status(dict(performance_system_shooter=2, performance_system_chassis=1))
        self.state.set_robot_performance_selection_sync(1, 2, 1)
        before = self.state.get_state()
        self.save({"shooter": 0})
        after = self.state.get_state()
        for field in ("robotStaticStatus", "robotPerformanceSelectionSync"):
            self.assertEqual(after[field], before[field])
        self.state.set_robot_static_status(dict(performance_system_shooter=1, performance_system_chassis=2))
        self.state.set_robot_performance_selection_sync(2, 2, 1)
        self.assertEqual(self.state.get_state()["performanceSample"], {"shooter": 0})
        # Invoke the real callback without opening a connection. The command must not become a report.
        client = MQTTPublisher(self.state, current_robot_id=3).client
        self.enterContext(patch.object(client, "subscribe"))
        self.enterContext(patch.object(client, "is_connected", return_value=True))
        client.on_connect(client, None, {}, 0)
        message = SimpleNamespace(topic="RobotPerformanceSelectionCommand", payload=bytes.fromhex("080110021800"))
        context = self.context()
        client.on_message(client, None, message)
        self.assertEqual(self.state.get_state()["robotPerformanceSelectionSync"],
                         dict(shooter=1, chassis=2, sentry_control=0))
        self.assertEqual(self.context(), context)
        self.assertEqual(self.state.get_state()["performanceSample"], {"shooter": 0})
        self.save(None)
        client.on_message(client, None, message)
        self.assertIsNone(self.state.get_state()["performanceSample"])

    def test_round_changes_and_same_number_resets_clear_every_seat(self):
        for action in ("reset", "demo", "manual", "round_trip", "next", "last", "reduce_total"):
            with self.subTest(action=action):
                initial_round = 3 if action in ("last", "reduce_total") else 1
                self.state.set_round_config(total_rounds=3, current_round=initial_round)
                for robot, (sample, _) in SAMPLES.items():
                    self.state.select_robot(robot)
                    self.save(sample.copy())
                old = self.context()
                if action == "reset":
                    self.state.reset_all()
                elif action == "demo":
                    self.state.reset_match_simulation()
                elif action in ("next", "last"):
                    self.state.set_match_stage(5)
                    self.state.start_match()
                elif action == "reduce_total":
                    self.state.set_round_config(total_rounds=1)
                else:
                    self.state.set_round_config(current_round=2)
                    if action == "round_trip":
                        self.state.set_round_config(current_round=1)
                self.assertNotEqual(self.context()["expected_generation"], old["expected_generation"])
                self.reject({"shooter": 2}, **old)
                for robot in SAMPLES:
                    self.state.select_robot(robot)
                    self.assertIsNone(self.state.get_state()["performanceSample"])

    def test_stage_and_same_round_clock_corrections_keep_sample(self):
        self.save({"chassis": 2})
        self.state.set_round_config(total_rounds=5, current_round=1)
        for stage, countdown in ((1, 180), (2, 15), (3, 5), (4, 170), (4, 420), (5, 0)):
            self.state.set_match_stage(stage, countdown)
            self.assertEqual(self.state.get_state()["performanceSample"], {"chassis": 2})

    def test_snapshots_keep_identity_generation_and_packet_together_while_switching(self):
        for robot, (sample, _) in SAMPLES.items():
            self.state.select_robot(robot)
            self.save(sample.copy())
        switches = tuple(SAMPLES) * 12
        ready = Barrier(2, timeout=5)
        generations = {self.context()["expected_generation"]: switches[-1]}

        def switch():
            for robot in switches:
                ready.wait()
                self.state.select_robot(robot)
                generations[self.context()["expected_generation"]] = robot

        snapshots = []
        with ThreadPoolExecutor(max_workers=1) as workers:
            writer = workers.submit(switch)
            for _ in switches:
                ready.wait()
                snapshots.append(self.state.get_state())
            writer.result()
        for view in snapshots:
            robot = view["currentRobotId"]
            self.assertEqual(view["robotStaticStatus"]["robot_id"], robot)
            self.assertEqual(generations[view["performanceGeneration"]], robot)
            self.assertEqual(view["performanceSample"], SAMPLES[robot][0])

    def test_simultaneous_edits_from_one_snapshot_have_exactly_one_winner(self):
        self.save({"shooter": 99})
        context = self.context()
        samples = [None, {}] + [dict(shooter=i, chassis=100 + i) for i in range(6)]
        ready = Barrier(len(samples), timeout=5)

        def attempt(sample):
            ready.wait()
            try:
                self.state.set_performance_sample(sample, **context)
            except ValueError:
                return False
            return True

        with ThreadPoolExecutor(max_workers=len(samples)) as workers:
            accepted = list(workers.map(attempt, samples))
        self.assertEqual(sum(accepted), 1)
        self.assertEqual(self.state.get_state()["performanceSample"], samples[accepted.index(True)])


if __name__ == "__main__":
    unittest.main()
