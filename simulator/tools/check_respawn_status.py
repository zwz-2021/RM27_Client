"""Check the simulator's RM27 §2.2.9 console, state boundaries and 1 Hz publisher."""
import contextlib
import io
import time
import unittest
from unittest.mock import Mock, patch

from simulator.protocol import rm27_base_pb2 as pb
from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.state_manager import StateManager


class RespawnChecks(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.state = StateManager()
        self.publisher = MQTTPublisher(self.state)
        self.publisher.client = Mock()
        self.publisher.connected = True

    def test_independent_wire_examples(self):
        publish = self.publisher.client.publish
        self.publisher._publish_robot_respawn_status(self.state.get_state())
        publish.assert_not_called()
        examples = [
            ({"is_pending_respawn": True, "total_respawn_progress": 140, "current_respawn_progress": 140,
              "can_free_respawn": False, "gold_cost_for_respawn": 0, "can_pay_for_respawn": True},
             "08 01 10 8c 01 18 8c 01 20 00 28 00 30 01"),
            ({"is_pending_respawn": False, "total_respawn_progress": None, "current_respawn_progress": 0,
              "can_free_respawn": True, "gold_cost_for_respawn": 4294967295, "can_pay_for_respawn": False},
             "08 00 18 00 20 01 28 ff ff ff ff 0f 30 00"),
            ({}, ""),
        ]
        self.state.set_robot_static_status({"alive_state": 2})
        for fixture, expected in examples:
            self.state.set_robot_respawn_status(1, **fixture)
            state = self.state.get_state()
            self.assertEqual(state["robotStaticStatus"]["alive_state"], 2)
            self.publisher._publish_robot_respawn_status(state)
            publish.assert_called_with("RobotRespawnStatus", bytes.fromhex(expected), qos=1)

    def test_identity_life_and_round_boundaries(self):
        self.state.select_robot(3)
        self.state.set_robot_respawn_status(3, is_pending_respawn=True)
        generation = self.state.get_state()["injuryFormGeneration"]
        self.state.select_robot(103)
        self.assertNotIn(103, self.state.get_state()["robotRespawnStatuses"])
        with self.assertRaises(ValueError):
            self.state.set_robot_respawn_status(3, gold_cost_for_respawn=1)
        self.state.set_robot_respawn_status(103, can_pay_for_respawn=False)
        self.state.select_robot(3)
        with self.assertRaises(ValueError):
            self.state.set_robot_respawn_status(3, expected_generation=generation)
        self.state.set_robot_static_status({"alive_state": 2})
        self.state.set_robot_static_status({"alive_state": 0})
        self.assertEqual(self.state.get_state()["robotRespawnStatuses"][3], {"is_pending_respawn": True})
        self.state.set_robot_static_status({"alive_state": 1})
        self.assertEqual(self.state.get_state()["robotRespawnStatuses"], {103: {"can_pay_for_respawn": False}})
        self.state.set_round_config(current_round=2)
        self.assertEqual(self.state.get_state()["robotRespawnStatuses"], {})

    def test_periodic_snapshot_pause_and_resume(self):
        packets = []
        def capture(topic, data, qos):
            packets.append((topic, data, qos, time.monotonic()))
            return Mock(rc=0)
        self.publisher.client.publish.side_effect = capture
        self.publisher.connect = lambda: True
        self.publisher.disconnect = lambda: None

        def respawn_packets():
            return [p for p in packets if p[0] == "RobotRespawnStatus"]

        def wait_for(predicate):
            deadline = time.monotonic() + 4
            while not predicate():
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.02)

        self.state.select_robot(3)
        self.state.set_robot_respawn_status(3, gold_cost_for_respawn=3)
        try:
            self.assertTrue(self.publisher.start())
            wait_for(lambda: len(respawn_packets()) >= 2)
            first, second = respawn_packets()[:2]
            self.assertEqual(first[1:3], (bytes.fromhex("28 03"), 1))
            self.assertEqual(second[1:3], first[1:3])
            self.assertTrue(.98 <= second[3] - first[3] < 2.6)
            self.state.set_robot_respawn_publishing(False)
            self.state.select_robot(103)
            self.state.set_round_config(current_round=2)
            self.state.set_robot_respawn_status(103, gold_cost_for_respawn=103)
            count = len(respawn_packets())
            wait_for(lambda: any(p[0] == "RobotStaticStatus"
                                 and pb.RobotStaticStatus.FromString(p[1]).robot_id == 103 for p in packets))
            self.assertEqual(len(respawn_packets()), count)
            self.state.set_robot_respawn_publishing(True)
            wait_for(lambda: len(respawn_packets()) > count)
            current_round = current_id = None
            for topic, data, qos, _ in packets.copy():
                if topic == "GameStatus":
                    current_round = pb.GameStatus.FromString(data).current_round
                elif topic == "RobotStaticStatus":
                    current_id = pb.RobotStaticStatus.FromString(data).robot_id
                elif topic == "RobotRespawnStatus":
                    self.assertIn((current_round, current_id), ((1, 3), (2, 103)))
                    self.assertEqual((data, qos), (bytes((0x28, current_id)), 1))
        finally:
            self.publisher.stop()
        self.assertFalse(any(worker.is_alive() for worker in self.publisher._workers))


class ConsoleChecks(unittest.IsolatedAsyncioTestCase):
    async def test_validation_and_ack(self):
        from simulator.server.app import create_app
        from simulator.server.main import build_parser
        with contextlib.redirect_stdout(io.StringIO()), patch.object(MQTTPublisher, "start", return_value=False):
            app = create_app(build_parser().parse_args([]))
            async with app.fastapi_app.router.lifespan_context(app.fastapi_app):
                command = app.engineio_server.handlers["/"]["referee_command"]
                for fields, valid in (({"is_pending_respawn": False, "gold_cost_for_respawn": 0}, True),
                                      ({}, True), ({"gold_cost_for_respawn": -1}, False),
                                      ({"gold_cost_for_respawn": 2**32}, False), ({"can_free_respawn": 1}, False),
                                      ({"gold_cost_for_respawn": False}, False), ({"can_pay_for_respawn": "false"}, False),
                                      ({"remaining_seconds": 5}, False), ({"expected_generation": 10}, False)):
                    reply = await command("test", {"command": "set_robot_respawn_status", "robot_id": 1, **fields})
                    self.assertEqual(reply["ok"], valid, (fields, reply))
                    if not valid:
                        self.assertTrue(reply["error"])
                for value in (True, False, 1):
                    reply = await command("test", {"command": "set_robot_respawn_publishing", "enabled": value})
                    self.assertEqual(reply["ok"], isinstance(value, bool))


if __name__ == "__main__":
    unittest.main(verbosity=2)
