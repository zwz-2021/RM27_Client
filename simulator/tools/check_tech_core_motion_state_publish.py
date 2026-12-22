"""AT-047/061/062/063. Exercise the 1 Hz worker with hand-written §2.2.22 payloads."""

from itertools import product
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from simulator.tools import check_sentry_status_publish as sentry
from simulator.tools.check_performance_publish import GAME, STATIC, RUNE, TOPIC as PERFORMANCE, Pending
from simulator.tools.check_tech_core_motion_state_sample import FIELDS, SAMPLE, VERSION, context


TOPIC = "TechCoreMotionStateSync"
SEATS = ((1, dict(remain_time_all=0), "3800"), (101, dict(remain_time_step=0), "4000"))


class TechCoreMotionStatePublishTest(unittest.TestCase):
    def setUp(self):
        # Use the normal state manager and worker, replacing only the transport and clock.
        self.loop = sentry.SentryStatusPublishTest()
        self.addCleanup(self.loop.doCleanups)
        self.loop.setUp()
        self.state, self.pub, self.client = self.loop.state, self.loop.pub, self.loop.client
        self.pub.select_robot(1)

    def save(self, sample):
        self.state.set_tech_core_motion_state_sample(sample, **context(self.state.get_state()))

    def tick(self, expected=None):
        topics = self.loop.tick()
        reports = [row for row in self.loop.sent if row[0] == TOPIC]
        self.assertEqual(reports, [] if expected is None else [(TOPIC, bytes.fromhex(expected), 0, False)])
        if reports:
            self.assertLess(topics.index(STATIC), topics.index(TOPIC))
            self.assertTrue(set(topics).isdisjoint((RUNE, PERFORMANCE, "DartSelectTargetStatusSync",
                                                   "AssemblyCommand", "Event")))
        return topics

    def test_only_the_selected_heavy_robot_once_per_tick(self):
        for robot, sample, wire in SEATS:
            self.pub.select_robot(robot)
            self.loop.game()
            self.assertIn(STATIC, self.tick())
            self.save(sample)
            self.tick(wire)
            self.tick(wire)
        for robot in (3, 4, 5, 6, 7, 103, 104, 105, 106, 107):
            self.pub.select_robot(robot)
            self.loop.game()
            self.assertIn(STATIC, self.tick())
        for robot, _, wire in SEATS:
            self.pub.select_robot(robot)
            self.loop.game()
            self.tick(wire)
            self.save(None)
            self.tick()

    def test_all_presence_masks_including_empty_message_and_unknown_codes(self):
        self.loop.game()
        for mask in range(1 << len(FIELDS)):
            with self.subTest(mask=mask):
                present = [field for bit, field in enumerate(FIELDS) if mask & (1 << bit)]
                self.save({key: value for key, value, _ in reversed(present)})
                self.tick("".join(wire for _, _, wire in present))
        self.save({key: 0 for key, _, _ in FIELDS})
        self.tick("08001000180020002800300038004000")

    def test_diagnostics_do_not_turn_omitted_fields_into_zeroes(self):
        for mask in range(1 << len(FIELDS)):
            present = [field for bit, field in enumerate(FIELDS) if mask & (1 << bit)]
            raw = bytes.fromhex("".join(wire for _, _, wire in present))
            logged = self.pub._format_publish_payload_for_log(TOPIC, raw)
            self.assertEqual(json.loads(logged), {key: value for key, value, _ in present})

    def test_legacy_edit_and_assembly_callback_do_not_create_or_modify_a_report(self):
        self.loop.game()
        for sample, wire in ((None, None), ({}, ""), (dict(basic_state=0), "1000")):
            self.loop.sent.clear()
            self.save(sample)
            before = self.state.get_state()
            self.state.set_tech_core_motion_state(status=2, remain_time_all=41, enemy_core_status=2)
            request = SimpleNamespace(topic="AssemblyCommand", payload=bytes.fromhex("08011004"), retain=False)
            self.client.on_message(self.client, None, request)
            self.assertEqual(self.loop.sent, [])
            after = self.state.get_state()
            for key in (SAMPLE, VERSION, "lastEventCommand"):
                self.assertEqual(after[key], before[key])
            self.tick(wire)

    def test_first_receipts_share_the_wait_budget_and_newer_tickets_cannot_bypass_them(self):
        self.save({})
        self.tick()
        self.loop.connect()
        game, identity = Pending(), Pending()
        self.loop.receipts.update({GAME: game, STATIC: identity})
        self.loop.game()
        self.tick()
        self.assertEqual((len(game.waits), len(identity.waits)), (1, 0))
        self.loop.receipts.clear()
        self.loop.game()
        self.tick()
        now = 0.0

        def acknowledge_game():
            nonlocal now
            now += 0.075
            game.acknowledged = True

        game.on_wait = acknowledge_game
        with patch("simulator.server.mqtt_publisher.time.monotonic", side_effect=lambda: now):
            self.tick()
        self.assertAlmostEqual(game.waits[-1], 0.1)
        self.assertAlmostEqual(identity.waits[-1], 0.025)
        identity.acknowledged = True
        self.tick("")

    def change_context(self, change):
        if change == "seat":
            self.pub.select_robot(101)
            self.pub.select_robot(1)
        elif change == "round":
            self.state.set_round_config(current_round=2)
            self.state.set_round_config(current_round=1)
        elif change == "reset":
            self.state.reset_all()
        elif change == "reconnect":
            self.client.on_disconnect(self.client, None, 1)
            self.loop.connect()
        else:
            self.fail(change)

    def test_returning_to_the_same_seat_and_round_requires_fresh_confirmations(self):
        for change, missing in product(("seat", "round", "reset", "reconnect"), (GAME, STATIC)):
            with self.subTest(change=change, missing=missing):
                self.loop.connect()
                stale = Pending()
                self.loop.receipts[missing] = stale
                self.save(dict(basic_state=2))
                self.loop.game()
                self.tick()
                self.change_context(change)
                self.save(dict(basic_state=3))
                current = Pending()
                self.loop.receipts[missing] = current
                self.tick()
                self.loop.game()
                self.tick()
                stale.acknowledged = True
                self.tick()
                current.acknowledged = True
                self.tick("1003")
                self.loop.receipts.clear()

    def test_old_confirmed_or_missing_tickets_neither_release_nor_block_the_new_sample(self):
        for change, missing in product(("seat", "round", "reset"), (GAME, STATIC)):
            with self.subTest(change=change, missing=missing):
                self.save({})
                self.loop.game()
                self.tick("")
                self.change_context(change)
                self.save({})
                blocked = Pending()
                self.loop.receipts[missing] = blocked
                self.tick()  # No GameStatus for the new context yet.
                self.loop.game()
                self.tick()
                self.change_context(change)
                self.loop.receipts.clear()
                self.save({})
                self.loop.game()
                self.tick("")
                self.assertFalse(blocked.acknowledged)

    def test_changes_while_waiting_invalidate_the_tick_even_if_the_value_is_reused(self):
        for change in ("edit", "clear", "same", "seat", "round", "reset", "reconnect", "stop"):
            with self.subTest(change=change):
                self.loop.connect()
                self.save({})
                self.loop.game()

                def during_wait():
                    if self.pub._status_publish_lock.locked() or self.state.lock.locked():
                        return  # Avoid hanging the test if a regression holds a lock across the wait.
                    if change == "stop":
                        self.pub.stop()
                    elif change in ("edit", "clear", "same"):
                        self.save({"edit": dict(move_state=1), "clear": None, "same": {}}[change])
                    else:
                        self.change_context(change)
                        self.save({})
                    pending.acknowledged = True

                pending = Pending(during_wait)
                self.loop.receipts[STATIC] = pending
                self.tick()
                self.assertTrue(pending.acknowledged)
                self.loop.receipts.clear()
                if change != "stop":
                    self.loop.game()
                    self.tick({"edit": "2001", "clear": None}.get(change, ""))

    def test_reconnection_requires_suback_and_new_game_status(self):
        self.save(dict(putin_state=0))
        self.loop.game()
        self.tick("1800")
        self.client.is_connected.return_value = False
        self.tick()
        self.client.on_disconnect(self.client, None, 1)
        self.assertEqual(self.tick(), [])
        self.save({})
        self.client.is_connected.return_value = True
        self.client.on_connect(self.client, None, {}, 0)
        self.loop.game()
        self.assertNotIn(STATIC, self.tick())
        self.client.on_subscribe(self.client, None, 1, (0,))
        self.assertIn(STATIC, self.tick())
        self.loop.game()
        self.tick("")

    def test_connection_lost_after_encoding_before_enqueue(self):
        self.save(dict(basic_state=3))
        self.loop.game()
        submit = self.state.submit_tech_core_motion_state_sample

        def drop(snapshot, enqueue):
            self.client.is_connected.return_value = False
            return submit(snapshot, enqueue)

        with patch.object(self.state, "submit_tech_core_motion_state_sample", side_effect=drop) as attempt:
            self.tick()
            attempt.assert_called_once()
        self.client.on_disconnect(self.client, None, 1)
        self.client.is_connected.return_value = True
        self.loop.connect()
        self.save(dict(basic_state=1))
        self.loop.game()
        self.tick("1001")

    def test_final_submission_checks_versions_types_and_sample_again(self):
        self.save(dict(rotate_state=0))
        view = self.state.get_state()
        enqueue = Mock()
        for invalid in (None, {}, view | {"currentRobotId": True}, view | {"gameStatus": {"current_round": True}},
                        view | {"sentryCtrlGeneration": "stale"}, view | {VERSION: "stale"},
                        view | {SAMPLE: {}}, view | {SAMPLE: {"rotate_state": False}},
                        view | {SAMPLE: {"rotate_state": 1}}, view | {SAMPLE: {"status": 0}}):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                self.state.submit_tech_core_motion_state_sample(invalid, enqueue)
        self.save(dict(rotate_state=0))
        with self.assertRaises(ValueError):
            self.state.submit_tech_core_motion_state_sample(view, enqueue)
        enqueue.assert_not_called()

    def test_corrupt_worker_snapshots_never_reach_the_wire(self):
        self.loop.game()
        self.save(dict(putin_state=0))
        self.tick("1800")
        view = self.state.get_state(include_rune_action=True)
        for changes in (dict(currentRobotId=True), dict(currentRobotId=101),
                        dict(robotStaticStatus=dict(view["robotStaticStatus"], robot_id=101)),
                        {VERSION: "stale"}, {SAMPLE: {}}, {SAMPLE: dict(putin_state=False)},
                        {SAMPLE: dict(putin_state=1)}, {SAMPLE: dict(status=0)}, {SAMPLE: {"putin_state\0": 1}}):
            with self.subTest(changes=changes), patch.object(self.state, "get_state", return_value=view | changes):
                self.tick()
        self.tick("1800")

    def test_failed_receipts_and_transport_errors_do_not_replay_a_report(self):
        for topic in (GAME, STATIC, TOPIC):
            failures = [None, SimpleNamespace(rc=15), SimpleNamespace(rc=False)]
            if topic == TOPIC:
                failures.append(RuntimeError("offline"))
            for failure in failures:
                with self.subTest(topic=topic, failure=failure):
                    self.loop.receipts[topic] = failure
                    self.save(dict(move_state=1))
                    self.loop.game()
                    self.tick("2001" if topic == TOPIC else None)
                    self.loop.receipts.clear()
                    self.save({})
                    self.loop.game()
                    self.tick("")


if __name__ == "__main__":
    unittest.main()
