"""AT-048/062/063. Exercise the 1 Hz publisher with delayed QoS 1 acknowledgements."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import paho.mqtt.client as mqtt

from simulator.protocol.rm27_base_pb2 import GameStatus, RobotStaticStatus
from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.state_manager import StateManager
from simulator.tools.check_performance_publish import GAME, STATIC, RUNE, TOPIC as PERFORMANCE, Pending
from simulator.tools.check_rune_status import FINISHED, IDLE, PROGRESS


class RunePrerequisites(unittest.TestCase):
    def setUp(self):
        self.log = self.enterContext(redirect_stdout(StringIO()))
        self.state = StateManager()
        self.pub = MQTTPublisher(self.state)
        self.pub.select_robot(3)
        self.pub.connected = True
        self.client = self.pub.client
        self.enterContext(patch.object(self.client, "is_connected", return_value=True))
        self.enterContext(patch.object(self.client, "subscribe"))
        self.reports = []
        self.start_red()

    def start_red(self):
        self.state.activate_rune(2, "red")
        self.state.set_rune_metrics(4, "7.25", "red")

    def reset_case(self):
        self.state.reset_all()
        self.pub.select_robot(3)
        self.connect()

    def connect(self):
        self.client.on_connect(self.client, None, {}, 0)
        self.client.on_subscribe(self.client, None, 1, (0,))

    def save(self, shooter):
        state = self.state.get_state()
        self.state.set_performance_sample(
            {"shooter": shooter}, expected_robot_id=state["currentRobotId"],
            expected_round=state["gameStatus"]["current_round"], expected_generation=state["performanceGeneration"])

    def game(self):
        self.pub._publish_game_status(self.state.get_state())

    def tick(self, rune=None, performance=None):
        self.reports.clear()
        self.pub.running = True
        with patch.object(self.pub._stop_event, "wait", side_effect=lambda _: setattr(self.pub, "running", False)):
            self.pub._publish_loop_1hz()
        self.assertNotIn("1Hz 发布错误", self.log.getvalue())
        expected = [(topic, raw, 0, False) for topic, raw in ((RUNE, rune), (PERFORMANCE, performance))
                    if raw is not None]
        self.assertCountEqual(self.reports, expected)

    def test_paho_inflight_queue_cannot_be_overtaken_after_switch_or_round_change(self):
        # Keep Paho's real publish queue, MID assignment and PUBACK handling. Only
        # replace the network writer. Never acknowledge a packet still in the queue.
        sent = {}

        def wire(mid, topic, payload, qos, retain, *args, **kwargs):
            sent[mid] = topic.decode()
            if sent[mid] in (RUNE, PERFORMANCE):
                self.reports.append((sent[mid], payload.hex(), qos, retain))
            return mqtt.MQTT_ERR_SUCCESS

        def acknowledge(mid):
            self.assertIn(mid, sent)
            self.client._in_packet.update(remaining_length=2, packet=mid.to_bytes(2, "big"))
            self.assertEqual(self.client._handle_pubackcomp("PUBACK"), mqtt.MQTT_ERR_SUCCESS)

        self.enterContext(patch.object(self.client, "_send_publish", side_effect=wire))
        self.game()
        self.pub._publish_robot_static_status(self.state.get_state())
        for mid in list(self.client._out_messages):
            acknowledge(mid)

        for topic in (STATIC, GAME):
            with self.subTest(queued=topic):
                for _ in range(self.client.max_inflight_messages - self.client._inflight_messages):
                    self.client.publish("RobotDynamicStatus", b"", qos=1)
                self.assertEqual(self.client._inflight_messages, self.client.max_inflight_messages)
                if topic == STATIC:
                    self.pub.select_robot(103)
                else:
                    self.state.set_round_config(current_round=2)
                    self.game()
                self.save(1)
                self.tick()
                queued = next(m for m in self.client._out_messages.values() if m.topic == topic)
                self.assertEqual(queued.state, mqtt.mqtt_ms_queued)
                self.assertEqual(queued.info.rc, mqtt.MQTT_ERR_SUCCESS)
                self.assertNotIn(queued.mid, sent)
                for mid in list(self.client._out_messages):
                    if mid != queued.mid:
                        acknowledge(mid)
                self.assertEqual(sent[queued.mid], topic)
                self.assertFalse(queued.info.is_published())
                self.tick()
                self.state.activate_rune(2, "blue")
                self.state.set_rune_metrics(2, "8.5", "blue")
                self.save(2)
                acknowledge(queued.mid)
                self.tick("080210021d00000841", "0802")
                for mid in list(self.client._out_messages):
                    acknowledge(mid)

    def test_reconnect_replays_old_qos1_before_accepting_new_prerequisites(self):
        """Run Paho's CONNACK callback, replay and SUBACK processing without sockets."""
        client = self.client
        frames, subscriptions = [], []
        pool = self.enterContext(ThreadPoolExecutor(max_workers=1))

        def wire(mid, topic, payload, qos, retain, *args, **kwargs):
            topic = topic.decode()
            if topic == GAME:
                frames.append((GAME, GameStatus.FromString(payload).current_round))
            elif topic == STATIC:
                frames.append((STATIC, RobotStaticStatus.FromString(payload).robot_id))
            elif topic in (RUNE, PERFORMANCE):
                frames.append((topic, payload.hex()))
            return mqtt.MQTT_ERR_SUCCESS

        def tick():
            for run in (self.pub._publish_loop_5hz, self.pub._publish_loop_1hz):
                self.pub.running = True
                with patch.object(self.pub._stop_event, "wait", side_effect=lambda _: setattr(self.pub, "running", False)):
                    run()
            self.assertNotIn("1Hz 发布错误", self.log.getvalue())

        def subscribe(*args, **kwargs):
            mid = client._mid_generate()
            subscriptions.append(mid)
            if len(subscriptions) == 1 and self.pub.connection_generation > 1:
                # The worker used to race ahead of the replay inside on_connect.
                pool.submit(tick).result(timeout=3)
            return mqtt.MQTT_ERR_SUCCESS, mid

        def connack():
            client._in_packet.update(remaining_length=2, packet=b"\x00\x00")
            self.assertEqual(client._handle_connack(), mqtt.MQTT_ERR_SUCCESS)
            self.assertTrue(subscriptions)
            for mid in subscriptions:
                client._in_packet.update(remaining_length=3, packet=mid.to_bytes(2, "big") + b"\x00")
                client._handle_suback()
            subscriptions.clear()

        def pubacks():
            for mid in list(client._out_messages):
                client._in_packet.update(remaining_length=2, packet=mid.to_bytes(2, "big"))
                self.assertEqual(client._handle_pubackcomp("PUBACK"), mqtt.MQTT_ERR_SUCCESS)

        self.enterContext(patch.object(client, "_send_publish", side_effect=wire))
        self.enterContext(patch.object(client, "loop_write", return_value=mqtt.MQTT_ERR_SUCCESS))
        client.subscribe.side_effect = subscribe
        connack()
        self.game()
        self.pub._publish_robot_static_status(self.state.get_state())
        self.assertEqual(frames, [(GAME, 1), (STATIC, 3)])
        frames.clear()
        self.pub._on_disconnect(client, None, 1)
        self.state.set_round_config(current_round=2)
        self.pub.select_robot(103)
        self.state.activate_rune(2, "blue")
        self.state.set_rune_metrics(4, 7.25, "blue")
        self.save(2)
        client._messages_reconnect_reset()
        connack()
        self.assertEqual(frames, [(GAME, 1), (STATIC, 3)])
        pubacks()
        tick()
        self.assertEqual(frames[2:], [(GAME, 2), (STATIC, 103)])
        pubacks()
        tick()
        self.assertEqual(frames[4:6], [(GAME, 2), (STATIC, 103)])
        self.assertCountEqual(frames[6:], [(RUNE, PROGRESS), (PERFORMANCE, "0802")])
        pubacks()

    def test_private_rune_guard_and_failure_do_not_affect_performance(self):
        self.receipts()
        self.assertNotIn("_runeAction", self.state.get_state())
        self.game()
        self.save(0)
        with patch.object(self.state, "submit_rune_sample", side_effect=ValueError("invalid rune")):
            self.tick(None, "0800")
        self.tick(PROGRESS, "0800")

    def receipts(self):
        overrides = {}
        success = SimpleNamespace(rc=0, is_published=lambda: True)

        def submit(topic, payload, qos=0, retain=False):
            if topic in (RUNE, PERFORMANCE):
                self.reports.append((topic, payload.hex(), qos, retain))
            result = overrides.get(topic, success)
            if isinstance(result, Exception):
                raise result
            return result

        self.enterContext(patch.object(self.client, "publish", side_effect=submit))
        return overrides

    def tick_during_ack(self, receipts, action, rune=None, performance=None):
        def during_wait():
            action()
            pending.acknowledged = True

        pending = Pending(during_wait)
        with patch.dict(receipts, {STATIC: pending}):
            self.tick(rune, performance)
            self.assertTrue(pending.acknowledged, "Identity wait was skipped or interrupted")

    def test_one_wait_budget_for_both_readings_and_no_cross_topic_failure(self):
        receipts = self.receipts()
        game, identity = Pending(), Pending()
        receipts.update({GAME: game, STATIC: identity})
        self.save(0)
        self.game()
        now = 0.0

        def first_ack():
            nonlocal now
            game.acknowledged = True
            now += 0.075

        game.on_wait = first_ack
        with patch("simulator.server.mqtt_publisher.time.monotonic", side_effect=lambda: now):
            self.tick()
        self.assertEqual(len(game.waits), 1)
        self.assertEqual(len(identity.waits), 1)
        self.assertAlmostEqual(game.waits[0], 0.1)
        self.assertAlmostEqual(identity.waits[0], 0.025)
        identity.acknowledged = True
        self.tick(PROGRESS, "0800")
        for topic in (RUNE, PERFORMANCE):
            receipts[topic] = RuntimeError("simulated send failure")
            self.tick(PROGRESS, "0800")
            del receipts[topic]

    def test_same_round_failure_blocks_rune_even_without_a_performance_sample(self):
        receipts = self.receipts()
        self.game()
        self.tick(PROGRESS)
        for topic in (GAME, STATIC):
            receipts[topic] = SimpleNamespace(rc=15)
            self.game()
            self.tick()
            del receipts[topic]
            self.game()
            self.tick(PROGRESS)

    def test_manual_reset_or_result_during_wait_cannot_restore_old_progress(self):
        receipts = self.receipts()
        for change, current, following in (
            ("reset", None, IDLE), ("other_team", PROGRESS, PROGRESS),
            ("restart", None, "080210001d00000000"),
            ("finish", None, FINISHED), ("pending", None, "0802"),
        ):
            with self.subTest(change=change):
                self.reset_case()
                self.start_red()
                self.save(0)
                self.game()

                def event(event_id, param):
                    if event_id == 4:
                        raise ValueError("notification refused")

                def update():
                    if change in ("reset", "restart"):
                        self.state.reset_activate_rune(2, "red")
                        if change == "restart":
                            self.state.activate_rune(2, "red")
                    elif change == "other_team":
                        self.state.reset_activate_rune(2, "blue")
                    elif change == "finish":
                        self.state.finish_activate_rune(2, "red", arms=10, rings="9.6")
                    else:
                        with self.assertRaisesRegex(ValueError, "10,9.6"):
                            self.state.finish_activate_rune(2, "red", arms=10, rings="9.6", publish=event)

                self.tick_during_ack(receipts, update, current, "0800")
                self.tick(following, "0800")

    def test_scenario_clock_can_expire_only_the_rune_while_waiting(self):
        receipts = self.receipts()

        def set_clock(seconds):
            self.state.set_base_game_status(dict(stage_elapsed_sec=seconds, is_paused=True))

        # At the phase boundary even an idle reading with identical bytes belongs
        # to a different rune. A timeout on the opposite side is irrelevant.
        for team, start, before, after, current, following in (
            ("red", 0, 19, 20, None, IDLE),
            ("blue", 0, 19, 20, IDLE, IDLE),
            (None, 0, 179, 180, None, IDLE),
            ("red", 160, 179, 180, None, None),
        ):
            with self.subTest(team=team, start=start, after=after):
                self.reset_case()
                generation = self.state.get_state()["runeScenario"]["generation"]
                self.state.begin_rune_scenario(expected_round=1, expected_generation=generation)
                set_clock(start)
                if team:
                    generation = self.state.get_state()["runeScenario"]["generation"]
                    self.state.start_scenario_rune(1, team, expected_round=1, expected_generation=generation)
                set_clock(before)
                self.save(1)
                self.game()

                self.tick_during_ack(receipts, lambda: set_clock(after), current, "0801")
                self.game()
                self.tick(following, "0801")

    def test_change_during_wait_invalidates_the_old_reading(self):
        receipts = self.receipts()
        worker = self.enterContext(ThreadPoolExecutor(max_workers=1))

        def scene(operation):
            generation = self.state.get_state()["runeScenario"]["generation"]
            operation(expected_round=1, expected_generation=generation)

        def change_context(change):
            # Check these from another thread because two of the locks are reentrant.
            for lock in (self.pub._status_publish_lock, self.pub._connection_lock, self.state.lock):
                if not lock.acquire(blocking=False):
                    return False
                lock.release()
            if change in ("seat", "seat_back"):
                self.pub.select_robot(103)
                if change == "seat_back":
                    self.pub.select_robot(3)
            elif change in ("round", "round_back"):
                self.state.set_round_config(current_round=2)
                if change == "round_back":
                    self.state.set_round_config(current_round=1)
            elif change == "reset":
                self.state.reset_all()
            elif change == "begin":
                scene(self.state.begin_rune_scenario)
            elif change == "end":
                scene(self.state.end_rune_scenario)
            elif change == "reconnect":
                self.client.on_disconnect(self.client, None, 1)
                self.connect()
            return True

        for change in ("seat", "seat_back", "round", "round_back", "reset", "begin", "end", "reconnect"):
            with self.subTest(change=change):
                self.reset_case()
                self.start_red()
                if change == "end":
                    scene(self.state.begin_rune_scenario)
                self.game()

                def during_wait():
                    self.assertTrue(worker.submit(change_context, change).result(timeout=2))

                self.tick_during_ack(receipts, during_wait)
                self.game()
                self.tick(PROGRESS if change in ("seat_back", "end", "reconnect") else IDLE)


if __name__ == "__main__":
    unittest.main()
