"""Simulator fixtures and actual 1 Hz publication for protocol §2.2.8."""
import contextlib
import io
import time
import unittest
from unittest.mock import Mock, patch

from simulator.protocol import rm27_base_pb2 as pb
from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.state_manager import StateManager


class InjuryChecks(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.state = StateManager()
        self.publisher = MQTTPublisher(self.state)
        self.wire = []
        self.publisher.client = Mock()
        def capture(topic, payload, qos):
            self.wire.append((topic, payload, qos, time.monotonic()))
            return Mock(rc=0)
        self.publisher.client.publish.side_effect = capture
        self.publisher.connected = True

    def samples(self):
        return [p for p in self.wire if p[0] == "RobotInjuryStat"]

    def test_bytes_omissions_replacement_and_explicit_empty(self):
        def publish():
            self.publisher._publish_robot_injury_stat(self.state.get_state())
        publish()
        self.assertEqual(self.samples(), [])
        self.state.set_robot_injury_stat(1, total_damage=91, collision_damage=2,
            small_projectile_damage=3, large_projectile_damage=4, dart_splash_damage=5,
            module_offline_damage=6, offline_damage=7, penalty_damage=8, server_kill_damage=9,
            killer_id=0)
        publish()
        self.assertEqual(self.samples()[-1][1:3],
                         (bytes.fromhex("08 5b 10 02 18 03 20 04 28 05 30 06 38 07 40 08 48 09 50 00"), 1))
        self.state.set_robot_injury_stat(1, small_projectile_damage=4294967295, killer_id=None)
        publish()
        self.assertEqual(self.samples()[-1][1], bytes.fromhex("18 ff ff ff ff 0f"))
        self.state.set_robot_injury_stat(1)
        publish()
        self.assertEqual(self.samples()[-1][1], b"")

    def test_validation_and_identity_life_round_boundaries(self):
        self.state.select_robot(3)
        self.state.set_robot_injury_stat(3, killer_id=0)
        self.state.select_robot(103)
        self.assertIsNone(self.state.get_robot_injury_stat(103))
        self.state.set_robot_injury_stat(103, total_damage=14)
        self.state.select_robot(3)
        gen = self.state.get_state()["injuryFormGeneration"]
        for key, value in (("killer_id", -1), ("total_damage", 2**32), ("collision_damage", 1.2),
                           ("total_damage", True), ("extra", 2), ("robot_type", 3)):
            with self.assertRaises(ValueError):
                self.state.set_robot_injury_stat(3, **{key: value})
        for wrong_id in (0, 2, 103):
            with self.assertRaises(ValueError):
                self.state.set_robot_injury_stat(wrong_id, total_damage=123)
        self.assertEqual(self.state.get_robot_injury_stat(3), {"killer_id": 0})
        self.state.set_robot_static_status({"alive_state": 2})
        self.state.set_robot_static_status({"alive_state": 0})
        self.assertEqual(self.state.get_robot_injury_stat(3), {"killer_id": 0})
        self.state.set_robot_static_status({"alive_state": 1})
        self.assertIsNone(self.state.get_robot_injury_stat(3))
        with self.assertRaises(ValueError):
            self.state.set_robot_injury_stat(3, expected_generation=gen, total_damage=100)
        self.assertEqual(self.state.get_robot_injury_stat(103), {"total_damage": 14})
        self.state.set_robot_injury_stat(3, total_damage=1)
        self.state.set_round_config(current_round=1)
        self.assertEqual(self.state.get_robot_injury_stat(3), {"total_damage": 1})
        self.state.set_round_config(current_round=2)
        self.assertEqual(self.state.get_state()["robotInjuryStats"], {})

    def test_periodic_identity_round_frequency_pause_and_stop(self):
        def wait_for(predicate):
            deadline = time.monotonic() + 4.0
            while not predicate():
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.02)

        self.state.set_robot_injury_stat(1, total_damage=1)
        self.publisher.connect = lambda: True
        self.publisher.disconnect = lambda: None
        try:
            self.assertTrue(self.publisher.start())
            wait_for(lambda: len(self.samples()) >= 2)
            self.state.select_robot(103)
            self.state.set_round_config(current_round=2)
            self.state.set_robot_injury_stat(103, total_damage=103)
            wait_for(lambda: self.samples()[-1][1] == bytes.fromhex("08 67"))
            latest_round = latest_id = None
            for topic, payload, _, _ in self.wire.copy():
                if topic == "GameStatus":
                    latest_round = pb.GameStatus.FromString(payload).current_round
                elif topic == "RobotStaticStatus":
                    latest_id = pb.RobotStaticStatus.FromString(payload).robot_id
                elif topic == "RobotInjuryStat":
                    expected = (1, 1) if payload == bytes.fromhex("08 01") else (2, 103)
                    self.assertEqual((latest_round, latest_id), expected)
            self.assertTrue(all(.98 <= b[3] - a[3] < 2.6 for a, b in zip(self.samples(), self.samples()[1:])))
            self.state.set_robot_injury_publishing(False)
            time.sleep(.15)
            count = len(self.samples())
            total = len(self.wire)
            time.sleep(1.05)
            self.assertEqual(len(self.samples()), count)
            self.assertGreater(len(self.wire), total)
            self.state.set_robot_injury_publishing(True)
            wait_for(lambda: len(self.samples()) > count)
        finally:
            self.publisher.stop()
        self.assertFalse(any(worker.is_alive() for worker in self.publisher._workers))


class ConsoleChecks(unittest.IsolatedAsyncioTestCase):
    async def test_save_ack_errors_and_pause(self):
        from simulator.server.app import create_app
        from simulator.server.main import build_parser
        with contextlib.redirect_stdout(io.StringIO()), patch.object(MQTTPublisher, "start", return_value=False):
            application = create_app(build_parser().parse_args([]))
            async with application.fastapi_app.router.lifespan_context(application.fastapi_app):
                command = application.engineio_server.handlers["/"]["referee_command"]
                for valid in ({"killer_id": 0}, {"total_damage": 3}, {}):
                    reply = await command("test", {"command": "set_robot_injury_stat", "robot_id": 1, **valid})
                    self.assertTrue(reply["ok"], reply)
                for invalid in ({"robot_id": 3}, {"total_damage": -1}, {"extra": 3}, {"expected_generation": 100}):
                    reply = await command("test", {"command": "set_robot_injury_stat", "robot_id": 1, **invalid})
                    self.assertFalse(reply["ok"], reply)
                    self.assertTrue(reply["error"])
                for enabled in (True, False, "no"):
                    reply = await command("test", {"command": "set_robot_injury_publishing", "enabled": enabled})
                    self.assertEqual(reply["ok"], isinstance(enabled, bool))


if __name__ == "__main__":
    unittest.main(verbosity=2)
