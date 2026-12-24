"""AT-051/062/063. Offline DartSelectTargetStatusSync fixtures for both local commanders."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from threading import Barrier
import unittest
from unittest.mock import Mock

from simulator.server.dart_status_sample import encode_dart_status_sample
from simulator.server.state_manager import StateManager


SAMPLE = "dartStatusSample"
VERSION = "dartStatusGeneration"

# §2.2.30. Both fields are optional uint32. Neither the seat nor a launch bit goes on the wire.
PACKETS = (
    (dict(target_id=1, open=0), "08011000"),
    (dict(target_id=2), "0802"),
    (dict(open=1, target_id=3), "08031001"),
    (dict(target_id=4, open=2), "08041002"),
    (dict(target_id=5, open=2), "08051002"),
    (dict(target_id=0, open=0), "08001000"),
    (dict(open=0), "1000"),
    (dict(open=2), "1002"),
    (dict(target_id=6, open=3), "08061003"),
    (dict(target_id=128, open=2147483648), "088001108080808008"),
    (dict(target_id=4294967295, open=4294967295), "08ffffffff0f10ffffffff0f"),
    ({}, ""),
)


def context(view, version=VERSION):
    return dict(expected_robot_id=view["currentRobotId"], expected_round=view["gameStatus"]["current_round"],
                expected_generation=view[version])


class DartStatusSampleTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))
        self.state = StateManager()
        self.state.select_robot(6)
        self.view = self.state.get_state

    def save(self, sample):
        before = self.view()
        version = self.state.set_dart_status_sample(sample, **context(before))
        self.assertIs(type(version), str)
        self.assertTrue(version)
        self.assertNotEqual(version, before[VERSION])
        after = self.view()
        self.assertEqual((after[VERSION], after[SAMPLE]), (version, sample))
        return after

    def reject(self, sample, **overrides):
        before = self.view()
        with self.assertRaises(ValueError):
            self.state.set_dart_status_sample(sample, **(context(before) | overrides))
        after = self.view()
        self.assertEqual((context(after), after[SAMPLE]), (context(before), before[SAMPLE]))

    def reject_submission(self, snapshot):
        enqueue = Mock()
        with self.assertRaises(ValueError):
            self.state.submit_dart_status_sample(snapshot, enqueue)
        enqueue.assert_not_called()

    def test_exact_bytes_replacement_presence_and_detached_copies(self):
        self.assertIsNone(self.view()[SAMPLE])
        self.reject_submission(self.view())
        with self.assertRaises(ValueError):
            encode_dart_status_sample(None)
        for sample, wire in PACKETS:
            with self.subTest(sample=sample):
                source = sample.copy()
                saved = self.save(source)[SAMPLE]
                source["open"] = 41
                self.assertEqual(saved, sample)
                self.assertTrue(all(type(v) is int for v in saved.values()))
                payload = encode_dart_status_sample(saved)
                self.assertIsInstance(payload, bytes)
                self.assertEqual(payload, bytes.fromhex(wire))
                saved["open"] = 42
                self.assertEqual(self.view()[SAMPLE], sample)
        empty = self.view()
        self.assertEqual(empty[SAMPLE], {})
        newer = self.save({})
        self.reject(None, **context(empty))
        self.reject_submission(empty)
        self.reject_submission(self.save(None))
        self.reject_submission(newer)

    def test_reject_invalid_fields_without_partial_replacement(self):
        self.save(dict(target_id=4, open=2))
        bad = [[], 0, False, "", b"", [("open", 0)], {1: 2}, dict(launch_confirm=True),
               dict(open=2, robot_id=6), dict(target_id=1, open=0, team="red")]
        for key in ("target_id", "open"):
            bad.extend(dict(target_id=5, open=1) | {key: v}
                       for v in (None, True, False, -1, 4294967296, 1.0, "1", [], {}))
        for sample in bad:
            with self.subTest(sample=sample):
                self.reject(sample)
                with self.assertRaises(ValueError):
                    encode_dart_status_sample(sample)

    def test_seat_round_trip_and_independent_clear(self):
        red = self.save(dict(target_id=3))
        self.state.select_robot(6)
        self.state.set_round_config(current_round=1, total_rounds=5)
        self.assertEqual(context(self.view()), context(red))
        for key, invalid in (("expected_robot_id", (106, 7, 6.0, "6", None)),
                             ("expected_round", (0, 2, True, 1.0, "1", None)),
                             ("expected_generation", ("", None, 1, []))):
            for value in invalid:
                for edit in (None, {}):
                    self.reject(edit, **{key: value})
        for robot in (1, 3, 7, 101, 103, 107):
            self.state.select_robot(robot)
            self.assertIsNone(self.view()[SAMPLE])
            self.reject({})
            self.reject(None)
        self.state.select_robot(6)
        self.reject(None, **context(red))
        self.reject_submission(red)
        self.state.select_robot(106)
        self.assertIsNone(self.view()[SAMPLE])
        blue = self.save({})
        self.state.select_robot(6)
        self.assertEqual(self.view()[SAMPLE], red[SAMPLE])
        self.reject_submission(blue)
        self.save(None)
        self.state.select_robot(106)
        self.assertEqual(self.view()[SAMPLE], {})

    def test_demo_events_requests_and_sentry_are_independent(self):
        self.state.set_dart_status_sync(2, 1, "blue")
        before = self.view()
        queued = list(self.state.event_queue)
        saved = self.save(dict(target_id=5, open=2))
        for key in ("dartStatus", "dartStatusByTeam", "selectedDartTeam", "lastEventCommand",
                    "logs", "sentryStatusSample", "sentryStatusGeneration", "performanceGeneration"):
            self.assertEqual(saved[key], before[key])
        self.assertEqual(list(self.state.event_queue), queued)
        self.state.set_sentry_status_sample(dict(posture_id=3), **context(saved, "sentryStatusGeneration"))
        self.state.record_observed_request("DartCommand", '{"launch_confirm":true}', robot_id=6,
                                           expected_context=self.state.request_context())
        self.state.set_dart_status_sync(1, 0, "red")
        after = self.view()
        self.assertEqual((context(after), after[SAMPLE]), (context(saved), saved[SAMPLE]))
        self.save(None)
        self.assertEqual(self.view()["sentryStatusSample"], dict(posture_id=3))

    def test_round_and_reset_paths_clear_both_seats(self):
        for action in ("round", "round-trip", "reset", "demo", "next", "last", "reduce"):
            with self.subTest(action=action):
                self.state.set_round_config(total_rounds=3, current_round=3 if action in ("last", "reduce") else 1)
                for robot in (6, 106):
                    self.state.select_robot(robot)
                    self.save(dict(target_id=1))
                old = self.view()
                if action == "reset":
                    self.state.reset_all()
                elif action == "demo":
                    self.state.reset_match_simulation()
                elif action in ("next", "last"):
                    self.state.set_match_stage(5)
                    self.state.start_match()
                elif action == "reduce":
                    self.state.set_round_config(total_rounds=1)
                else:
                    self.state.set_round_config(current_round=2)
                    if action == "round-trip":
                        self.state.set_round_config(current_round=1)
                self.assertNotEqual(self.view()[VERSION], old[VERSION])
                self.reject({}, **context(old))
                self.reject_submission(old)
                for robot in (6, 106):
                    self.state.select_robot(robot)
                    self.assertIsNone(self.view()[SAMPLE])

    def test_submit_rechecks_context_and_field_types_under_lock(self):
        snapshot = self.save(dict(target_id=1, open=0))
        self.reject_submission(None)
        for key in (SAMPLE, VERSION, "currentRobotId", "gameStatus"):
            self.reject_submission({k: v for k, v in snapshot.items() if k != key})
        for patch in ({"currentRobotId": 106}, {"currentRobotId": 6.0}, {"gameStatus": {"current_round": True}},
                      {"gameStatus": {"current_round": 2}}, {VERSION: ""}, {SAMPLE: None}, {SAMPLE: {}},
                      {SAMPLE: dict(target_id=True, open=0)}, {SAMPLE: dict(target_id=1, open=False)},
                      {SAMPLE: dict(target_id=1, open=0.0)}, {SAMPLE: dict(target_id=1, open=2)}):
            with self.subTest(patch=patch):
                self.reject_submission(snapshot | patch)
        for sample in ({}, dict(open=2)):
            current = self.save(sample)
            self.reject_submission(snapshot)
            enqueue = Mock(side_effect=lambda: self.state.lock.locked())
            self.assertIs(self.state.submit_dart_status_sample(current, enqueue), True)
            enqueue.assert_called_once_with()
            snapshot = current

    def test_concurrent_read_pairs_one_complete_value_and_version(self):
        versions = {self.view()[VERSION]: None}
        ready = Barrier(2, timeout=5)
        changes = ([sample for sample, _ in PACKETS] + [None]) * 3

        def replace():
            for sample in changes:
                ready.wait()
                version = self.state.set_dart_status_sample(sample, **context(self.view()))
                versions[version] = sample

        with ThreadPoolExecutor(max_workers=1) as workers:
            writer = workers.submit(replace)
            snapshots = []
            for _ in changes:
                ready.wait()
                snapshots.append(self.view())
            writer.result()
        self.assertEqual(len(versions), len(changes) + 1)
        order = list(versions)
        for i, view in enumerate(snapshots):
            self.assertIn(view[VERSION], order[i:i + 2])
            self.assertEqual(view[SAMPLE], versions[view[VERSION]])

    def test_concurrent_dart_and_sentry_edits_both_commit(self):
        view = self.view()
        dart, sentry = dict(open=0), dict(is_powered=False)
        ready = Barrier(2, timeout=5)

        def save(setter, fields, version):
            ready.wait()
            return setter(fields, **context(view, version))

        with ThreadPoolExecutor(max_workers=2) as workers:
            dart_write = workers.submit(save, self.state.set_dart_status_sample, dart, VERSION)
            sentry_write = workers.submit(save, self.state.set_sentry_status_sample, sentry, "sentryStatusGeneration")
        after = self.view()
        self.assertEqual((after[SAMPLE], after[VERSION]), (dart, dart_write.result()))
        self.assertEqual((after["sentryStatusSample"], after["sentryStatusGeneration"]), (sentry, sentry_write.result()))
        self.assertEqual(self.state.submit_dart_status_sample(after, lambda: "dart"), "dart")
        self.assertEqual(self.state.submit_sentry_status_sample(after, lambda: "sentry"), "sentry")

    def test_two_writes_from_one_version_have_one_winner(self):
        old = self.save(dict(open=1))
        ready = Barrier(2, timeout=5)

        def attempt(sample):
            ready.wait()
            try:
                return self.state.set_dart_status_sample(sample, **context(old))
            except ValueError:
                return None

        choices = (None, {})
        with ThreadPoolExecutor(max_workers=2) as workers:
            versions = list(workers.map(attempt, choices))
        self.assertEqual(versions.count(None), 1)
        view = self.view()
        self.assertEqual(view[SAMPLE], choices[versions.index(view[VERSION])])


if __name__ == "__main__":
    unittest.main()
