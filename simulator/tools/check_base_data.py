"""Offline checks of the simulator's actual step-1 payloads and console events.

Run from the repository root: python -m simulator.tools.check_base_data
No Broker, Qt GUI or robot is required.
"""
from __future__ import annotations

import asyncio
from collections import Counter
import contextlib
import io
import struct
import time
import unittest
from unittest.mock import patch
from paho.mqtt.client import MQTTMessageInfo

from simulator.protocol import rm27_base_pb2 as pb
from simulator.server import protocol
from simulator.server.match_simulation_engine import MatchSimulationEngine
from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.state_manager import StateManager
from simulator.server.udp_sender import UDPSender


class BaseDataChecks(unittest.TestCase):
    def setUp(self):
        self.output = io.StringIO()
        self.quiet = contextlib.redirect_stdout(self.output)
        self.quiet.__enter__()
        self.state = StateManager()
        self.publisher = MQTTPublisher(self.state)
        self.payloads = {}
        self.publisher._publish = lambda topic, payload, qos=1: self.payloads.update({topic: payload})

    def tearDown(self):
        self.quiet.__exit__(None, None, None)

    def decode(self, topic):
        return getattr(pb, topic).FromString(self.payloads[topic])

    def test_health_order_is_documented_eight_and_p002_is_six(self):
        for index, rid in enumerate(self.state.robot_ids):
            self.state.set_basic_robot_values(index, {"health": rid * 10, "bullets": -rid})
        self.publisher._publish_global_unit_status(self.state.get_state())
        message = self.decode("GlobalUnitStatus")
        self.assertEqual(list(message.robot_health), [10, 30, 40, 70, 1010, 1030, 1040, 1070])
        self.assertEqual(list(message.robot_bullets), [-1, 0, -3, -4, -6, -7])
        self.assertFalse(message.HasField("base_shield"))
        self.assertFalse(message.HasField("total_CP_ally"))
        self.publisher.current_robot_id = 101
        self.publisher._publish_global_unit_status(self.state.get_state())
        blue = self.decode("GlobalUnitStatus")
        self.assertEqual(list(blue.robot_health), [1010, 1030, 1040, 1070, 10, 30, 40, 70])
        self.assertEqual(list(blue.robot_bullets), [-101, 0, -103, -104, -106, -107])

    def test_r_b_outposts_do_not_swap_with_perspective(self):
        self.state.global_unit_status.update(red_outpost_health=123, blue_outpost_health=456)
        for rid in (1, 101):
            self.publisher.current_robot_id = rid
            self.publisher._publish_global_unit_status(self.state.get_state())
            message = self.decode("GlobalUnitStatus")
            self.assertEqual((message.outpost_R_health, message.outpost_B_health), (123, 456))

    def test_opening_health_by_role_and_demo(self):
        # Rules tables 3-6, 5-16 and 5-17. Aircraft have no defined static HP here.
        for rid in self.state.robot_ids:
            self.state.select_robot(rid)
            expected = {1: 400, 3: 200, 4: 200, 5: 200, 7: 400}.get(rid % 100)
            snapshot = self.state.get_state()
            self.publisher._publish_robot_static_status(snapshot)
            message = self.decode("RobotStaticStatus")
            self.assertEqual(message.HasField("max_health"), expected is not None)
            if expected is not None:
                self.assertEqual(message.max_health, expected)
                self.assertEqual(snapshot["robotDynamicStatus"]["current_health"], expected)
                self.assertEqual(snapshot["globalUnitStatus"]["robot_health"][self.state.robot_ids.index(rid)], expected)
        self.state.select_robot(3)
        self.state.set_robot_static_status({"max_health": 275})
        self.state.reset_all()
        self.assertEqual(self.state.get_robot_static_status()["max_health"], 200)
        engine = MatchSimulationEngine(self.state, clock=lambda: 0.0)
        engine.control("start", mode="quick", features={"events": False})
        for now in (0.0, 20.0, 35.0, 40.0):
            frame = engine.tick(now=now)
            units = self.state.get_state()["globalUnitStatus"]
            for robot in frame["robots"]:
                idx = robot["index"]
                self.assertEqual(robot["max_hp"], units["robot_max_hp"][idx])
                self.assertEqual(robot["hp"], units["robot_health"][idx])
                self.assertLessEqual(robot["hp"], robot["max_hp"])
                if now == 0:
                    self.assertEqual(robot["hp"], robot["max_hp"])

    def test_optional_static_max_health_does_not_write_current_or_team_health(self):
        for rid in (3, 103):
            self.state.select_robot(rid)
            self.publisher.current_robot_id = rid
            index = self.state.robot_ids.index(rid)
            self.state.set_robot_dynamic_status({"current_health": 137})
            baseline = list(self.state.get_state()["globalUnitStatus"]["robot_health"])
            for sample, legacy in ((275, 275), (0, 275), (None, 275), (65535, 65535),
                                   (65536, 65535), (4294967295, 65535), (100, 100)):
                self.state.set_robot_static_status({"max_health": sample})
                self.state.select_robot(1)
                self.state.select_robot(rid)
                self.state.set_robot_static_status({"max_heat": 301})
                snapshot = self.state.get_state()
                self.publisher._publish_robot_static_status(snapshot)
                self.publisher._publish_robot_dynamic_status(snapshot)
                self.publisher._publish_global_unit_status(snapshot)
                report = self.decode("RobotStaticStatus")
                self.assertEqual(report.HasField("max_health"), sample is not None)
                self.assertEqual(report.max_health, sample or 0)
                self.assertEqual(report.max_heat, 301)
                self.assertEqual(snapshot["globalUnitStatus"]["robot_max_hp"][index], legacy)
                self.assertEqual(snapshot["globalUnitStatus"]["robot_health"], baseline)
                self.assertEqual(self.decode("RobotDynamicStatus").current_health, 137)
                self.assertEqual(self.decode("GlobalUnitStatus").robot_health[1], 137)
            self.state.set_robot_hp(index, 150)
            self.assertEqual(self.state.get_state()["robotDynamicStatus"]["current_health"], 100)
            before = self.state.get_robot_static_status()
            for value in (True, -1, 1.5, "1e3", "4294967296"):
                with self.assertRaises(ValueError):
                    self.state.set_robot_static_status({"max_health": value, "max_heat": 222})
                self.assertEqual(self.state.get_robot_static_status(), before)

    def test_max_health_resets_only_on_new_game(self):
        self.state.select_robot(103)
        self.state.set_robot_static_status({"max_health": 275})
        self.state.set_robot_dynamic_status({"current_health": 137})
        self.state.set_round_config(total_rounds=3, current_round=2)
        self.assertEqual(self.state.get_robot_static_status()["max_health"], 275)
        self.assertEqual(self.state.get_state()["robotDynamicStatus"]["current_health"], 137)
        self.state.set_match_stage(5)
        self.state.start_match()
        new_game = self.state.get_state()
        self.assertEqual(new_game["gameStatus"]["current_round"], 3)
        self.assertEqual(new_game["robotStaticStatus"]["max_health"], 200)
        self.assertEqual(new_game["robotDynamicStatus"]["current_health"], 200)
        self.assertEqual(new_game["globalUnitStatus"]["robot_max_hp"][self.state.robot_ids.index(103)], 200)

    def test_dynamic_hp_presence_and_team_snapshots(self):
        for rid in (3, 103):
            self.state.select_robot(rid)
            self.publisher.current_robot_id = rid
            index = self.state.robot_ids.index(rid)
            before = self.state.get_state()
            self.state.set_robot_dynamic_status({"current_health": 137})
            self.assertEqual(before["globalUnitStatus"]["robot_health"][index], 200)
            self.state.set_robot_dynamic_status({"current_health": None})
            self.state.select_robot(6)
            self.state.select_robot(rid)
            self.state.set_robot_dynamic_status({"current_buffer_energy": 27})
            saved = self.state.get_state()
            self.assertNotIn("current_health", saved["robotDynamicStatus"])
            self.assertEqual(saved["globalUnitStatus"]["robot_health"][index], 137)
            self.publisher._publish_robot_dynamic_status(saved)
            self.assertFalse(self.decode("RobotDynamicStatus").HasField("current_health"))
            self.state.set_basic_robot_values(index, {"health": 123})
            self.assertNotIn("current_health", self.state.get_robot_dynamic_status())
            self.assertEqual(saved["globalUnitStatus"]["robot_health"][index], 137)
            for value in (0, 4294967295, 444):
                self.state.set_robot_dynamic_status({"current_health": value})
                snapshot = self.state.get_state()
                self.publisher._publish_global_unit_status(snapshot)
                self.publisher._publish_robot_dynamic_status(snapshot)
                report = self.decode("RobotDynamicStatus")
                self.assertTrue(report.HasField("current_health"))
                self.assertEqual(report.current_health, value)
                self.assertEqual(self.decode("GlobalUnitStatus").robot_health[1], value)
                self.assertEqual(snapshot["robotStaticStatus"], before["robotStaticStatus"])
                self.assertEqual(report.current_buffer_energy, 27)
            for bad in (-1, 4294967296, True, 1.5, "", "1e2", [], {}):
                with self.assertRaisesRegex(ValueError, "当前血量"):
                    self.state.set_robot_dynamic_status({"current_health": bad, "current_buffer_energy": None})
                with self.assertRaisesRegex(ValueError, "当前血量"):
                    self.state.set_basic_robot_values(index, {"health": bad, "heat": 65.625})
                self.assertEqual(self.state.get_robot_dynamic_status(), snapshot["robotDynamicStatus"])
                self.assertEqual(self.state.get_state()["globalUnitStatus"], snapshot["globalUnitStatus"])

    def test_opening_dynamic_hp_and_resets(self):
        def check_opening():
            for rid in self.state.robot_ids:
                self.state.select_robot(rid)
                expected = {1: 400, 3: 200, 4: 200, 5: 200, 7: 400}.get(rid % 100)
                snapshot = self.state.get_state()
                self.publisher._publish_robot_dynamic_status(snapshot)
                report = self.decode("RobotDynamicStatus")
                self.assertEqual(report.HasField("current_health"), expected is not None)
                self.assertEqual(snapshot["robotDynamicStatus"].get("current_health"), expected)
                if expected is not None:
                    self.assertEqual(report.current_health, expected)
                self.state.set_robot_dynamic_status({"current_health": None if expected is not None else 17})

        check_opening()
        self.state.set_round_config(total_rounds=3, current_round=2)
        self.state.select_robot(103)
        self.assertNotIn("current_health", self.state.get_robot_dynamic_status())
        self.state.set_match_stage(5)
        self.state.start_match()
        check_opening()
        self.state.reset_all()
        check_opening()
        engine = MatchSimulationEngine(self.state, clock=lambda: 0.0)
        engine.control("start", mode="quick", features={"events": False})
        engine.tick(now=0.0)
        check_opening()

    def test_legacy_hp_overflow_is_local_and_recovers(self):
        for rid in (3, 103):
            self.state.select_robot(rid)
            sender = UDPSender(self.state, current_robot_id=rid)
            self.addCleanup(sender.stop)
            with patch.object(sender, "_send_packet") as send, patch.object(self.state, "log") as log:
                for hp in (0, 65535, 65536, 4294967295, 137):
                    self.state.set_robot_dynamic_status({"current_health": hp})
                    units = self.state.get_state()["globalUnitStatus"]
                    send.reset_mock()
                    sender._send_global_unit_status(units)
                    self.assertEqual(send.call_count, int(hp <= 65535))
                    if hp <= 65535:
                        self.assertEqual(struct.unpack(protocol.GAME_ROBOT_HP_FMT, send.call_args.args[1])[1], hp)
                    send.reset_mock()
                    sender._send_robot_status(units)
                    reports = [struct.unpack(protocol.ROBOT_STATUS_FMT, c.args[1]) for c in send.call_args_list]
                    self.assertEqual([r[0] for r in reports], [r for r in self.state.robot_ids if hp <= 65535 or r != rid])
                    self.assertEqual([r[2] for r in reports if r[0] == rid], [hp] if hp <= 65535 else [])
                    self.assertEqual(self.state.get_robot_dynamic_status()["current_health"], hp)
                warnings = [call.args[1] for call in log.call_args_list if call.args[0] == "UDP"]
                self.assertEqual(sum("暂停" in line for line in warnings), 2)
                self.assertEqual(sum("恢复" in line for line in warnings), 2)

    def test_legacy_status_uses_a_representable_limit_without_narrowing_mqtt(self):
        self.state.select_robot(103)
        self.state.set_robot_static_status({"max_health": 275})
        sender = UDPSender(self.state)
        self.addCleanup(sender.stop)
        with patch.object(sender, "_send_packet") as send:
            for maximum in (0, None, 4294967295):
                send.reset_mock()
                self.state.set_robot_static_status({"max_health": maximum})
                sender._send_robot_status(self.state.get_state()["globalUnitStatus"])
                self.assertEqual(send.call_count, len(self.state.robot_ids))
                packet = send.call_args_list[self.state.robot_ids.index(103)].args[1]
                self.assertEqual(struct.unpack(protocol.ROBOT_STATUS_FMT, packet)[:4], (103, 1, 200, 275))
                self.assertEqual(self.state.get_robot_static_status().get("max_health"), maximum)

    def test_opening_max_power_by_role_and_resets(self):
        for rid in self.state.robot_ids:
            with self.subTest(robot=rid):
                self.state.select_robot(rid)
                expected = {1: 50, 3: 45, 4: 45, 5: 45, 7: 100}.get(rid % 100)
                snapshot = self.state.get_state()
                self.publisher._publish_robot_static_status(snapshot)
                message = self.decode("RobotStaticStatus")
                self.assertEqual(snapshot["robotStaticStatus"].get("max_power"), expected)
                self.assertEqual(message.HasField("max_power"), expected is not None)
                if expected is not None:
                    self.assertEqual(message.max_power, expected)
        self.state.select_robot(103)
        self.state.set_robot_static_status({"max_power": 75})
        self.state.select_robot(3)
        self.assertEqual(self.state.get_robot_static_status()["max_power"], 45)
        self.state.select_robot(103)
        self.state.set_round_config(total_rounds=3, current_round=2)
        self.assertEqual(self.state.get_robot_static_status()["max_power"], 75)
        self.state.set_match_stage(5)
        self.state.start_match()
        self.assertEqual(self.state.get_robot_static_status()["max_power"], 45)
        self.state.set_robot_static_status({"max_power": None})
        self.state.reset_all()
        self.assertEqual(self.state.get_robot_static_status()["max_power"], 45)
        self.state.set_robot_static_status({"max_power": 0})
        engine = MatchSimulationEngine(self.state, clock=lambda: 0.0)
        engine.control("start", mode="quick", features={"events": False})
        engine.tick(now=0.0)
        self.assertEqual(self.state.get_robot_static_status()["max_power"], 45)

    def test_max_power_is_optional_and_independent_of_heat_and_energy(self):
        for rid in (3, 103):
            self.state.select_robot(rid)
            self.state.set_robot_static_status({"max_heat": 91, "heat_cooldown_rate": 12.375,
                                                "max_buffer_energy": 53, "max_chassis_energy": 137})
            self.state.set_robot_dynamic_status({"current_heat": 65.625, "current_buffer_energy": 27})
            before = self.state.get_state()
            expected = dict(before["robotStaticStatus"])
            for watts in (75, 0, None, 4294967295, 45):
                with self.subTest(robot=rid, watts=watts):
                    self.state.set_robot_static_status({"max_power": watts})
                    if watts is None:
                        del expected["max_power"]
                    else:
                        expected["max_power"] = watts
                    self.state.select_robot(6)
                    self.state.select_robot(rid)
                    self.state.set_robot_static_status({"max_heat": 91})
                    snapshot = self.state.get_state()
                    self.assertEqual(snapshot["robotStaticStatus"], expected)
                    self.assertEqual(snapshot["robotDynamicStatus"], before["robotDynamicStatus"])
                    self.publisher._publish_robot_static_status(snapshot)
                    fields = self.decode("RobotStaticStatus").ListFields()
                    self.assertEqual({field.name: v for field, v in fields}, expected)
            for bad in (-1, 4294967296, 1.5, True, "", "1e2", "12.0", "abc", [], {}):
                with self.subTest(robot=rid, invalid=bad), self.assertRaisesRegex(ValueError, "最大功率"):
                    self.state.set_robot_static_status({"max_heat": 555, "max_power": bad})
                self.assertEqual(self.state.get_robot_static_status(), expected)

    def test_opening_buffer_energy_by_role_and_resets(self):
        def check_opening(rid):
            self.state.select_robot(rid)
            snapshot = self.state.get_state()
            self.publisher._publish_robot_static_status(snapshot)
            report = self.decode("RobotStaticStatus")
            self.publisher._publish_robot_dynamic_status(snapshot)
            current = self.decode("RobotDynamicStatus")
            if rid in (6, 106):
                self.assertNotIn("current_buffer_energy", snapshot["robotDynamicStatus"])
                self.assertFalse(current.HasField("current_buffer_energy"))
                self.assertNotIn("max_buffer_energy", snapshot["robotStaticStatus"])
                self.assertFalse(report.HasField("max_buffer_energy"))
            else:
                self.assertEqual(snapshot["robotStaticStatus"]["max_buffer_energy"], 60)
                self.assertEqual(report.max_buffer_energy, 60)
                self.assertEqual(snapshot["robotDynamicStatus"]["current_buffer_energy"], 60)
                self.assertEqual(current.current_buffer_energy, 60)

        for rid in self.state.robot_ids:
            with self.subTest(robot=rid):
                check_opening(rid)
        self.state.select_robot(106)
        self.state.set_robot_dynamic_status({"current_buffer_energy": 0})
        self.state.set_robot_static_status({"max_buffer_energy": 0})
        self.state.select_robot(103)
        self.state.set_robot_static_status({"max_buffer_energy": None})
        self.state.set_robot_dynamic_status({"current_buffer_energy": 27})
        self.state.set_round_config(total_rounds=3, current_round=2)
        self.assertNotIn("max_buffer_energy", self.state.get_robot_static_status())
        self.assertEqual(self.state.get_robot_dynamic_status()["current_buffer_energy"], 27)
        self.state.set_match_stage(5)
        self.state.start_match()
        check_opening(106)
        check_opening(103)
        self.state.set_robot_static_status({"max_buffer_energy": 0})
        self.state.set_robot_dynamic_status({"current_buffer_energy": None})
        self.state.reset_all()
        check_opening(103)
        self.state.set_robot_static_status({"max_buffer_energy": 19})
        self.state.set_robot_dynamic_status({"current_buffer_energy": 0})
        engine = MatchSimulationEngine(self.state, clock=lambda: 0.0)
        engine.control("start", mode="quick", features={"events": False})
        engine.tick(now=0.0)
        check_opening(103)

    def test_current_energy_is_independent_and_optional(self):
        for rid in (3, 103):
            self.state.select_robot(rid)
            self.state.set_robot_static_status({"max_power": 75, "max_buffer_energy": 52, "max_chassis_energy": 137})
            self.state.set_robot_dynamic_status({"current_heat": 65.625, "current_experience": 17})
            index = self.state.robot_ids.index(rid)
            self.state.global_unit_status["robot_heat_manual_hold"][index] = False
            before = self.state.get_state()
            expected = dict(before["robotDynamicStatus"])
            for value in (300, 0, None, 4294967295, 27):
                with self.subTest(robot=rid, joules=value):
                    self.state.set_robot_dynamic_status({"current_buffer_energy": value})
                    if value is None:
                        del expected["current_buffer_energy"]
                    else:
                        expected["current_buffer_energy"] = value
                    self.state.select_robot(6)
                    self.assertNotIn("current_buffer_energy", self.state.get_robot_dynamic_status())
                    self.state.select_robot(rid)
                    self.state.set_robot_dynamic_status({"current_experience": 17})
                    snapshot = self.state.get_state()
                    self.assertEqual(snapshot["robotDynamicStatus"], expected)
                    self.assertEqual(snapshot["robotStaticStatus"], before["robotStaticStatus"])
                    self.assertFalse(self.state.global_unit_status["robot_heat_manual_hold"][index])
                    self.publisher._publish_robot_dynamic_status(snapshot)
                    fields = self.decode("RobotDynamicStatus").ListFields()
                    self.assertEqual({field.name: v for field, v in fields}, expected)
            for bad in (-1, 4294967296, 1.5, True, "", "1e2", "12.0", "abc", [], {}):
                with self.subTest(robot=rid, invalid=bad), self.assertRaisesRegex(ValueError, "当前缓冲能量"):
                    self.state.set_robot_dynamic_status({"current_heat": 5, "current_buffer_energy": bad})
                self.assertEqual(self.state.get_robot_dynamic_status(), expected)

    def test_opening_experience_by_role_and_resets(self):
        def check_opening():
            for rid in self.state.robot_ids:
                with self.subTest(robot=rid):
                    self.state.select_robot(rid)
                    snapshot = self.state.get_state()
                    self.publisher._publish_robot_dynamic_status(snapshot)
                    report = self.decode("RobotDynamicStatus")
                    infantry = rid in (3, 4, 5, 103, 104, 105)
                    for key, initial in (("current_experience", 0), ("experience_for_upgrade", 550)):
                        self.assertEqual(key in snapshot["robotDynamicStatus"], infantry)
                        self.assertEqual(report.HasField(key), infantry)
                        if infantry:
                            self.assertEqual(snapshot["robotDynamicStatus"][key], initial)
                            self.assertEqual(getattr(report, key), initial)

        check_opening()
        for rid in self.state.robot_ids:
            self.state.select_robot(rid)
            self.state.set_robot_dynamic_status({"current_experience": rid, "experience_for_upgrade": 37})
        self.state.set_round_config(total_rounds=3, current_round=2)
        for rid in self.state.robot_ids:
            self.state.select_robot(rid)
            self.assertEqual(self.state.get_robot_dynamic_status()["current_experience"], rid)
            self.assertEqual(self.state.get_robot_dynamic_status()["experience_for_upgrade"], 37)
        self.state.set_match_stage(5)
        self.state.start_match()
        check_opening()
        self.state.select_robot(3)
        self.state.set_robot_dynamic_status({"current_experience": None, "experience_for_upgrade": None})
        self.state.reset_all()
        check_opening()
        self.state.select_robot(103)
        self.state.set_robot_dynamic_status({"current_experience": 412, "experience_for_upgrade": 138})
        engine = MatchSimulationEngine(self.state, clock=lambda: 0.0)
        engine.control("start", mode="quick", features={"events": False})
        engine.tick(now=0.0)
        check_opening()

    def test_current_experience_is_optional_and_independent(self):
        self.check_optional_dynamic_uint("current_experience", "当前经验值", {"experience_for_upgrade": 37}, 550)

    def test_experience_for_upgrade_is_optional_and_independent(self):
        self.check_optional_dynamic_uint("experience_for_upgrade", "距下级仍需", {"current_experience": 550}, 300)

    def test_countdown_is_optional_and_independent(self):
        self.check_optional_dynamic_uint("out_of_combat_countdown", "脱战倒计时",
                                         {"is_out_of_combat": False, "can_remote_ammo": False}, 6)

    def test_combat_flag_is_optional_and_independent(self):
        self.check_optional_dynamic_bool("is_out_of_combat", "脱战状态", {"can_remote_heal": False})

    def test_remote_heal_permission_is_optional_and_independent(self):
        self.check_optional_dynamic_bool("can_remote_heal", "远程回血许可",
                                         {"current_health": 137, "is_out_of_combat": False, "can_remote_ammo": False})

    def test_remote_ammo_permission_is_optional_and_independent(self):
        self.check_optional_dynamic_bool("can_remote_ammo", "远程补弹许可",
                                         {"remaining_ammo": 137, "is_out_of_combat": False, "can_remote_heal": False})

    def check_optional_dynamic_bool(self, key, label, neighbors):
        for rid in (3, 103):
            self.state.select_robot(rid)
            self.state.set_robot_dynamic_status({"out_of_combat_countdown": 6, **neighbors})
            before = self.state.get_state()
            health = list(before["globalUnitStatus"]["robot_health"])
            expected = dict(before["robotDynamicStatus"])
            for value in (False, None, True, None, False):
                with self.subTest(robot=rid, flag=value):
                    self.state.set_robot_dynamic_status({key: value})
                    if value is None:
                        del expected[key]
                    else:
                        expected[key] = value
                    self.state.select_robot(6)
                    self.assertIs(self.state.get_robot_dynamic_status()[key], True)
                    self.state.select_robot(rid)
                    self.state.set_robot_dynamic_status({"out_of_combat_countdown": 6})
                    snapshot = self.state.get_state()
                    self.assertEqual(snapshot["robotStaticStatus"], before["robotStaticStatus"])
                    self.assertEqual(snapshot["globalUnitStatus"]["robot_health"], health)
                    self.assertEqual(snapshot["robotDynamicStatus"], expected)
                    self.assertIs(snapshot["robotDynamicStatus"].get(key), value)
                    self.publisher._publish_robot_dynamic_status(snapshot)
                    report = self.decode("RobotDynamicStatus")
                    self.assertEqual(report.HasField(key), value is not None)
                    self.assertEqual({f.name: v for f, v in report.ListFields()}, expected)
            for bad in (0, 1, -1, 2, 1.0, "", "0", "false", "yes", "abc", [], {}):
                with self.subTest(robot=rid, invalid=bad), self.assertRaisesRegex(ValueError, label):
                    self.state.set_robot_dynamic_status({key: bad, "out_of_combat_countdown": None,
                                                         "current_heat": 5, "current_health": 99})
                self.assertEqual(self.state.get_robot_dynamic_status(), expected)
                self.assertEqual(self.state.get_state()["globalUnitStatus"]["robot_health"], health)
            with self.assertRaises(ValueError):
                self.state.set_robot_dynamic_status({key: None, "out_of_combat_countdown": -1})
            self.assertEqual(self.state.get_robot_dynamic_status(), expected)

    def test_opening_combat_state_and_resets(self):
        def check_opening():
            for rid in self.state.robot_ids:
                with self.subTest(robot=rid):
                    self.state.select_robot(rid)
                    snapshot = self.state.get_state()
                    self.assertIs(snapshot["robotDynamicStatus"]["is_out_of_combat"], True)
                    self.assertIs(snapshot["robotDynamicStatus"]["can_remote_heal"], True)
                    self.assertIs(snapshot["robotDynamicStatus"]["can_remote_ammo"], True)
                    self.assertNotIn("out_of_combat_countdown", snapshot["robotDynamicStatus"])
                    self.publisher._publish_robot_dynamic_status(snapshot)
                    report = self.decode("RobotDynamicStatus")
                    self.assertTrue(report.is_out_of_combat)
                    self.assertTrue(report.can_remote_heal)
                    self.assertTrue(report.can_remote_ammo)
                    self.assertFalse(report.HasField("out_of_combat_countdown"))
                    self.state.set_robot_dynamic_status({"is_out_of_combat": False if rid < 100 else None,
                                                         "can_remote_heal": None if rid < 100 else False,
                                                         "can_remote_ammo": False if rid < 100 else None,
                                                         "out_of_combat_countdown": 6})

        check_opening()
        self.state.set_match_stage(5)
        self.state.start_match()
        check_opening()
        self.state.reset_all()
        check_opening()
        engine = MatchSimulationEngine(self.state, clock=lambda: 0.0)
        engine.control("start", mode="quick", features={"events": False})
        engine.tick(now=0.0)
        check_opening()

    def test_cumulative_count_is_optional_and_independent(self):
        self.check_optional_dynamic_uint("total_projectiles_fired", "累计已发弹量",
                                         {"remaining_ammo": 137, "can_remote_ammo": False}, 37)

    def test_remaining_ammo_is_optional_and_independent(self):
        self.check_optional_dynamic_uint("remaining_ammo", "剩余允许发弹量",
                                         {"total_projectiles_fired": 37, "can_remote_ammo": False}, 137)

    def test_opening_dynamic_counts_by_role_and_resets(self):
        def check_opening():
            for rid in self.state.robot_ids:
                with self.subTest(robot=rid):
                    self.state.select_robot(rid)
                    snapshot = self.state.get_state()
                    self.publisher._publish_robot_dynamic_status(snapshot)
                    report = self.decode("RobotDynamicStatus")
                    expected = {1: 0, 3: 0, 4: 0, 5: 0, 7: 300}.get(rid % 100)
                    self.assertEqual(snapshot["robotDynamicStatus"].get("remaining_ammo"), expected)
                    self.assertEqual(report.HasField("remaining_ammo"), expected is not None)
                    if expected is not None:
                        self.assertEqual(report.remaining_ammo, expected)
                    self.assertEqual(report.HasField("total_projectiles_fired"), expected is not None)
                    if expected is not None:
                        self.assertEqual(report.total_projectiles_fired, 0)
                    else:
                        self.assertNotIn("total_projectiles_fired", snapshot["robotDynamicStatus"])
                    self.state.set_robot_dynamic_status({"remaining_ammo": rid, "total_projectiles_fired": rid + 1})

        check_opening()
        self.state.set_round_config(total_rounds=3, current_round=2)
        for rid in self.state.robot_ids:
            self.state.select_robot(rid)
            self.assertEqual(self.state.get_robot_dynamic_status()["remaining_ammo"], rid)
            self.assertEqual(self.state.get_robot_dynamic_status()["total_projectiles_fired"], rid + 1)
        self.state.set_match_stage(5)
        self.state.start_match()
        check_opening()
        self.state.reset_all()
        check_opening()
        engine = MatchSimulationEngine(self.state, clock=lambda: 0.0)
        engine.control("start", mode="quick", features={"events": False})
        engine.tick(now=0.0)
        check_opening()

    def check_optional_dynamic_uint(self, key, label, other, sample):
        for rid in (3, 103):
            self.state.select_robot(rid)
            self.state.set_robot_static_status({"level": 4})
            self.state.set_robot_dynamic_status({**other, "current_buffer_energy": 27})
            before = self.state.get_state()
            expected = dict(before["robotDynamicStatus"])
            for value in (sample, 0, None, 4294967295, 27):
                with self.subTest(robot=rid, field=key, value=value):
                    self.state.set_robot_dynamic_status({key: value})
                    if value is None:
                        del expected[key]
                    else:
                        expected[key] = value
                    self.state.select_robot(6)
                    self.assertNotIn(key, self.state.get_robot_dynamic_status())
                    self.state.select_robot(rid)
                    self.state.set_robot_dynamic_status({"current_buffer_energy": 27})
                    snapshot = self.state.get_state()
                    self.assertEqual(snapshot["robotDynamicStatus"], expected)
                    self.assertEqual(snapshot["robotStaticStatus"], before["robotStaticStatus"])
                    self.assertEqual(snapshot["globalUnitStatus"]["robot_bullets"],
                                     before["globalUnitStatus"]["robot_bullets"])
                    self.publisher._publish_robot_dynamic_status(snapshot)
                    fields = self.decode("RobotDynamicStatus").ListFields()
                    self.assertEqual({field.name: v for field, v in fields}, expected)
            for bad in (-1, 4294967296, 1.5, True, "", "1e2", "12.0", "abc", [], {}):
                with self.subTest(robot=rid, field=key, invalid=bad), self.assertRaisesRegex(ValueError, label):
                    self.state.set_robot_dynamic_status({"current_buffer_energy": None, key: bad})
                self.assertEqual(self.state.get_robot_dynamic_status(), expected)
            with self.assertRaises(ValueError):
                self.state.set_robot_dynamic_status({key: None, "current_heat": -1})
            self.assertEqual(self.state.get_robot_dynamic_status(), expected)

    def test_dynamic_edits_reject_old_context_even_after_return(self):
        self.state.select_robot(3)
        self.state.set_robot_dynamic_status({"current_buffer_energy": None, "current_experience": None,
                                             "experience_for_upgrade": None, "is_out_of_combat": None,
                                             "out_of_combat_countdown": None, "can_remote_heal": None,
                                             "can_remote_ammo": None, "remaining_ammo": None,
                                             "total_projectiles_fired": None, "current_health": None})
        def context():
            snapshot = self.state.get_state()
            return {"robot_id": 3, "expected_round": snapshot["gameStatus"]["current_round"],
                    "expected_generation": snapshot["robotDynamicStatusGeneration"],
                    "current_buffer_energy": 12, "current_experience": 41, "experience_for_upgrade": 37,
                    "is_out_of_combat": False, "out_of_combat_countdown": 4, "can_remote_heal": False,
                    "can_remote_ammo": False, "remaining_ammo": 137, "total_projectiles_fired": 37,
                    "current_health": 137}

        old_robot = context()
        self.state.select_robot(103)
        self.state.select_robot(3)
        old_round = context()
        self.state.set_round_config(total_rounds=3, current_round=2)
        self.state.set_round_config(total_rounds=3, current_round=1)
        for stale in (old_robot, old_round, {**context(), "robot_id": 103},
                      {**context(), "expected_round": 2}, {**context(), "expected_generation": None}):
            with self.subTest(stale=stale), self.assertRaisesRegex(ValueError, "局次或机器人"):
                self.state.set_robot_dynamic_status(stale)
            self.assertNotIn("current_buffer_energy", self.state.get_robot_dynamic_status())
            self.assertNotIn("current_experience", self.state.get_robot_dynamic_status())
            self.assertNotIn("experience_for_upgrade", self.state.get_robot_dynamic_status())
            self.assertNotIn("is_out_of_combat", self.state.get_robot_dynamic_status())
            self.assertNotIn("out_of_combat_countdown", self.state.get_robot_dynamic_status())
            self.assertNotIn("can_remote_heal", self.state.get_robot_dynamic_status())
            self.assertNotIn("can_remote_ammo", self.state.get_robot_dynamic_status())
            self.assertNotIn("remaining_ammo", self.state.get_robot_dynamic_status())
            self.assertNotIn("total_projectiles_fired", self.state.get_robot_dynamic_status())
            self.assertNotIn("current_health", self.state.get_robot_dynamic_status())
        saved = self.state.set_robot_dynamic_status(context())
        self.assertEqual(saved["current_buffer_energy"], 12)
        self.assertEqual(saved["current_experience"], 41)
        self.assertEqual(saved["experience_for_upgrade"], 37)
        self.assertIs(saved["is_out_of_combat"], False)
        self.assertEqual(saved["out_of_combat_countdown"], 4)
        self.assertIs(saved["can_remote_heal"], False)
        self.assertIs(saved["can_remote_ammo"], False)
        self.assertEqual(saved["remaining_ammo"], 137)
        self.assertEqual(saved["total_projectiles_fired"], 37)
        self.assertEqual(saved["current_health"], 137)

    def test_no_assumed_chassis_limit_at_opening_or_reset(self):
        def check_omitted(rid):
            self.state.select_robot(rid)
            snapshot = self.state.get_state()
            self.assertNotIn("max_chassis_energy", snapshot["robotStaticStatus"])
            self.publisher._publish_robot_static_status(snapshot)
            self.assertFalse(self.decode("RobotStaticStatus").HasField("max_chassis_energy"))

        for rid in self.state.robot_ids:
            with self.subTest(robot=rid):
                check_omitted(rid)
                self.state.set_robot_static_status({"max_chassis_energy": rid})
        self.state.select_robot(103)
        self.state.set_round_config(total_rounds=3, current_round=2)
        self.assertEqual(self.state.get_robot_static_status()["max_chassis_energy"], 103)
        self.state.set_match_stage(5)
        self.state.start_match()
        for rid in self.state.robot_ids:
            check_omitted(rid)
        self.state.select_robot(103)
        self.state.set_robot_static_status({"max_chassis_energy": 0})
        self.state.reset_all()
        check_omitted(103)
        self.state.set_robot_static_status({"max_chassis_energy": 300})
        engine = MatchSimulationEngine(self.state, clock=lambda: 0.0)
        engine.control("start", mode="quick", features={"events": False})
        engine.tick(now=0.0)
        check_omitted(103)

    def test_buffer_limit_edits_preserve_power_chassis_and_dynamic_samples(self):
        self.check_energy_edits("max_buffer_energy", "最大缓冲能量", (19, 0, None, 4294967295, 60))

    def test_chassis_limit_edits_preserve_power_buffer_and_dynamic_samples(self):
        self.check_energy_edits("max_chassis_energy", "最大底盘能量", (300, 0, None, 4294967295, 91))

    def check_energy_edits(self, field, label, values):
        for rid in (3, 103):
            self.state.select_robot(rid)
            self.state.set_robot_static_status({"max_power": 75, "max_buffer_energy": 52, "max_chassis_energy": 137})
            self.state.set_robot_dynamic_status({"current_buffer_energy": 27})
            before = self.state.get_state()
            expected = dict(before["robotStaticStatus"])
            for value in values:
                with self.subTest(robot=rid, field=field, value=value):
                    self.state.set_robot_static_status({field: value})
                    if value is None:
                        del expected[field]
                    else:
                        expected[field] = value
                    self.state.select_robot(6)
                    self.assertNotIn(field, self.state.get_robot_static_status())
                    self.state.select_robot(rid)
                    self.state.set_robot_static_status({"max_power": 75})
                    snapshot = self.state.get_state()
                    self.assertEqual(snapshot["robotStaticStatus"], expected)
                    self.assertEqual(snapshot["robotDynamicStatus"], before["robotDynamicStatus"])
                    self.publisher._publish_robot_static_status(snapshot)
                    fields = self.decode("RobotStaticStatus").ListFields()
                    self.assertEqual({field.name: v for field, v in fields}, expected)
            for bad in (-1, 4294967296, 1.5, True, "", "1e2", "12.0", "abc", [], {}):
                with self.subTest(robot=rid, invalid=bad), self.assertRaisesRegex(ValueError, label):
                    self.state.set_robot_static_status({"max_power": 15, field: bad})
                self.assertEqual(self.state.get_robot_static_status(), expected)

    def test_opening_max_heat_by_role_and_resets(self):
        for rid in self.state.robot_ids:
            with self.subTest(robot=rid):
                self.state.select_robot(rid)
                expected = {3: 40, 4: 40, 5: 40, 7: 260}.get(rid % 100)
                rate = {3: 12, 4: 12, 5: 12, 7: 30}.get(rid % 100)
                snapshot = self.state.get_state()
                self.publisher._publish_robot_static_status(snapshot)
                message = self.decode("RobotStaticStatus")
                self.assertEqual(message.HasField("max_heat"), expected is not None)
                self.assertEqual(snapshot["robotStaticStatus"].get("max_heat"), expected)
                self.assertEqual(message.HasField("heat_cooldown_rate"), rate is not None)
                self.assertEqual(snapshot["robotStaticStatus"].get("heat_cooldown_rate"), rate)
                if expected is not None:
                    self.assertEqual(message.max_heat, expected)
                    self.assertEqual(message.heat_cooldown_rate, rate)
        self.state.select_robot(103)
        self.state.set_robot_static_status({"max_heat": 104, "heat_cooldown_rate": 12.375})
        self.state.set_robot_dynamic_status({"current_heat": 65.625})
        self.state.select_robot(3)
        self.assertEqual(self.state.get_robot_static_status()["max_heat"], 40)
        self.assertEqual(self.state.get_robot_static_status()["heat_cooldown_rate"], 12)
        self.state.select_robot(103)
        self.state.set_round_config(total_rounds=3, current_round=2)
        self.assertEqual(self.state.get_robot_static_status()["max_heat"], 104)
        self.assertEqual(self.state.get_robot_static_status()["heat_cooldown_rate"], 12.375)
        self.assertEqual(self.state.get_robot_dynamic_status()["current_heat"], 65.625)
        self.state.set_match_stage(5)
        self.state.start_match()
        self.assertEqual(self.state.get_robot_static_status()["max_heat"], 40)
        self.assertEqual(self.state.get_robot_static_status()["heat_cooldown_rate"], 12)
        self.assertEqual(self.state.get_robot_dynamic_status()["current_heat"], 0.0)
        self.state.set_robot_static_status({"max_heat": None, "heat_cooldown_rate": None})
        self.state.reset_all()
        self.assertEqual(self.state.get_robot_static_status()["max_heat"], 40)
        self.assertEqual(self.state.get_robot_static_status()["heat_cooldown_rate"], 12)
        self.state.set_robot_static_status({"max_heat": 0, "heat_cooldown_rate": 0})
        engine = MatchSimulationEngine(self.state, clock=lambda: 0.0)
        engine.control("start", mode="quick", features={"events": False})
        engine.tick(now=0.0)
        self.assertEqual(self.state.get_robot_static_status()["max_heat"], 40)
        self.assertEqual(self.state.get_robot_static_status()["heat_cooldown_rate"], 12)

    def test_cooldown_rate_preserves_float32_and_other_samples(self):
        for rid in (3, 103):
            self.state.select_robot(rid)
            self.state.set_robot_dynamic_status({"current_heat": 65.625})
            before = self.state.get_state()
            expected = dict(before["robotStaticStatus"])
            for value, saved in (("12.375", 12.375), ("0.1", 0.10000000149011612), (0, 0.0), (None, None),
                                 ("1e-45", 2.0 ** -149), ("3.4028234663852886e38", 3.4028234663852886e38)):
                with self.subTest(robot=rid, rate=value):
                    self.state.set_robot_static_status({"heat_cooldown_rate": value})
                    if saved is None:
                        del expected["heat_cooldown_rate"]
                    else:
                        expected["heat_cooldown_rate"] = saved
                    self.state.select_robot(1)
                    self.state.select_robot(rid)
                    self.state.set_robot_static_status({"max_heat": 40})
                    snapshot = self.state.get_state()
                    self.assertEqual(snapshot["robotStaticStatus"], expected)
                    self.assertEqual(snapshot["robotDynamicStatus"], before["robotDynamicStatus"])
                    self.assertEqual(snapshot["globalUnitStatus"]["robot_heat"], before["globalUnitStatus"]["robot_heat"])
                    self.publisher._publish_robot_static_status(snapshot)
                    fields = self.decode("RobotStaticStatus").ListFields()
                    self.assertEqual({field.name: v for field, v in fields}, expected)

    def test_invalid_cooldown_rejects_entire_static_edit(self):
        self.state.select_robot(3)
        before = self.state.get_robot_static_status()
        for value in (True, -1, "", " ", "1_2", "0x10", "nan", "Infinity", float("nan"), float("inf"),
                      -float("inf"), 1e50, "3.5e38", 1e-46, "1e-500", "1.2.3", [], {}):
            with self.subTest(value=value), self.assertRaisesRegex(ValueError, "每秒冷却"):
                self.state.set_robot_static_status({"heat_cooldown_rate": value, "max_heat": 555})
            self.assertEqual(self.state.get_robot_static_status(), before)

    def test_optional_max_heat_is_independent_of_dynamic_heat(self):
        for rid in (3, 103):
            self.state.select_robot(rid)
            self.state.set_robot_dynamic_status({"current_heat": 65.625})
            before = self.state.get_state()
            expected = dict(before["robotStaticStatus"])
            for value in (104, 0, None, 4294967295, 48):
                with self.subTest(robot=rid, limit=value):
                    self.state.set_robot_static_status({"max_heat": value})
                    if value is None:
                        del expected["max_heat"]
                    else:
                        expected["max_heat"] = value
                    snapshot = self.state.get_state()
                    self.assertEqual(snapshot["robotStaticStatus"], expected)
                    self.assertEqual(snapshot["robotDynamicStatus"], before["robotDynamicStatus"])
                    self.assertEqual(snapshot["globalUnitStatus"]["robot_heat"], before["globalUnitStatus"]["robot_heat"])
                    self.publisher._publish_robot_static_status(snapshot)
                    self.publisher._publish_robot_dynamic_status(snapshot)
                    fields = self.decode("RobotStaticStatus").ListFields()
                    self.assertEqual({key.name: v for key, v in fields}, expected)
                    self.assertEqual(self.decode("RobotDynamicStatus").current_heat, 65.625)
                    self.state.set_robot_static_status({"max_health": 200})
                    self.assertEqual(self.state.get_robot_static_status(), expected)
            for bad in (True, -1, 1.5, "", "1e3", 4294967296, "NaN"):
                with self.subTest(invalid=bad), self.assertRaises(ValueError):
                    self.state.set_robot_static_status({"max_health": 333, "max_heat": bad})
                self.assertEqual(self.state.get_robot_static_status(), expected)

    def test_selected_robot_core_and_switches_share_authority(self):
        self.state.select_robot(104)
        self.state.set_basic_robot_values(self.state.robot_ids.index(104), {"health": 321, "heat": 12.5, "bullets": -8})
        self.state.set_robot_dynamic_status({"remaining_ammo": 4294967295})
        self.state.set_robot_static_status({"max_health": 800, "max_heat": 300})
        self.state.select_robot(1)
        self.state.select_robot(104)
        snapshot = self.state.get_state()
        self.publisher._publish_robot_static_status(snapshot)
        self.publisher._publish_robot_dynamic_status(snapshot)
        static, dynamic = self.decode("RobotStaticStatus"), self.decode("RobotDynamicStatus")
        self.assertEqual((static.robot_id, static.max_health, static.max_heat), (104, 800, 300))
        self.assertTrue(static.HasField("robot_type"))
        self.assertEqual(static.robot_type, 4)
        self.assertEqual((dynamic.current_health, dynamic.current_heat, dynamic.remaining_ammo), (321, 12.5, 4294967295))
        self.assertEqual(dynamic.reserved, 0)
        # Distinct signed cumulative and unsigned remaining fields stay distinct.
        self.assertEqual(snapshot["globalUnitStatus"]["robot_bullets"][self.state.robot_ids.index(104)], -8)

    def test_p003_defaults_switches_and_actual_field_five_for_all_twelve_robots(self):
        expected = ((1, 1), (3, 3), (4, 4), (5, 5), (6, 6), (7, 7),
                    (101, 1), (103, 3), (104, 4), (105, 5), (106, 6), (107, 7))
        self.assertEqual(tuple(self.state.robot_ids), tuple(rid for rid, _ in expected))
        for rid, robot_type in expected:
            self.assertEqual(self.state.robot_static_by_id[rid]["robot_type"], robot_type)
            self.state.select_robot(rid)
            selected = self.state.get_robot_static_status()
            self.assertEqual((selected["robot_id"], selected["robot_type"]), (rid, robot_type))
            # The console's read-only type is included in its normal submission.
            self.state.set_robot_static_status({"robot_type": robot_type, "max_heat": 300 + robot_type})
            self.publisher._publish_robot_static_status(self.state.get_state())
            message = self.decode("RobotStaticStatus")
            self.assertTrue(message.HasField("robot_type"))
            self.assertEqual((message.robot_id, message.robot_type), (rid, robot_type))
            self.assertIn(bytes((0x28, robot_type)), self.payloads["RobotStaticStatus"])
        self.state.select_robot(1)
        before = self.state.get_robot_static_status()
        for bad in (None, "not-a-number", -1, 1.5, 4294967296, 0, 2, 7):
            with self.assertRaises(ValueError):
                self.state.set_robot_static_status({"robot_type": bad, "max_heat": 999})
            self.assertEqual(self.state.get_robot_static_status(), before)
        self.state.select_robot(101)
        self.assertEqual(self.state.get_robot_static_status()["robot_type"], 1)

    def test_signed_times_zero_presence_and_undefined_result(self):
        self.state.set_base_game_status({"current_stage": 4, "stage_countdown_sec": -2147483648,
                                         "stage_elapsed_sec": 2147483647, "is_paused": True})
        self.publisher._publish_game_status(self.state.get_state())
        message = self.decode("GameStatus")
        self.assertEqual((message.stage_countdown_sec, message.stage_elapsed_sec), (-2147483648, 2147483647))
        self.assertEqual(message.game_result, 255)
        with self.assertRaises(ValueError):
            self.state.set_base_game_status({"stage_countdown_sec": 2147483648})
        self.state.set_base_game_status({"current_stage": 5, "stage_countdown_sec": 0})
        self.publisher._publish_game_status(self.state.get_state())
        message = self.decode("GameStatus")
        self.assertTrue(message.HasField("stage_countdown_sec"))
        self.assertFalse(message.HasField("game_result"))

    def test_uint64_economy_survives_json_console_and_wire(self):
        maximum = "18446744073709551615"
        self.state.set_economy("red", 4294967295)
        self.state.set_logistics_protocol_state("red", total_economy_obtained=maximum)
        exported = self.state.get_state()["globalLogisticsStatus"]
        self.assertEqual(exported["red_total_economy_obtained"], maximum)
        self.publisher._publish_global_logistics_status(exported)
        self.assertEqual(self.decode("GlobalLogisticsStatus").total_economy_obtained, int(maximum))
        self.assertEqual(self.decode("GlobalLogisticsStatus").remaining_economy, 4294967295)
        with self.assertRaises(ValueError):
            self.state.set_logistics_protocol_state("red", total_economy_obtained="18446744073709551616")

    def test_basic_input_boundaries_do_not_use_legacy_hp_clamping(self):
        self.state.set_basic_robot_values(0, {"health": 4294967295, "bullets": -2147483648})
        exported = self.state.get_state()["globalUnitStatus"]
        self.assertEqual(exported["robot_health"][0], 4294967295)
        self.assertEqual(exported["robot_bullets"][0], -2147483648)
        for bad in ({"health": -1}, {"health": 1.5}, {"bullets": 2147483648}, {"heat": float("nan")}):
            with self.assertRaises(ValueError):
                self.state.set_basic_robot_values(0, bad)

    def test_status_and_logistics_validation_is_atomic_and_float32_bounded(self):
        before = self.state.get_state()
        for method, payload in (
            (self.state.set_robot_static_status, {"max_health": 777, "heat_cooldown_rate": 1e50}),
            (self.state.set_robot_static_status, {"level": 1.5}),
            (self.state.set_robot_static_status, {"max_health": 4294967296}),
            (self.state.set_robot_dynamic_status, {"current_health": 123, "current_heat": float("inf")}),
            (self.state.set_robot_dynamic_status, {"last_projectile_fire_rate": 1e50}),
            (self.state.set_robot_dynamic_status, {"remaining_ammo": -1}),
            (self.state.set_robot_dynamic_status, {"current_experience": 1.5}),
        ):
            with self.assertRaises(ValueError):
                method(payload)
            current = self.state.get_state()
            self.assertEqual(current["robotStaticStatus"], before["robotStaticStatus"])
            self.assertEqual(current["robotDynamicStatus"], before["robotDynamicStatus"])
        for bad in (1.5, -1, 4294967296):
            with self.assertRaises(ValueError):
                self.state.set_logistics_protocol_state("red", total_economy_obtained="123", tech_level=bad)
            with self.assertRaises(ValueError):
                self.state.set_logistics_protocol_state("red", encryption_level=bad)
        self.assertEqual(self.state.get_state()["globalLogisticsStatus"], before["globalLogisticsStatus"])
        # The largest finite float32 remains serializable after rejected values.
        maximum = 3.4028234663852886e38
        self.state.set_robot_dynamic_status({"current_heat": maximum})
        self.publisher._publish_robot_dynamic_status(self.state.get_state())
        self.assertEqual(self.decode("RobotDynamicStatus").current_heat, maximum)

    def test_dynamic_cadence_accounts_for_work_and_skips_missed_ticks(self):
        self.publisher.running = self.publisher.connected = True
        receipt = MQTTMessageInfo(1)
        receipt._set_as_published()
        self.publisher._round_status_receipt = self.publisher._static_identity_receipt = receipt
        self.publisher._published_round = self.state.get_state()["gameStatus"]["current_round"]
        self.publisher._last_game_status_ok = True
        # Four completions: 5 ms work, a late wakeup, a long stall, normal work.
        with (patch("simulator.server.mqtt_publisher.time.monotonic",
                    side_effect=[0.0, .005, .115, .450, .555]),
              patch.object(self.publisher._stop_event, "wait", side_effect=[False, False, False, True]) as wait,
              patch.object(self.publisher, "_publish_robot_dynamic_status") as publish):
            self.publisher._publish_loop_10hz()
        self.assertEqual(publish.call_count, 4)
        self.assertEqual(wait.call_count, 4)
        for call, delay in zip(wait.call_args_list, (.095, .085, .100, .095), strict=True):
            self.assertAlmostEqual(call.args[0], delay)

    def test_periodic_workers_publish_only_nine_migrated_topics(self):
        self.state.set_global_special_mechanism([3], [-1])
        self.state.set_robot_injury_stat(self.state.current_robot_id, total_damage=0)
        self.state.set_robot_respawn_status(self.state.current_robot_id, gold_cost_for_respawn=0)
        counts = Counter()
        def capture(topic, payload, qos=1):
            counts.update([topic])
            receipt = MQTTMessageInfo(1)
            receipt._set_as_published()
            return receipt
        self.publisher._publish = capture
        self.publisher.connect = lambda: setattr(self.publisher, "connected", True) or True
        self.publisher.disconnect = lambda: setattr(self.publisher, "connected", False)
        try:
            self.assertTrue(self.publisher.start())
            time.sleep(1.15)
        finally:
            self.publisher.stop()
        self.assertEqual(set(counts), {"GameStatus", "GlobalUnitStatus", "GlobalLogisticsStatus",
                                     "RobotStaticStatus", "RobotDynamicStatus", "RobotModuleStatus",
                                     "RobotInjuryStat", "RobotRespawnStatus", "GlobalSpecialMechanism"})
        self.assertTrue(5 <= counts["GameStatus"] <= 8, counts)
        self.assertTrue(9 <= counts["RobotDynamicStatus"] <= 15, counts)
        self.assertTrue(1 <= counts["GlobalUnitStatus"] <= 3, counts)
        self.assertTrue(1 <= counts["RobotModuleStatus"] <= 3, counts)
        self.assertFalse(any(worker.is_alive() for worker in self.publisher._workers))


class ConsoleEventChecks(unittest.IsolatedAsyncioTestCase):
    async def test_limit_edits_only_update_periodic_snapshots(self):
        from simulator.server.app import create_app
        from simulator.server.main import build_parser
        with contextlib.redirect_stdout(io.StringIO()), patch.object(MQTTPublisher, "start", return_value=False):
            application = create_app(build_parser().parse_args(["--current-robot-id", "3"]))
            async with application.fastapi_app.router.lifespan_context(application.fastapi_app):
                command = application.engineio_server.handlers["/"]["referee_command"]
                state = application.fastapi_app.state.simulator.state_manager
                with patch.object(MQTTPublisher, "_publish") as publish:
                    for number in (12.5, 25.25, 65.625):
                        result = await command("offline-test", {"command": "send_robot_dynamic_status",
                                                                 "current_heat": number})
                        self.assertTrue(result["ok"], result)
                    for joules in (0, None, 300, -1):
                        result = await command("offline-test", {"command": "send_robot_dynamic_status",
                                                                 "current_buffer_energy": joules})
                        self.assertEqual(result["ok"], joules != -1, result)
                        saved = state.get_robot_dynamic_status()
                        self.assertEqual(saved.get("current_buffer_energy"), 300 if joules == -1 else joules)
                        self.assertEqual(saved["current_heat"], 65.625)
                    for experience in (0, None, 550, -1):
                        result = await command("offline-test", {"command": "send_robot_dynamic_status",
                                                                 "current_experience": experience})
                        self.assertEqual(result["ok"], experience != -1, result)
                        saved = state.get_robot_dynamic_status()
                        self.assertEqual(saved.get("current_experience"), 550 if experience == -1 else experience)
                        self.assertEqual(saved["current_buffer_energy"], 300)
                    for limit in (0, None, 104):
                        result = await command("offline-test", {"command": "send_robot_static_status",
                                                                 "max_heat": limit})
                        self.assertTrue(result["ok"], result)
                        self.assertEqual(state.get_robot_static_status().get("max_heat"), limit)
                        self.assertEqual(state.get_robot_dynamic_status()["current_heat"], 65.625)
                    for rate in ("0", None, "12.375", "NaN"):
                        result = await command("offline-test", {"command": "send_robot_static_status",
                                                                 "heat_cooldown_rate": rate})
                        self.assertEqual(result["ok"], rate != "NaN", result)
                        saved = state.get_robot_static_status()
                        self.assertEqual(saved.get("heat_cooldown_rate"), {"0": 0, None: None}.get(rate, 12.375))
                        self.assertEqual(saved["max_heat"], 104)
                        self.assertEqual(state.get_robot_dynamic_status()["current_heat"], 65.625)
                    for watts in (0, None, 75, -1):
                        result = await command("offline-test", {"command": "send_robot_static_status",
                                                                 "max_power": watts})
                        self.assertEqual(result["ok"], watts != -1, result)
                        saved = state.get_robot_static_status()
                        self.assertEqual(saved.get("max_power"), 75 if watts == -1 else watts)
                        self.assertEqual((saved["max_heat"], saved["heat_cooldown_rate"]), (104, 12.375))
                    for joules in (0, None, 19, -1):
                        result = await command("offline-test", {"command": "send_robot_static_status",
                                                                "max_buffer_energy": joules})
                        self.assertEqual(result["ok"], joules != -1, result)
                        saved = state.get_robot_static_status()
                        self.assertEqual(saved.get("max_buffer_energy"), 19 if joules == -1 else joules)
                        self.assertEqual(saved["max_power"], 75)
                    for raw in (0, None, 300, -1):
                        result = await command("offline-test", {"command": "send_robot_static_status",
                                                                "max_chassis_energy": raw})
                        self.assertEqual(result["ok"], raw != -1, result)
                        saved = state.get_robot_static_status()
                        self.assertEqual(saved.get("max_chassis_energy"), 300 if raw == -1 else raw)
                        self.assertEqual((saved["max_power"], saved["max_buffer_energy"]), (75, 19))
                    publish.assert_not_called()

    async def test_basic_commands_and_invalid_input_ack(self):
        from simulator.server.app import create_app
        from simulator.server.main import build_parser
        with contextlib.redirect_stdout(io.StringIO()), patch.object(MQTTPublisher, "start", return_value=False):
            application = create_app(build_parser().parse_args([]))
            async with application.fastapi_app.router.lifespan_context(application.fastapi_app):
                command = application.engineio_server.handlers["/"]["referee_command"]
                with patch.object(application.engineio_server, "emit") as broadcast:
                    reply = await command("offline-test", {"command": "set_outpost_hp", "team": "blue",
                                                           "hp": 500, "expected_round": 1})
                    self.assertEqual(reply, {"ok": True, "destroyed": False})
                    broadcast.assert_awaited_once()
                    name, snapshot = broadcast.await_args.args
                    self.assertEqual((name, snapshot["globalUnitStatus"]["blue_outpost_health"]), ("update", 500))
                result = await command("offline-test", {"command": "set_basic_robot_values", "robot_index": 0,
                                                         "health": 321, "heat": 12.5, "bullets": -7})
                self.assertTrue(result["ok"], result)
                result = await command("offline-test", {"command": "set_base_game_status", "current_stage": 4,
                                                         "stage_countdown_sec": -1, "stage_elapsed_sec": 20,
                                                         "is_paused": True})
                self.assertTrue(result["ok"], result)
                result = await command("offline-test", {"command": "set_base_game_status", "stage_elapsed_sec": 2147483648})
                self.assertFalse(result["ok"])
                result = await command("offline-test", {"command": "send_robot_dynamic_status",
                                                         "current_health": 1, "current_heat": 1e50})
                self.assertFalse(result["ok"])
                result = await command("offline-test", {"command": "send_robot_static_status",
                                                         "robot_type": 1, "max_heat": 300})
                self.assertTrue(result["ok"], result)
                result = await command("offline-test", {"command": "send_robot_static_status",
                                                         "robot_type": 7, "max_heat": 999})
                self.assertFalse(result["ok"])
                snapshot = application.fastapi_app.state.simulator.state_manager.get_state()
                self.assertEqual(snapshot["robotDynamicStatus"]["current_health"], 321)
                self.assertEqual(snapshot["robotDynamicStatus"]["current_heat"], 12.5)
                self.assertEqual(snapshot["gameStatus"]["stage_countdown_sec"], -1)
                self.assertEqual(snapshot["robotStaticStatus"]["robot_type"], 1)
                self.assertEqual(snapshot["robotStaticStatus"]["max_heat"], 300)


if __name__ == "__main__":
    unittest.main(verbosity=2)
