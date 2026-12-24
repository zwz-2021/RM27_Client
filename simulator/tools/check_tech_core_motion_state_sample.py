"""AT-047/061/062/063. Offline TechCoreMotionStateSync samples for both local heavy seats."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from threading import Barrier
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.state_manager import StateManager
from simulator.server.tech_core_motion_state_sample import (
    checked_tech_core_motion_state_sample,
    encode_tech_core_motion_state_sample,
)


SAMPLE = "techCoreMotionStateSample"
VERSION = "techCoreMotionStateGeneration"

# §2.2.22, fields 1–8. Handwritten bytes, independent of descriptors and both codecs.
FIELDS = (
    ("maximum_difficulty_level", 4, "0804"),
    ("basic_state", 3, "1003"),
    ("putin_state", 0, "1800"),
    ("move_state", 1, "2001"),
    ("rotate_state", 128, "288001"),
    ("enemy_core_status", 9, "3009"),
    ("remain_time_all", 2147483648, "388080808008"),
    ("remain_time_step", 4294967295, "40ffffffff0f"),
)


def context(view):
    return dict(expected_robot_id=view["currentRobotId"], expected_round=view["gameStatus"]["current_round"],
                expected_generation=view[VERSION])


class TechCoreMotionStateSampleTest(unittest.TestCase):
    def setUp(self):
        self.output = self.enterContext(redirect_stdout(StringIO()))
        self.state = StateManager()
        self.state.select_robot(1)
        self.view = self.state.get_state
        self.replace = self.state.set_tech_core_motion_state_sample

    def save(self, sample):
        before = self.view()
        version = self.replace(sample, **context(before))
        self.assertIs(type(version), str)
        self.assertTrue(version)
        self.assertNotEqual(version, before[VERSION])
        after = self.view()
        self.assertEqual((after[VERSION], after[SAMPLE]), (version, sample))
        return after

    def reject(self, sample, **overrides):
        before = self.view()
        with self.assertRaises(ValueError):
            self.replace(sample, **(context(before) | overrides))
        after = self.view()
        self.assertEqual((context(after), after[SAMPLE]), (context(before), before[SAMPLE]))

    def test_every_field_subset_replaces_the_whole_sample_with_exact_bytes(self):
        self.assertIsNone(self.view()[SAMPLE])
        for check in (checked_tech_core_motion_state_sample, encode_tech_core_motion_state_sample):
            with self.assertRaises(ValueError):
                check(None)
        for mask in range(256):
            with self.subTest(mask=mask):
                subset = [field for i, field in enumerate(FIELDS) if mask & (1 << i)]
                expected = {k: v for k, v, _ in reversed(subset)}
                source = expected.copy()
                saved = self.save(source)[SAMPLE]
                source["basic_state"] = 44
                self.assertEqual(saved, expected)
                self.assertTrue(all(type(v) is int for v in saved.values()))
                payload = encode_tech_core_motion_state_sample(saved)
                self.assertIsInstance(payload, bytes)
                self.assertEqual(payload, bytes.fromhex("".join(wire for _, _, wire in subset)))
                saved["basic_state"] = 55
                self.assertEqual(self.view()[SAMPLE], expected)
        for fields, wire in (({k: 0 for k, _, _ in FIELDS}, "08001000180020002800300038004000"),
                             ({k: 4294967295 for k, _, _ in FIELDS},
                              "08ffffffff0f10ffffffff0f18ffffffff0f20ffffffff0f"
                              "28ffffffff0f30ffffffff0f38ffffffff0f40ffffffff0f"),
                             ({"remain_time_all": 0}, "3800"), ({"remain_time_step": 0}, "4000"), ({}, "")):
            self.assertEqual(encode_tech_core_motion_state_sample(self.save(fields)[SAMPLE]), bytes.fromhex(wire))

    def test_reject_invalid_fields_without_replacing_or_expiring_the_previous_sample(self):
        class Name(str):
            pass

        class Code(int):
            pass

        self.save(dict(maximum_difficulty_level=4, basic_state=1))
        invalid = [[], 0, False, "", b"", [("basic_state", 1)], {1: 2}, {"status": 1},
                   {Name("basic_state"): 1}, {"basic_state": Code(1)},
                   {"basic_state": 1, "robot_id": 1}, {"current_round": 1}, {"difficulty": 4},
                   {"operation": 1}, {"event_id": 14}, {k: 0 for k, _, _ in FIELDS} | {"unknown": 0}]
        for key, _, _ in FIELDS:
            # Native descriptor lookups can truncate at NUL or fail to encode an unpaired surrogate.
            invalid.extend({key + suffix: 1} for suffix in ("\0", "\0junk", "\ud800"))
            invalid.extend({"basic_state": 3, "move_state": 1} | {key: value}
                           for value in (None, True, False, -1, 4294967296, 1.0, "1", [], {}))
        for sample in invalid:
            with self.subTest(sample=sample):
                self.reject(sample)
                for check in (checked_tech_core_motion_state_sample, encode_tech_core_motion_state_sample):
                    with self.assertRaises(ValueError):
                        check(sample)

    def test_seat_round_trip_and_independent_clear(self):
        red = self.save(dict(putin_state=0))
        self.state.select_robot(1)
        self.state.set_round_config(current_round=1, total_rounds=5)
        self.assertEqual(context(self.view()), context(red))
        for key, invalid in (("expected_robot_id", (101, 3, True, 1.0, "1", None)),
                             ("expected_round", (0, 2, True, 1.0, "1", None)),
                             ("expected_generation", ("", None, 1, [], red["dartStatusGeneration"]))):
            for value in invalid:
                for edit in (None, {}):
                    self.reject(edit, **{key: value})
        for robot in (3, 4, 5, 6, 7, 103, 104, 105, 106, 107):
            self.state.select_robot(robot)
            self.assertIsNone(self.view()[SAMPLE])
            self.reject({})
            self.reject(None)
            self.reject({}, expected_robot_id=1)
        self.state.select_robot(1)
        self.reject(None, **context(red))
        self.assertEqual(self.view()[SAMPLE], red[SAMPLE])
        self.state.select_robot(101)
        self.assertIsNone(self.view()[SAMPLE])
        blue = self.save({})
        self.state.select_robot(1)
        self.assertEqual(self.view()[SAMPLE], red[SAMPLE])
        self.state.select_robot(101)
        self.reject(None, **context(blue))
        self.assertEqual(self.view()[SAMPLE], {})
        self.state.select_robot(1)
        self.save(None)
        self.state.select_robot(101)
        self.assertEqual(self.view()[SAMPLE], {})
        self.save(None)
        self.state.select_robot(1)
        self.assertIsNone(self.view()[SAMPLE])

    def test_same_value_save_and_repeated_clear_expire_previous_edits(self):
        for sample in (dict(basic_state=2), {}, None):
            stale = self.save(sample)
            self.save(sample)
            for edit in (None, {}, dict(basic_state=3)):
                self.reject(edit, **context(stale))

    def test_legacy_tool_assembly_requests_events_and_other_samples_are_independent(self):
        self.state.set_tech_core_motion_state(status=2, remain_time_all=43)
        self.state.set_last_event_command(16)
        before = self.view()
        queued = list(self.state.event_queue)
        request = self.state.request_context()
        saved = self.save(dict(basic_state=1, remain_time_all=0))
        for key in ("techCoreMotionState", "lastEventCommand", "logs", "sentryStatusSample", "sentryStatusGeneration",
                    "dartStatusSample", "dartStatusGeneration", "performanceSample", "performanceGeneration"):
            self.assertEqual(saved[key], before[key])
        self.assertEqual(self.state.request_context(), request)
        self.assertEqual(self.state.event_queue, queued)
        self.state.set_tech_core_motion_state(basic_state=3, remain_time_step=45)
        self.state.set_last_event_command(14)
        legacy = self.view()
        with patch("simulator.server.mqtt_publisher.mqtt.Client"):
            client = MQTTPublisher(self.state).client
        client.is_connected.return_value = True
        client.on_connect(client, None, {}, 0)
        command = SimpleNamespace(topic="AssemblyCommand", payload=bytes.fromhex("08011004"), qos=0, retain=False)
        client.on_message(client, None, command)
        client.publish.assert_not_called()
        after = self.view()
        self.assertEqual((context(after), after[SAMPLE]), (context(saved), saved[SAMPLE]))
        cleared = self.save(None)
        self.assertEqual(after["logs"][:-1], legacy["logs"])
        self.assertEqual(after["logs"][-1]["message"], 'AssemblyCommand 格式通过，{"operation":1,"difficulty":4}')
        self.assertEqual(cleared["logs"], after["logs"])
        for key in ("techCoreMotionState", "lastEventCommand"):
            self.assertEqual(after[key], legacy[key])
            self.assertEqual(cleared[key], legacy[key])
        self.assertEqual(self.state.event_queue, queued)

    def test_round_and_reset_paths_clear_both_seats(self):
        for action in ("round", "round-trip", "reset", "demo", "next", "last", "reduce"):
            with self.subTest(action=action):
                self.state.set_round_config(total_rounds=3, current_round=3 if action in ("last", "reduce") else 1)
                for robot in (1, 101):
                    self.state.select_robot(robot)
                    self.save(dict(rotate_state=robot))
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
                for robot in (1, 101):
                    self.state.select_robot(robot)
                    self.assertIsNone(self.view()[SAMPLE])

    def test_concurrent_reads_pair_complete_samples_with_their_versions(self):
        versions = {self.view()[VERSION]: None}
        ready = Barrier(2, timeout=5)
        changes = [{k: v for k, v, _ in FIELDS}, {}, dict(putin_state=0), None] * 12

        def replace():
            for sample in changes:
                ready.wait()
                version = self.replace(sample, **context(self.view()))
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

    def test_two_edits_from_one_version_have_one_winner(self):
        old = self.save(dict(move_state=1))
        ready = Barrier(2, timeout=5)

        def attempt(sample):
            ready.wait()
            try:
                return self.replace(sample, **context(old))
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
