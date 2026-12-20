"""AT-049/062/063. Offline §2.2.28 samples for the two local commander seats."""

import unittest
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from threading import Barrier

from simulator.server.sentry_status_sample import encode_sentry_status_sample
from simulator.server.state_manager import StateManager


# Hand-coded fields 1, 2, 3. Neither local identity nor generation goes on the wire.
PACKETS = (
    (dict(posture_id=1, is_weakened=True, is_powered=True), "080110011801"),
    (dict(posture_id=2), "0802"),
    (dict(is_powered=True, posture_id=3, is_weakened=False), "080310001801"),
    (dict(posture_id=0, is_weakened=False), "08001000"),
    (dict(is_powered=False), "1800"),
    (dict(posture_id=128), "088001"),
    (dict(posture_id=4294967295), "08ffffffff0f"),
    ({}, ""),
)


class SentryStatusSampleTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))
        self.state = StateManager()
        self.state.select_robot(6)

    def view(self):
        return self.state.get_state(include_sentry_sample=True)

    def context(self):
        view = self.view()
        return dict(expected_robot_id=view["currentRobotId"], expected_round=view["gameStatus"]["current_round"],
                    expected_generation=view["sentryStatusGeneration"])

    def save(self, sample):
        before = self.context()
        version = self.state.set_sentry_status_sample(sample, **before)
        self.assertIsInstance(version, str)
        self.assertTrue(version)
        self.assertNotEqual(version, before["expected_generation"])
        view = self.view()
        self.assertEqual(view["sentryStatusGeneration"], version)
        self.assertEqual(view["sentryStatusSample"], sample)

    def reject(self, sample, **overrides):
        before = self.context()
        saved = self.view()["sentryStatusSample"]
        with self.assertRaises(ValueError):
            self.state.set_sentry_status_sample(sample, **(before | overrides))
        self.assertEqual(self.context(), before)
        self.assertEqual(self.view()["sentryStatusSample"], saved)

    def test_presence_replacement_detached_copies_and_wire(self):
        self.assertIsNone(self.view()["sentryStatusSample"])
        with self.assertRaises(ValueError):
            encode_sentry_status_sample(None)
        for sample, wire in PACKETS:
            with self.subTest(sample=sample):
                source = sample.copy()
                self.save(source)
                source.clear()
                snapshot = self.view()["sentryStatusSample"]
                self.assertEqual(snapshot, sample)
                for key, value in sample.items():
                    self.assertIs(type(snapshot[key]), type(value))
                payload = encode_sentry_status_sample(snapshot)
                self.assertIsInstance(payload, bytes)
                self.assertEqual(payload, bytes.fromhex(wire))
                snapshot["posture_id"] = 99
                self.assertEqual(self.view()["sentryStatusSample"], sample)
        self.assertTrue({"sentryStatusSample", "sentryStatusGeneration"}.isdisjoint(self.state.get_state()))
        old = self.context()
        self.save({})
        self.reject(None, **old)
        old = self.context()
        self.save(None)
        self.reject({}, **old)

    def test_reject_invalid_sample_as_a_whole(self):
        self.save(PACKETS[0][0].copy())
        bad = [[], False, 0, "", b"", [("posture_id", 1)], {1: 2}, dict(robot_id=6, posture_id=1)]
        for key, values in (
            ("posture_id", (None, False, True, -1, 4294967296, 1.0, "2", [], {})),
            ("is_weakened", (None, 0, 1, 2, 1.0, "false", [], {})),
            ("is_powered", (None, 0, 1, -1, 0.0, "true", [], {})),
        ):
            bad.extend(PACKETS[2][0] | {key: value} for value in values)
        for sample in bad:
            with self.subTest(sample=sample):
                self.reject(sample)
                with self.assertRaises(ValueError):
                    encode_sentry_status_sample(sample)

    def test_seats_context_and_independent_clear(self):
        self.save({"posture_id": 1})
        red = self.context()
        self.state.select_robot(6)
        self.assertEqual(self.context(), red)
        for key, values in (
            ("expected_robot_id", (106, 7, 6.0, "6", None)),
            ("expected_round", (0, 2, True, 1.0, "1", None)),
            ("expected_generation", ("", 0, False, None, [])),
        ):
            for value in values:
                for edit in (None, {}):
                    self.reject(edit, **{key: value})
        self.state.select_robot(106)
        self.assertIsNone(self.view()["sentryStatusSample"])
        self.reject({}, **red)
        self.save({})
        for robot in (1, 3, 7, 101, 103, 107):
            self.state.select_robot(robot)
            self.assertIsNone(self.view()["sentryStatusSample"])
            self.reject({})
            self.reject(None)
        self.state.select_robot(6)
        self.reject(None, **red)
        self.assertEqual(self.view()["sentryStatusSample"], {"posture_id": 1})
        self.save(None)
        self.state.select_robot(106)
        self.assertEqual(self.view()["sentryStatusSample"], {})

    def test_seat_round_trip_without_edits_invalidates_old_version(self):
        self.save({"posture_id": 3})
        red = self.context()
        self.state.set_round_config(current_round=1, total_rounds=5)
        self.state.set_stage_countdown(45)
        self.assertEqual(self.context(), red)
        self.state.select_robot(7)
        self.state.select_robot(6)
        self.reject(None, **red)
        self.assertEqual(self.view()["sentryStatusSample"], {"posture_id": 3})

    def test_legacy_demo_and_infantry_are_independent(self):
        self.state.select_robot(3)
        view = self.view()
        self.state.set_performance_sample({"sentry_control": 1}, expected_robot_id=3,
                                          expected_round=view["gameStatus"]["current_round"],
                                          expected_generation=view["performanceGeneration"])
        self.state.select_robot(6)
        self.state.set_sentry_status_sync(1, True, False)
        legacy = self.view()["sentryStatusSync"]
        self.assertIsNone(self.view()["sentryStatusSample"])
        self.save({"is_powered": True})
        self.assertEqual(self.view()["sentryStatusSync"], legacy)
        before = self.context()
        self.state.set_sentry_status_sync(2, False, False)
        self.state.apply_sentry_command(7)
        self.assertEqual(self.context(), before)
        self.assertEqual(self.view()["sentryStatusSample"], {"is_powered": True})
        self.state.select_robot(3)
        self.assertEqual(self.view()["performanceSample"], {"sentry_control": 1})

    def test_round_changes_and_same_number_resets_clear_both_seats(self):
        for action in ("manual", "round_trip", "reset", "demo", "next", "last", "reduce_total"):
            with self.subTest(action=action):
                initial = 3 if action in ("last", "reduce_total") else 1
                self.state.set_round_config(total_rounds=3, current_round=initial)
                for robot in (6, 106):
                    self.state.select_robot(robot)
                    self.save({"posture_id": 2})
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
                self.reject({}, **old)
                for robot in (6, 106):
                    self.state.select_robot(robot)
                    self.assertIsNone(self.view()["sentryStatusSample"])

    def test_concurrent_snapshots_match_one_complete_version(self):
        versions = {self.view()["sentryStatusGeneration"]: None}
        ready = Barrier(2, timeout=5)
        changes = PACKETS * 6

        def replace():
            for sample, _ in changes:
                ready.wait()
                version = self.state.set_sentry_status_sample(sample.copy(), **self.context())
                versions[version] = sample

        snapshots = []
        with ThreadPoolExecutor(max_workers=1) as workers:
            writer = workers.submit(replace)
            for _ in changes:
                ready.wait()
                snapshots.append(self.view())
            writer.result()
        self.assertEqual(len(versions), len(changes) + 1)
        order = list(versions)
        for index, view in enumerate(snapshots):
            version = view["sentryStatusGeneration"]
            self.assertIn(version, order[index:index + 2])
            self.assertEqual(view["sentryStatusSample"], versions[version])

    def test_two_writes_from_one_version_have_one_winner(self):
        self.save({"posture_id": 2})
        context = self.context()
        ready = Barrier(2, timeout=5)

        def attempt(sample):
            ready.wait()
            try:
                return self.state.set_sentry_status_sample(sample, **context)
            except ValueError:
                return None

        samples = (None, {})
        with ThreadPoolExecutor(max_workers=2) as workers:
            versions = list(workers.map(attempt, samples))
        self.assertEqual(versions.count(None), 1)
        view = self.view()
        self.assertEqual(view["sentryStatusSample"], samples[versions.index(view["sentryStatusGeneration"])])


if __name__ == "__main__":
    unittest.main()
