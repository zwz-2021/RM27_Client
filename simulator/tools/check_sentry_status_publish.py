"""AT-049/062/063. Tick the simulator's 1 Hz loop with controlled publish receipts."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.state_manager import StateManager
from simulator.tools.check_performance_publish import GAME, STATIC, RUNE, TOPIC as PERFORMANCE, Pending


TOPIC = "SentryStatusSync"
# §2.2.28. Local seat, round and edit version do not belong on the wire.
SAMPLES = {
    6: (dict(posture_id=3, is_weakened=False, is_powered=True), "080310001801"),
    106: (dict(posture_id=4294967295, is_weakened=True, is_powered=True), "08ffffffff0f10011801"),
}


class SentryStatusPublishTest(unittest.TestCase):
    def setUp(self):
        self.log = self.enterContext(redirect_stdout(StringIO()))
        self.state = StateManager()
        with patch("simulator.server.mqtt_publisher.mqtt.Client"):
            self.pub = MQTTPublisher(self.state)
        self.client = self.pub.client
        self.client.is_connected.return_value = True
        self.client.publish.side_effect = self.submit
        self.sent = []
        self.receipts = {}
        self.connect()
        self.pub.select_robot(6)

    def submit(self, topic, payload, qos=0, retain=False):
        self.sent.append((topic, payload, qos, retain))
        receipt = self.receipts.get(topic, SimpleNamespace(rc=0, is_published=lambda: True))
        if isinstance(receipt, Exception):
            raise receipt
        return receipt

    def connect(self):
        self.client.on_connect(self.client, None, {}, 0)
        self.client.on_subscribe(self.client, None, 1, (0,))

    def save(self, sample):
        view = self.state.get_state()
        self.state.set_sentry_status_sample(
            sample, expected_robot_id=view["currentRobotId"], expected_round=view["gameStatus"]["current_round"],
            expected_generation=view["sentryStatusGeneration"])

    def game(self):
        self.pub._publish_game_status(self.state.get_state())

    def tick(self, expected=None):
        """Silence and an actual zero-byte publish must remain distinguishable."""
        self.sent.clear()
        start = self.log.tell()
        self.pub.running = True
        with patch.object(self.pub._stop_event, "wait", side_effect=lambda _: setattr(self.pub, "running", False)) as wait:
            self.pub._publish_loop_1hz()
        wait.assert_called_once_with(1.0)
        self.assertNotIn("1Hz 发布错误", self.log.getvalue()[start:])
        reports = [row for row in self.sent if row[0] == TOPIC]
        self.assertEqual(reports, [] if expected is None else [(TOPIC, bytes.fromhex(expected), 0, False)])
        topics = [row[0] for row in self.sent]
        if reports:
            self.assertLess(topics.index(STATIC), topics.index(TOPIC))
            self.assertNotIn(RUNE, topics)
            self.assertNotIn(PERFORMANCE, topics)
        return topics

    def test_both_commanders_one_sample_per_tick_and_no_other_seats(self):
        self.game()
        for robot, (sample, raw) in SAMPLES.items():
            self.pub.select_robot(robot)
            self.assertIn(STATIC, self.tick())
            self.save(sample)
            self.tick(raw)
            self.tick(raw)
        for robot in (1, 3, 7, 101, 103, 107):
            self.pub.select_robot(robot)
            topics = self.tick()
            self.assertIn(STATIC, topics)
            if robot in (3, 103):
                self.assertIn(RUNE, topics)
        for robot, (_, raw) in SAMPLES.items():
            self.pub.select_robot(robot)
            self.tick(raw)
            self.save(None)
            self.tick()

    def test_all_presence_masks_zero_false_and_empty_packet(self):
        self.game()
        fields = (("posture_id", 0, "0800"), ("is_weakened", False, "1000"), ("is_powered", False, "1800"))
        for mask in reversed(range(8)):
            present = [item for bit, item in enumerate(fields) if mask & (1 << bit)]
            self.save({key: value for key, value, _ in present})
            self.tick("".join(raw for _, _, raw in present))

    def test_legacy_command_keeps_demo_and_result_without_an_extra_report(self):
        self.game()
        self.tick()
        for sample, raw in ((None, None), ({}, ""), SAMPLES[6]):
            self.save(sample)
            self.state.set_sentry_status_sync(2, True, True)
            before = self.state.get_state()
            self.sent.clear()
            command = SimpleNamespace(topic="SentryCtrlCommand", payload=bytes.fromhex("0807"), retain=False)
            self.client.on_message(self.client, None, command)
            self.assertEqual(self.sent, [("SentryCtrlResult", bytes.fromhex("08071000"), 0, False)])
            after = self.state.get_state()
            self.assertEqual(after["lastSentryCtrlResult"], dict(command_id=7, result_code=0))
            self.assertEqual(after["sentryStatusSync"], dict(posture_id=1, is_weakened=False, is_powered=False))
            for key in ("sentryStatusSample", "sentryStatusGeneration"):
                self.assertEqual(after[key], before[key])
            self.tick(raw)

    def test_both_prerequisites_need_acknowledgement_in_one_budget(self):
        self.save(dict(posture_id=1))
        self.assertIn(STATIC, self.tick())
        self.connect()
        game, identity = Pending(), Pending()
        self.receipts.update({GAME: game, STATIC: identity})
        self.game()
        self.tick()
        self.assertEqual(len(game.waits), 1)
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
        identity.on_wait = lambda: setattr(identity, "acknowledged", True)
        self.save(dict(posture_id=2))
        self.tick("0802")

    def test_changed_context_during_ack_discards_the_tick(self):
        def unlocked():
            for lock in (self.pub._status_publish_lock, self.pub._connection_lock, self.state.lock):
                if not lock.acquire(blocking=False):
                    return False
                lock.release()
            return True

        for change in ("edit", "clear", "same_value", "seat", "round", "reset", "reconnect", "stop"):
            with self.subTest(change=change):
                self.connect()
                self.save(dict(posture_id=1))
                self.game()
                changes = []

                def during_wait():
                    # A different thread also sees reentrant locks as held.
                    with ThreadPoolExecutor(max_workers=1) as pool:
                        if not pool.submit(unlocked).result(timeout=2):
                            return
                    if change == "seat":
                        self.pub.select_robot(106)
                        self.pub.select_robot(6)
                    elif change == "round":
                        self.state.set_round_config(current_round=2)
                        self.state.set_round_config(current_round=1)
                        self.save(dict(posture_id=1))
                    elif change == "reset":
                        self.state.reset_all()
                        self.save(dict(posture_id=1))
                    elif change == "reconnect":
                        self.client.on_disconnect(self.client, None, 1)
                        self.connect()
                    elif change == "stop":
                        self.pub.stop()
                    else:
                        self.save(None if change == "clear" else dict(posture_id=1 if change == "same_value" else 2))
                    pending.acknowledged = True
                    changes.append(change)

                pending = Pending(during_wait)
                self.receipts[STATIC] = pending
                self.tick()
                self.assertEqual(changes, [change], "Wait skipped or a lock blocked the edit")
                self.receipts.clear()
                if change == "stop":
                    self.assertFalse(self.pub.connected)
                    continue
                self.save(dict(is_weakened=True))
                self.game()
                self.tick("1001")

    def test_disconnect_and_reconnect_need_new_prerequisites_after_suback(self):
        self.game()
        self.save(dict(posture_id=1))
        self.tick("0801")
        self.client.is_connected.return_value = False
        self.tick()
        self.client.on_disconnect(self.client, None, 1)
        self.assertEqual(self.tick(), [])
        self.save({})
        self.client.is_connected.return_value = True
        self.client.on_connect(self.client, None, {}, 0)
        self.game()
        self.assertNotIn(STATIC, self.tick())
        self.client.on_subscribe(self.client, None, 1, (0,))
        self.assertIn(STATIC, self.tick())
        self.game()
        self.tick("")

    def test_mismatched_or_corrupted_snapshot_never_reaches_the_wire(self):
        self.game()
        self.save(dict(posture_id=1, is_powered=False))
        self.tick("08011800")
        valid = self.state.get_state(include_rune_action=True)
        for bad in (dict(currentRobotId=106), dict(currentRobotId=6.0),
                    dict(robotStaticStatus=dict(valid["robotStaticStatus"], robot_id=106)),
                    dict(sentryStatusGeneration="stale"), dict(sentryStatusSample={}),
                    dict(sentryStatusSample=dict(posture_id=True, is_powered=False)),
                    dict(sentryStatusSample=dict(posture_id=1, is_powered=0)),
                    dict(sentryStatusSample=dict(posture_id=2, is_powered=False))):
            with self.subTest(bad=bad), patch.object(self.state, "get_state", return_value=dict(valid, **bad)):
                self.tick()
        self.tick("08011800")

    def test_failed_prerequisites_and_failed_report_do_not_queue_a_retry(self):
        self.game()
        self.save({})
        self.tick("")
        for topic in (STATIC, GAME, TOPIC):
            for rejected in (None, SimpleNamespace(rc=15), SimpleNamespace(rc=False)):
                with self.subTest(topic=topic, rejected=rejected):
                    self.receipts[topic] = rejected
                    self.save(dict(posture_id=3))
                    self.game()
                    self.assertIn(STATIC, self.tick("0803" if topic == TOPIC else None))
                    self.receipts.clear()
                    self.save({})
                    self.game()
                    self.tick("")
        self.receipts[TOPIC] = RuntimeError("simulated link failure")
        self.tick("")
        self.receipts.clear()
        self.save(dict(is_powered=True))
        self.tick("1801")


if __name__ == "__main__":
    unittest.main()
