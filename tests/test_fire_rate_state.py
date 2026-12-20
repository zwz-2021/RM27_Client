"""AT-020/062/063: independent tag 3 presence, shared team values and publication guards."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import redirect_stdout
from io import StringIO
from threading import Barrier
import unittest
from unittest.mock import patch

from paho.mqtt.client import MQTTMessageInfo

from simulator.protocol.rm27_base_pb2 import RobotDynamicStatus
from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.state_manager import StateManager


FIELD = "last_projectile_fire_rate"
BAD = (True, False, -1, -1e-70, float("nan"), float("inf"), -float("inf"), 10 ** 500,
       "", " ", " 1", "1 ", "1_0", "１２", "-3", "+1", "1e", "1e-999", "1e-46", "3.5e38", {}, [])


class FireRateTest(unittest.TestCase):
    def setUp(self):
        self.enterContext(redirect_stdout(StringIO()))
        self.state = StateManager()
        self.pub = MQTTPublisher(self.state)
        self.pub.select_robot(3)
        self.index = self.state.robot_ids.index(3)

    def context(self):
        view = self.state.get_state()
        return dict(robot_id=view["currentRobotId"], expected_round=view["gameStatus"]["current_round"],
                    expected_generation=view["robotDynamicStatusGeneration"])

    def edit(self, value, **extra):
        return self.state.set_robot_dynamic_status({FIELD: value, **extra})

    def shared(self):
        return self.state.global_unit_status["robot_fire_rate"][self.index]

    def detail(self, **extra):
        self.state.set_robot_detail(self.index, level=2, heat=7.5, power=31, hold_heat=True, **extra)

    def snapshot(self):
        view = self.state.get_state()
        team = self.state.global_unit_status
        return (view["robotDynamicStatus"], view["robotStaticStatus"],
                {k: team[k][self.index] for k in ("robot_level", "robot_heat", "robot_heat_manual_hold",
                                                  "robot_power", "robot_fire_rate", "robot_bullets")})

    def test_each_seat_owns_presence_and_value(self):
        expected = {}
        self.assertEqual(len(self.state.robot_ids), 12)
        for i, rid in enumerate(self.state.robot_ids):
            self.pub.select_robot(rid)
            self.assertEqual(self.state.get_robot_dynamic_status()[FIELD], 0)
            value = i + .375
            self.edit(value)
            if i % 3 == 1:
                self.edit(None)
                self.assertEqual(self.state.global_unit_status["robot_fire_rate"][i], value)
            elif i % 3 == 2:
                self.edit(0)
            expected[rid] = (value, None, 0)[i % 3]
        for rid, value in reversed(expected.items()):
            self.pub.select_robot(rid)
            payloads = {}
            with patch.object(self.pub, "_publish", side_effect=lambda topic, raw: payloads.update({topic: raw})):
                self.pub._publish_robot_dynamic_status(self.state.get_state())
            msg = RobotDynamicStatus.FromString(payloads["RobotDynamicStatus"])
            self.assertEqual(msg.HasField(FIELD), value is not None)
            self.assertTrue(msg.HasField("reserved"))
            self.assertEqual(msg.reserved, 0)
            if value is not None:
                self.assertEqual(msg.last_projectile_fire_rate, value)

    def test_legacy_detail_cannot_restore_omitted_field_or_erase_unrelated_sample(self):
        self.detail(fire_rate="13.375")
        self.detail()
        self.assertEqual(self.state.get_robot_dynamic_status()[FIELD], 13.375)
        self.edit(None)
        self.assertEqual(self.shared(), 13.375)
        self.pub.select_robot(103)
        self.detail(fire_rate=0.1)
        self.assertEqual(self.shared(), 0.10000000149011612)
        self.assertEqual(self.state.get_robot_dynamic_status()[FIELD], 0)
        self.pub.select_robot(3)
        self.assertNotIn(FIELD, self.state.get_robot_dynamic_status())
        self.edit(".125")
        self.assertEqual(self.shared(), .125)
        self.assertEqual(self.state.get_robot_dynamic_status()[FIELD], .125)

    def test_team_cell_rejects_bad_indices_and_expired_forms_before_writing(self):
        def form():
            context = self.context()
            return dict(expected_round=context["expected_round"], expected_generation=context["expected_generation"],
                        fire_rate="8.5", heat=25)

        save = self.state.set_basic_robot_values
        self.edit("3.75")
        good = form()
        before = self.snapshot()
        for key in ("expected_round", "expected_generation"):
            incomplete = good.copy()
            incomplete.pop(key)
            with self.assertRaises(ValueError):
                save(self.index, incomplete)
            for invalid in (None, True, 0.5, str(good[key]), good[key] + 1):
                with self.assertRaises(ValueError):
                    save(self.index, {**good, key: invalid})
        for index in (-1, len(self.state.robot_ids), True, "1", 1.5, None):
            with self.assertRaises(ValueError):
                save(index, good)
        for raw in (*BAD, None):
            with self.assertRaises(ValueError):
                save(self.index, {**good, "fire_rate": raw})
        self.assertEqual(self.snapshot(), before)
        for change in ("seat", "round", "reset"):
            draft = form()
            if change == "seat":
                self.pub.select_robot(103)
                self.pub.select_robot(3)
            elif change == "round":
                self.state.set_round_config(current_round=2)
                self.state.set_round_config(current_round=1)
            else:
                self.state.reset_all()
            before = self.snapshot()
            with self.assertRaises(ValueError):
                save(self.index, draft)
            self.assertEqual(self.snapshot(), before)

    def test_team_cell_can_update_another_seat_without_restoring_tag(self):
        self.edit(None)
        self.pub.select_robot(103)
        self.edit(7.5)
        selected = self.state.get_robot_dynamic_status()
        ctx = self.context()
        self.state.set_basic_robot_values(self.index, {
            "expected_round": ctx["expected_round"], "expected_generation": ctx["expected_generation"],
            "fire_rate": "0.1"})
        self.assertEqual(self.shared(), 0.10000000149011612)
        self.assertEqual(self.state.get_robot_dynamic_status(), selected)
        self.pub.select_robot(3)
        self.assertNotIn(FIELD, self.state.get_robot_dynamic_status())

    def test_invalid_input_rejects_whole_edit_in_both_paths(self):
        self.edit("12.5")
        original = self.snapshot()
        for bad in BAD:
            with self.subTest(raw=bad):
                with self.assertRaises(ValueError):
                    self.edit(bad, current_health=20, current_heat=9, current_buffer_energy=1)
                self.assertEqual(self.snapshot(), original)
                with self.assertRaises(ValueError):
                    self.detail(fire_rate=bad, bullets=13)
                self.assertEqual(self.snapshot(), original)
        with self.assertRaises(ValueError):
            self.detail(fire_rate=None)
        self.assertEqual(self.snapshot(), original)
        with self.assertRaises(ValueError):
            self.edit(None, current_buffer_energy=-1)
        self.assertEqual(self.snapshot(), original)

    def test_concurrent_disjoint_edits_merge_but_old_seat_and_round_cannot_write(self):
        old = self.context()
        with ThreadPoolExecutor(max_workers=2) as pool:
            for n in range(12):
                gate = Barrier(2, timeout=3)

                def edit(fields):
                    gate.wait()
                    self.state.set_robot_dynamic_status({**old, **fields})

                rate = n + .5 if n % 2 else None
                list(pool.map(edit, [{FIELD: rate}, {"current_heat": n + .25, "current_buffer_energy": n}]))
                sample = self.state.get_robot_dynamic_status()
                self.assertEqual((sample["current_heat"], sample["current_buffer_energy"]), (n + .25, n))
                self.assertEqual(sample.get(FIELD), rate)
                self.assertEqual(FIELD in sample, rate is not None)
        self.pub.select_robot(103)
        self.pub.select_robot(3)
        with self.assertRaises(ValueError):
            self.edit(None, **old)
        old = self.context()
        self.state.set_round_config(current_round=2)
        self.state.set_round_config(current_round=1)
        with self.assertRaises(ValueError):
            self.edit(None, **old)
        self.assertEqual(self.state.get_robot_dynamic_status()[FIELD], 11.5)

    def test_reset_and_next_match_restore_opening_zero_for_all_seats(self):
        for action in (self.state.reset_all, self.state.reset_match_simulation, self.state.start_match):
            with self.subTest(action=action.__name__):
                for i, rid in enumerate(self.state.robot_ids):
                    self.pub.select_robot(rid)
                    self.edit(4.5 if i % 2 else None)
                old = self.context()
                self.state.set_match_stage(5)
                action()
                with self.assertRaises(ValueError):
                    self.edit(9, **old)
                for rid in self.state.robot_ids:
                    self.pub.select_robot(rid)
                    self.assertEqual(self.state.get_robot_dynamic_status()[FIELD], 0)

    def test_round_notification_and_ack_wake_dynamic_worker_without_a_burst(self):
        pub = self.pub
        pub.connected = pub.running = True
        messages, waiting = [], []
        receipts = []

        def publish(topic, raw, qos=1):
            info = MQTTMessageInfo(len(receipts) + 1)
            receipts.append(info)
            if topic == "RobotDynamicStatus":
                messages.append(RobotDynamicStatus.FromString(raw).last_projectile_fire_rate)
            return info

        pub._publish = publish
        pub._publish_game_status(self.state.get_state())
        pub.publish_robot_static_status()
        for info in receipts:
            info._set_as_published()
        self.state.set_round_config(current_round=2)
        self.edit(3.5)

        def submit(timeout):
            waiting.append(("round", timeout, pub._status_publish_lock.locked()))
            if pub._status_publish_lock.locked():
                raise RuntimeError("Round submission would block on the publisher lock")
            with pub._status_publish_lock:
                pub._publish_game_status(self.state.get_state())
            return pub._round_submitted.is_set()

        def acknowledge(info, timeout):
            waiting.append(("ack", timeout, pub._status_publish_lock.locked()))
            self.edit(7.25)
            info._set_as_published()

        with (patch.object(pub._round_submitted, "wait", side_effect=submit),
              patch.object(MQTTMessageInfo, "wait_for_publish", acknowledge),
              patch.object(pub._stop_event, "wait", return_value=True) as pause):
            pub._publish_loop_10hz()
        self.assertEqual(waiting, [("round", .1, False), ("ack", .1, False)])
        self.assertTrue(pub._round_submitted.is_set())
        self.assertEqual(messages, [7.25])
        pause.assert_called_once()
        self.assertGreater(pause.call_args.args[0], 0)

    def test_dynamic_tick_waits_for_current_round_and_identity_without_blocking(self):
        sent = []

        def publish(topic, raw, qos=1):
            info = MQTTMessageInfo(len(sent) + 1)
            sent.append((topic, info))
            return info

        pub = self.pub
        pub._publish = publish
        pub.connected = True

        def tick(expected=False):
            start = len(sent)
            pub._publish_dynamic_tick()
            self.assertEqual([topic for topic, _ in sent[start:]], ["RobotDynamicStatus"] if expected else [])

        tick()
        pub._publish_game_status(self.state.get_state())
        game = sent[-1][1]
        pub.publish_robot_static_status()
        identity = sent[-1][1]
        tick()
        identity._set_as_published()
        tick()
        game._set_as_published()
        tick(True)
        self.pub.select_robot(103)
        tick()
        pub.publish_robot_static_status()
        tick()
        sent[-1][1]._set_as_published()
        tick(True)
        self.state.set_round_config(current_round=2)
        tick()
        pub._publish_game_status(self.state.get_state())
        tick()
        sent[-1][1]._set_as_published()
        tick(True)
        with patch.object(pub, "_publish", return_value=None):
            pub.publish_robot_static_status()
        tick()
        pub.publish_robot_static_status()
        sent[-1][1]._set_as_published()
        tick(True)
        with patch.object(pub, "_publish", return_value=None):
            pub._publish_game_status(self.state.get_state())
        tick()
        pub._publish_game_status(self.state.get_state())
        sent[-1][1]._set_as_published()
        tick(True)
        # Reconnect clears both receipts. New prerequisites wait for Paho's
        # replay of earlier QoS 1 publications, even with unchanged IDs.
        pub.connection_generation = 1
        pub.client.on_disconnect(pub.client, None, 1)
        tick()
        with patch.object(pub.client, "subscribe"):
            pub.client.on_connect(pub.client, None, {}, 0)
        start = len(sent)
        pub._publish_game_status(self.state.get_state())
        pub.publish_robot_static_status()
        tick()
        self.assertEqual(len(sent), start)
        pub.client.on_subscribe(pub.client, None, 1, (0,))
        tick()
        pub._publish_game_status(self.state.get_state())
        sent[-1][1]._set_as_published()
        tick()
        pub.publish_robot_static_status()
        tick()
        sent[-1][1]._set_as_published()
        tick(True)


if __name__ == "__main__":
    unittest.main()
