"""AT-029/062/063. Tick the real simulator worker without a network connection."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.state_manager import StateManager


TOPIC = "RobotPerformanceSelectionSync"
STATIC = "RobotStaticStatus"
GAME = "GameStatus"
RUNE = "RuneStatusSync"
# §2.2.24. Field numbers 1, 2, 3. Neither robot ID nor round belongs on the wire.
SAMPLES = {
    3: ({}, ""),
    4: ({"shooter": 0}, "0800"),
    5: ({"chassis": 128}, "108001"),
    103: ({"sentry_control": 0}, "1800"),
    104: ({"shooter": 1, "chassis": 2, "sentry_control": 0}, "080110021800"),
    105: ({"shooter": 4294967295, "chassis": 0, "sentry_control": 127}, "08ffffffff0f1000187f"),
}


class Pending:
    """Paho may accept a QoS 1 packet before there is an in-flight slot for it."""

    rc = 0

    def __init__(self, on_wait=None):
        self.on_wait = on_wait
        self.acknowledged = False
        self.waits = []

    def is_published(self):
        return self.acknowledged

    def wait_for_publish(self, timeout=None):
        self.waits.append(timeout)
        if self.on_wait:
            self.on_wait()
        # Like MQTTMessageInfo this returns None both on success and on timeout.


class PerformancePublishTest(unittest.TestCase):
    def setUp(self):
        self.log = self.enterContext(redirect_stdout(StringIO()))
        self.state = StateManager()
        with patch("simulator.server.mqtt_publisher.mqtt.Client"):
            self.pub = MQTTPublisher(self.state)
        self.client = self.pub.client
        self.client.is_connected.return_value = True
        self.client.publish.side_effect = self.submit
        self.connect()
        self.pub.select_robot(3)
        self.sent = []
        self.failures = {}

    def connect(self):
        self.client.on_connect(self.client, None, {}, 0)
        self.client.on_subscribe(self.client, None, 1, (0,))

    def submit(self, topic, payload, qos=0, retain=False):
        self.sent.append((topic, payload, qos, retain))
        result = self.failures.get(topic, SimpleNamespace(rc=0, is_published=lambda: True))
        if isinstance(result, Exception):
            raise result
        return result

    def save(self, sample):
        current = self.state.get_state()
        self.state.set_performance_sample(sample, expected_robot_id=current["currentRobotId"],
                                          expected_round=current["gameStatus"]["current_round"],
                                          expected_generation=current["performanceGeneration"])

    def game(self):
        self.pub._publish_game_status(self.state.get_state())
        self.assertEqual(self.sent[-1][0], GAME)

    def attempt(self, snapshot):
        before = len(self.sent)
        self.pub._publish_infantry_sync(
            snapshot, self.pub._round_status_receipt, self.pub._static_identity_receipt)
        return any(row[0] == TOPIC for row in self.sent[before:])

    def tick(self, raw=None):
        """One 1 Hz tick. None means silence, whereas an empty string must yield a packet."""
        self.sent.clear()
        self.pub.running = True
        start = self.log.tell()
        with patch.object(self.pub._stop_event, "wait", side_effect=lambda _: setattr(self.pub, "running", False)):
            self.pub._publish_loop_1hz()
        self.assertNotIn("1Hz 发布错误", self.log.getvalue()[start:])
        reports = [row for row in self.sent if row[0] == TOPIC]
        expected = [] if raw is None else [(TOPIC, bytes.fromhex(raw), 0, False)]
        self.assertEqual(reports, expected)
        topics = [row[0] for row in self.sent]
        if reports:
            self.assertLess(topics.index(STATIC), topics.index(TOPIC))
        return topics

    def test_per_robot_reports_once_per_tick_and_never_after_clear(self):
        self.game()
        for robot, (sample, wire) in SAMPLES.items():
            with self.subTest(robot=robot):
                self.pub.select_robot(robot)
                self.assertIn(RUNE, self.tick())
                self.save(sample)
                self.assertIn(RUNE, self.tick(wire))
                self.tick(wire)
        for robot in (1, 6, 7, 101, 106, 107):
            self.pub.select_robot(robot)
            self.assertIn(STATIC, self.tick())
        for robot, (_, wire) in reversed(SAMPLES.items()):
            self.pub.select_robot(robot)
            self.tick(wire)
            self.save(None)
            self.assertIn(RUNE, self.tick())

    def test_all_presence_masks_replace_previous_fields_without_defaults(self):
        self.game()
        fields = (("shooter", "0800"), ("chassis", "1000"), ("sentry_control", "1800"))
        for mask in reversed(range(8)):
            present = [item for bit, item in enumerate(fields) if mask & (1 << bit)]
            self.save({name: 0 for name, _ in present})
            self.tick("".join(tag for _, tag in present))

    def test_legacy_command_updates_only_its_own_table(self):
        self.game()
        for sample, expected in ((None, None), ({"chassis": 0}, "1000"), ({}, "")):
            self.save(sample)
            self.state.set_robot_performance_selection_sync(1, 1, 0)
            self.state.set_robot_static_status(dict(performance_system_shooter=1, performance_system_chassis=2))
            before = self.state.get_state()
            self.sent.clear()
            command = SimpleNamespace(topic="RobotPerformanceSelectionCommand",
                                      payload=bytes.fromhex("080210031801"), retain=False)
            self.client.on_message(self.client, None, command)
            self.assertEqual(self.sent, [])
            after = self.state.get_state()
            self.assertEqual(after["robotPerformanceSelectionSync"], dict(shooter=2, chassis=3, sentry_control=1))
            for key in ("performanceSample", "performanceGeneration", "robotStaticStatus"):
                self.assertEqual(after[key], before[key])
            self.tick(expected)

    def test_missing_or_failed_prerequisites_block_until_resubmitted(self):
        self.save({"shooter": 0})
        self.assertIn(STATIC, self.tick())
        for topic in (GAME, STATIC):
            for rejected in (None, SimpleNamespace(), SimpleNamespace(rc=15),
                             SimpleNamespace(rc=False), SimpleNamespace(rc=0.0)):
                with self.subTest(topic=topic, receipt=rejected):
                    self.state.set_round_config(current_round=3 - self.state.get_state()["gameStatus"]["current_round"])
                    self.save({"shooter": 0})
                    self.failures[topic] = rejected
                    self.game()
                    self.assertIn(STATIC, self.tick())
                    self.failures.clear()
                    self.game()
                    self.tick("0800")

    def test_same_round_submission_failure_cannot_reuse_an_earlier_success(self):
        self.game()
        self.save({})
        self.tick("")
        for topic in (GAME, STATIC):
            self.failures[topic] = SimpleNamespace(rc=15)
            self.game()
            self.assertIn(STATIC, self.tick())
            self.failures.clear()
            self.game()
            self.tick("")
        self.failures[GAME] = RuntimeError("game submission failed")
        with self.assertRaisesRegex(RuntimeError, "game submission failed"):
            self.game()
        self.assertIn(STATIC, self.tick())
        self.failures.clear()
        self.game()
        self.tick("")

    def test_first_identity_and_round_need_confirmation_even_when_submission_succeeded(self):
        for topic in (GAME, STATIC):
            with self.subTest(topic=topic):
                self.connect()
                pending = Pending()
                self.failures[topic] = pending
                self.game()
                self.save(None)
                self.assertNotIn(RUNE, self.tick())
                self.assertEqual(len(pending.waits), 1)
                self.save({"chassis": 1})
                self.assertNotIn(RUNE, self.tick())
                self.assertEqual(len(pending.waits), 2)
                self.assertTrue(all(0 < timeout <= 0.101 for timeout in pending.waits))
                pending.acknowledged = True
                self.save({"shooter": 2})
                self.tick("0802")
                self.failures.clear()

    def test_pending_can_finish_in_the_same_tick_but_both_receipts_must_be_ready(self):
        game = Pending()
        identity = Pending()
        self.failures.update({GAME: game, STATIC: identity})
        self.save({})
        self.game()
        # A 75 ms first acknowledgement leaves 25 ms of the shared 100 ms budget.
        now = 0.0

        def acknowledge_game():
            nonlocal now
            now += 0.075
            game.acknowledged = True

        game.on_wait = acknowledge_game
        with patch("simulator.server.mqtt_publisher.time.monotonic", side_effect=lambda: now):
            self.tick()
        self.assertAlmostEqual(game.waits[0], 0.1)
        self.assertAlmostEqual(identity.waits[0], 0.025)
        identity.on_wait = lambda: setattr(identity, "acknowledged", True)
        self.tick("")

    def test_same_robot_and_round_do_not_revalidate_receipts_from_previous_connection(self):
        self.game()
        self.save({"chassis": 2})
        self.tick("1002")
        old_game, old_identity = self.pub._round_status_receipt, self.pub._static_identity_receipt
        self.client.on_disconnect(self.client, None, 1)
        self.connect()
        self.game()
        self.tick("1002")
        self.sent.clear()
        view = self.state.get_state()
        self.pub._publish_infantry_sync(view, old_game, self.pub._static_identity_receipt)
        self.pub._publish_infantry_sync(view, self.pub._round_status_receipt, old_identity)
        self.assertEqual(self.sent, [])

    def test_context_changes_while_waiting_for_ack_cannot_release_old_reading(self):
        # Probe the locks from another thread: the connection lock is reentrant.
        # Never block on a held lock if the implementation regresses.
        def unlocked():
            for lock in (self.pub._status_publish_lock, self.pub._connection_lock, self.state.lock):
                if not lock.acquire(blocking=False):
                    return False
                lock.release()
            return True

        for change in ("seat", "round", "disconnect", "reconnect", "edit"):
            with self.subTest(change=change):
                self.connect()
                self.pub.select_robot(3)
                self.state.set_round_config(current_round=1)
                self.save({"shooter": 1})
                self.game()
                changed = []

                def during_wait():
                    with ThreadPoolExecutor(max_workers=1) as worker:
                        if not worker.submit(unlocked).result(timeout=2):
                            return
                    if change == "seat":
                        self.pub.select_robot(103)
                        self.pub.select_robot(3)
                    elif change == "round":
                        self.state.set_round_config(current_round=2)
                    elif change in ("disconnect", "reconnect"):
                        self.client.on_disconnect(self.client, None, 1)
                        if change == "reconnect":
                            self.connect()
                    else:
                        self.save({"shooter": 2})
                    pending.acknowledged = True
                    changed.append(change)

                pending = Pending(during_wait)
                self.failures[STATIC] = pending
                self.tick()
                self.assertEqual(changed, [change], "Confirmation waited under a lock or skipped the wait")
                self.failures.clear()
                if change == "disconnect":
                    self.assertEqual(self.tick(), [])
                    self.connect()
                self.save({"sentry_control": 0})
                if change in ("round", "disconnect", "reconnect"):
                    self.tick()
                self.game()
                self.tick("1800")

    def test_edit_after_snapshot_invalidates_that_tick_even_with_same_seat_and_round(self):
        self.game()
        static = self.pub._publish_robot_static_status
        for action in ("replace", "clear", "reset", "round_trip", "next_round"):
            with self.subTest(action=action):
                self.save({"shooter": 1})
                self.tick("0801")

                def edit(snapshot):
                    static(snapshot)
                    if action == "reset":
                        self.state.reset_all()
                    elif action in ("round_trip", "next_round"):
                        self.state.set_round_config(current_round=2)
                        if action == "round_trip":
                            self.state.set_round_config(current_round=1)
                    self.save(None if action == "clear" else {"chassis": 2})

                with patch.object(self.pub, "_publish_robot_static_status", side_effect=edit):
                    self.assertIn(STATIC, self.tick())
                if action == "next_round":
                    self.assertIn(STATIC, self.tick())
                self.game()
                self.tick(None if action == "clear" else "1002")

    def test_mismatched_identity_and_malformed_snapshot_are_not_published(self):
        self.game()
        self.save({"shooter": 1})
        self.tick("0801")
        valid = self.state.get_state(include_rune_action=True)
        for wrong in (103, 3.0, True, "3", None):
            with self.subTest(robot=wrong):
                # Some legacy topics depend on a valid numeric publisher ID.
                # Exercise malformed publisher IDs at this topic's boundary.
                self.sent.clear()
                with patch.object(self.pub, "current_robot_id", wrong):
                    self.assertFalse(self.attempt(valid))
                self.assertFalse(self.attempt(dict(valid, robotStaticStatus={"robot_id": wrong})))
                self.assertEqual(self.sent, [])
                bad = dict(valid, currentRobotId=wrong)
                with patch.object(self.state, "get_state", return_value=bad):
                    self.tick()
        with patch.object(self.state, "get_state", return_value=dict(
                valid, robotStaticStatus=dict(valid["robotStaticStatus"], robot_id=103))):
            self.tick()
        for sample in (True, [], {}, {"shooter": 2}, {"shooter": 1, "chassis": None}, {"shooter": True},
                       {"shooter": 1.0}, {"chassis": -1}, {"sentry_control": 4294967296}, {"other": 2}):
            with self.subTest(sample=sample), patch.object(
                    self.state, "get_state", return_value=dict(valid, performanceSample=sample)):
                self.assertIn(RUNE, self.tick())
        self.sent.clear()
        for field in ("performanceGeneration", "performanceSample"):
            self.assertFalse(self.attempt({k: v for k, v in valid.items() if k != field}))
        self.assertEqual([row[0] for row in self.sent], [RUNE, RUNE])
        self.sent.clear()
        for field in ("currentRobotId", "robotStaticStatus", "gameStatus"):
            self.assertFalse(self.attempt({k: v for k, v in valid.items() if k != field}))
        for wrong in (None, True, 1.0, "1", 2):
            self.assertFalse(self.attempt(dict(valid, gameStatus={"current_round": wrong})))
        self.assertEqual(self.sent, [])
        self.tick("0801")

    def test_disconnect_and_stop_do_not_replay(self):
        self.game()
        self.save({"chassis": 1})
        self.tick("1001")
        with patch.object(self.pub, "_stopping", True):
            self.tick()
        self.client.is_connected.return_value = False
        self.tick()
        self.client.on_disconnect(self.client, None, 1)
        self.assertEqual(self.tick(), [])
        self.save({"shooter": 2})
        self.client.is_connected.return_value = True
        self.connect()
        self.assertIn(STATIC, self.tick())
        self.game()
        self.tick("0802")

    def test_refused_or_raised_publish_leaves_other_topics_live_and_never_retries_old_value(self):
        self.game()
        for rejected in (None, SimpleNamespace(), SimpleNamespace(rc=False), SimpleNamespace(rc=15),
                         RuntimeError("simulated link failure")):
            with self.subTest(receipt=rejected):
                self.save({"chassis": 2})
                self.failures[TOPIC] = rejected
                start = self.log.tell()
                self.assertIn(RUNE, self.tick("1002"))
                self.assertIn(TOPIC, self.log.getvalue()[start:])
                self.failures.clear()
                self.save({})
                self.assertIn(RUNE, self.tick(""))


if __name__ == "__main__":
    unittest.main()
