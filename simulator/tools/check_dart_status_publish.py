"""AT-051/062/063. Exercise the normal 1 Hz worker with controlled MQTT receipts."""

from itertools import product
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from simulator.tools import check_sentry_status_publish as sentry
from simulator.tools.check_dart_status_sample import PACKETS, SAMPLE, VERSION, context
from simulator.tools.check_performance_publish import GAME, STATIC, RUNE, TOPIC as PERFORMANCE, Pending


TOPIC = "DartSelectTargetStatusSync"


class DartStatusPublishTest(unittest.TestCase):
    def setUp(self):
        # Share the real state manager, publisher and Paho double with the posture checks.
        self.loop = sentry.SentryStatusPublishTest()
        self.addCleanup(self.loop.doCleanups)
        self.loop.setUp()
        self.pub, self.state, self.client = self.loop.pub, self.loop.state, self.loop.client

    def save(self, sample):
        self.state.set_dart_status_sample(sample, **context(self.state.get_state()))

    def tick(self, dart=None, posture=None):
        """Check both submissions, independently of their order. None means silence."""
        topics = self.loop.tick(posture)
        reports = [row for row in self.loop.sent if row[0] == TOPIC]
        self.assertEqual(reports, [] if dart is None else [(TOPIC, bytes.fromhex(dart), 0, False)])
        if reports:
            self.assertLess(topics.index(STATIC), topics.index(TOPIC))
            self.assertNotIn(RUNE, topics)
            self.assertNotIn(PERFORMANCE, topics)
        return topics

    def test_one_report_per_tick_only_for_the_configured_seat(self):
        for robot, sample, raw in ((6, dict(target_id=5, open=2), "08051002"), (106, {}, "")):
            self.pub.select_robot(robot)
            self.loop.game()
            self.assertIn(STATIC, self.tick())
            self.save(sample)
            self.tick(raw)
            self.tick(raw)
        for robot in (1, 3, 4, 5, 7, 101, 103, 104, 105, 107):
            self.pub.select_robot(robot)
            self.loop.game()
            self.assertIn(STATIC, self.tick())
        for robot, raw in ((6, "08051002"), (106, "")):
            self.pub.select_robot(robot)
            self.loop.game()
            self.tick(raw)
            self.save(None)
            self.tick()

    def test_sparse_packets_and_independent_posture_clear(self):
        self.loop.game()
        self.loop.save(dict(posture_id=3, is_powered=False))
        for sample, raw in PACKETS:
            with self.subTest(sample=sample):
                self.save(sample)
                self.tick(raw, "08031800")
        self.save(None)
        self.tick(None, "08031800")
        self.save(dict(open=0))
        self.loop.save(None)
        self.tick("1000")

    def test_demo_and_real_request_callback_neither_create_nor_change_a_report(self):
        self.loop.game()
        for sample, raw in ((None, None), ({}, ""), (dict(open=2), "1002")):
            self.save(sample)
            before = self.state.get_state()
            self.loop.sent.clear()
            self.state.set_dart_status_sync(4, 1, "blue")
            request = SimpleNamespace(topic="DartCommand", payload=bytes.fromhex("080510001801"), retain=False)
            self.client.on_message(self.client, None, request)
            self.assertEqual(self.loop.sent, [])
            after = self.state.get_state()
            self.assertTrue(after["logs"][-1]["message"].startswith("DartCommand 格式通过"))
            for key in (SAMPLE, VERSION, "lastEventCommand"):
                self.assertEqual(after[key], before[key])
            self.tick(raw)

    def test_both_reports_share_the_ack_wait_and_dont_overtake_it(self):
        self.save(dict(open=1))
        self.loop.save({})
        self.tick()
        self.loop.connect()
        game, identity = Pending(), Pending()
        self.loop.receipts.update({GAME: game, STATIC: identity})
        self.loop.game()
        self.tick()
        self.assertEqual((len(game.waits), len(identity.waits)), (1, 0))
        game.acknowledged = True
        self.tick()
        self.assertEqual(len(identity.waits), 1)
        identity.acknowledged = True
        self.save(dict(open=2))
        self.tick("1002", "")

    def test_edit_during_wait_invalidates_only_its_own_report(self):
        for change in ("replace", "same", "clear", "posture"):
            with self.subTest(change=change):
                self.loop.connect()
                self.save(dict(open=0))
                self.loop.save({})
                self.loop.game()

                def edit():
                    if self.state.lock.locked():
                        return
                    if change == "posture":
                        self.loop.save(dict(posture_id=2))
                    else:
                        self.save(None if change == "clear" else dict(open=1 if change == "replace" else 0))
                    identity.acknowledged = True

                identity = Pending(edit)
                self.loop.receipts[STATIC] = identity
                if change == "posture":
                    self.tick("1000")
                    self.tick("1000", "0802")
                else:
                    self.tick(None, "")
                    self.tick({"replace": "1001", "same": "1000", "clear": None}[change], "")
                self.assertEqual(len(identity.waits), 1)

    def test_context_changes_while_waiting_even_if_values_return(self):
        for change in ("seat", "round", "reset", "reconnect", "stop"):
            with self.subTest(change=change):
                self.loop.connect()
                self.save({})
                self.loop.save({})
                self.loop.game()

                def invalidate():
                    if self.pub._status_publish_lock.locked() or self.state.lock.locked():
                        return  # No deadlock when a regression blocks a seat change.
                    if change == "seat":
                        self.pub.select_robot(106)
                        self.pub.select_robot(6)
                    elif change == "reconnect":
                        self.client.on_disconnect(self.client, None, 1)
                        self.loop.connect()
                    elif change == "stop":
                        self.pub.stop()
                    else:
                        if change == "round":
                            self.state.set_round_config(current_round=2)
                            self.state.set_round_config(current_round=1)
                        else:
                            self.state.reset_all()
                        self.save({})
                        self.loop.save({})
                    identity.acknowledged = True

                identity = Pending(invalidate)
                self.loop.receipts[STATIC] = identity
                self.tick()
                self.assertTrue(identity.acknowledged)
                if change != "stop":
                    self.loop.game()
                    self.tick("", "")

    def test_same_numeric_seat_and_round_cannot_reuse_old_confirmations(self):
        for change, first in product(("reset", "round_trip", "seat_trip"), (GAME, STATIC)):
            with self.subTest(change=change, first=first):
                self.loop.receipts.clear()
                self.loop.game()
                self.save(dict(open=0))
                self.tick("1000")
                if change == "reset":
                    self.state.reset_all()
                elif change == "round_trip":
                    self.state.set_round_config(current_round=2)
                    self.state.set_round_config(current_round=1)
                else:
                    self.pub.select_robot(106)
                    self.pub.select_robot(6)
                # No intermediate GameStatus ever reached the wire. Both old receipts
                # were confirmed and their numbers still match the new form.
                self.save(dict(open=2))
                game, identity = Pending(), Pending()
                self.loop.receipts.update({GAME: game, STATIC: identity})
                identity.acknowledged = first == STATIC
                self.tick()
                self.loop.game()
                self.tick()
                self.loop.receipts[first].acknowledged = True
                self.tick()
                game.acknowledged = identity.acknowledged = True
                self.tick("1002")

    def test_missing_old_receipt_cannot_freeze_a_new_dart_sample(self):
        for change, missing in product(("reset", "round_trip", "seat_trip"), (GAME, STATIC)):
            with self.subTest(change=change, missing=missing):
                self.loop.connect()
                stale = Pending()
                self.loop.receipts[missing] = stale
                self.loop.game()
                self.save(dict(open=0))
                self.tick()
                if change == "reset":
                    self.state.reset_all()
                elif change == "round_trip":
                    self.state.set_round_config(current_round=2)
                    self.state.set_round_config(current_round=1)
                else:
                    self.pub.select_robot(106)
                    self.pub.select_robot(6)
                self.save(dict(open=2))
                self.loop.receipts.clear()
                self.loop.game()
                self.tick("1002")
                self.assertFalse(stale.acknowledged)

    def test_reconnect_requires_suback_and_new_round_and_identity(self):
        self.loop.game()
        self.save(dict(open=1))
        self.tick("1001")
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

    def test_corrupted_snapshots_cannot_block_the_other_report(self):
        self.loop.game()
        self.save(dict(open=0))
        self.loop.save(dict(is_powered=False))
        view = self.state.get_state(include_rune_action=True)
        for changes, expected in (
                (dict(currentRobotId=106), (None, None)),
                (dict(robotStaticStatus=dict(view["robotStaticStatus"], robot_id=106)), (None, None)),
                (dict(dartStatusGeneration="stale"), (None, "1800")),
                (dict(dartStatusSample={}), (None, "1800")),
                (dict(dartStatusSample=dict(open=False)), (None, "1800")),
                (dict(dartStatusSample=dict(open=2)), (None, "1800")),
                (dict(dartStatusSample=dict(launch_confirm=True)), (None, "1800")),
                (dict(sentryStatusGeneration="stale"), ("1000", None)),
                (dict(sentryStatusSample=dict(is_powered=0)), ("1000", None))):
            with self.subTest(changes=changes), patch.object(self.state, "get_state", return_value=view | changes):
                self.tick(*expected)
        self.tick("1000", "1800")

    def test_failures_never_replay_or_prevent_an_independent_submission(self):
        failures = (None, SimpleNamespace(rc=15), SimpleNamespace(rc=False))
        for topic in (GAME, STATIC, sentry.TOPIC, TOPIC):
            prerequisite = topic in (GAME, STATIC)
            for failure in failures if prerequisite else (*failures, RuntimeError("offline")):
                with self.subTest(topic=topic, failure=failure):
                    self.loop.receipts[topic] = failure
                    self.save(dict(open=1))
                    self.loop.save(dict(posture_id=3))
                    self.loop.game()
                    if prerequisite:
                        self.tick()
                    else:
                        self.tick("1001", "0803")
                    self.loop.receipts.clear()
                    self.save({})
                    self.loop.save({})
                    self.loop.game()
                    self.tick("", "")

    def test_connection_lost_between_the_two_submissions(self):
        self.loop.game()
        self.save({})
        self.loop.save({})
        self.tick("", "")
        self.loop.sent.clear()

        def drop_after_first(topic, *args, **kwargs):
            receipt = self.loop.submit(topic, *args, **kwargs)
            if topic in (TOPIC, sentry.TOPIC):
                self.client.is_connected.return_value = False
            return receipt

        self.client.publish.side_effect = drop_after_first
        self.pub.running = True
        with patch.object(self.pub._stop_event, "wait", side_effect=lambda _: setattr(self.pub, "running", False)):
            self.pub._publish_loop_1hz()
        reports = [row for row in self.loop.sent if row[0] in (TOPIC, sentry.TOPIC)]
        self.assertEqual(len(reports), 1)
        self.assertNotIn("1Hz 发布错误", self.loop.log.getvalue())


if __name__ == "__main__":
    unittest.main()
