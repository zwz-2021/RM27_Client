"""Exercise the RM27 §2.2.6 simulator console and its periodic publisher."""
import contextlib
import io
import time
import unittest
from unittest.mock import Mock, patch

from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.state_manager import StateManager


class MechanismChecks(unittest.TestCase):
    def setUp(self):
        self.enterContext(contextlib.redirect_stdout(io.StringIO()))
        self.state = StateManager()
        self.publisher = MQTTPublisher(self.state)
        self.publisher.client = Mock()
        self.publisher.connected = True

    def test_wire_examples_and_empty_replacement(self):
        publish = self.publisher.client.publish
        self.publisher._publish_global_special_mechanism(self.state.get_state())
        publish.assert_not_called()
        examples = [
            ([4, 3, 4], [-2, 0, 8], "0a 03 04 03 04 12 0c fe ff ff ff ff ff ff ff ff 01 00 08"),
            ([4294967295, 0], [-2147483648, 2147483647],
             "0a 06 ff ff ff ff 0f 00 12 0f 80 80 80 80 f8 ff ff ff ff 01 ff ff ff ff 07"),
            ([], [], ""),
        ]
        for ids, times, expected in examples:
            self.state.set_global_special_mechanism(ids, times)
            self.publisher._publish_global_special_mechanism(self.state.get_state())
            publish.assert_called_with("GlobalSpecialMechanism", bytes.fromhex(expected), qos=1)

    def test_team_and_round_boundaries(self):
        def sample():
            return self.state.get_state()["globalSpecialMechanism"]

        generation = self.state.get_state()["mechanismFormGeneration"]
        self.state.set_global_special_mechanism([1, 3], [15, -7], generation)
        self.state.select_robot(3)
        self.state.set_robot_static_status({"alive_state": 2})
        self.state.set_robot_static_status({"alive_state": 1})
        self.assertEqual(sample()["mechanism_time_sec"], [15, -7])
        self.assertEqual(self.state.get_state()["mechanismFormGeneration"], generation)
        self.state.select_robot(103)
        self.assertIsNone(sample())
        with self.assertRaisesRegex(ValueError, "阵营或局次"):
            self.state.set_global_special_mechanism([1], [0], generation)
        self.state.set_global_special_mechanism([4], [2])
        self.state.select_robot(4)
        self.assertEqual(sample(), {"mechanism_id": [1, 3], "mechanism_time_sec": [15, -7]})
        self.state.set_round_config(current_round=2)
        self.assertIsNone(sample())
        self.state.select_robot(104)
        self.assertIsNone(sample())
        self.state.set_global_special_mechanism([], [])
        self.state.reset_all()
        self.assertIsNone(sample())

    def test_periodic_worker_and_isolated_pause(self):
        packets = []
        def capture(topic, data, qos):
            packets.append((topic, data, qos, time.monotonic()))
            return Mock(rc=0)
        self.publisher.client.publish.side_effect = capture
        self.publisher.connect = lambda: True
        self.publisher.disconnect = lambda: None

        def on_topic(topic):
            return [p for p in packets if p[0] == topic]

        def wait_for(predicate):
            deadline = time.monotonic() + 5
            while not predicate():
                self.assertLess(time.monotonic(), deadline)
                time.sleep(.02)

        self.state.set_global_special_mechanism([3], [-1])
        try:
            self.state.start()
            self.assertTrue(self.publisher.start())
            wait_for(lambda: len(on_topic("GlobalSpecialMechanism")) >= 2)
            first, second = on_topic("GlobalSpecialMechanism")[:2]
            self.assertEqual(first[1:3], (bytes.fromhex("0a 01 03 12 0a ff ff ff ff ff ff ff ff ff 01"), 1))
            self.assertEqual(first[1:3], second[1:3])
            self.assertTrue(.98 <= second[3] - first[3] < 2.6)
            self.state.set_global_special_mechanism_publishing(False)
            self.state.set_global_special_mechanism([], [])
            count = len(on_topic("GlobalSpecialMechanism"))
            periodic = len(on_topic("GlobalUnitStatus"))
            wait_for(lambda: len(on_topic("GlobalUnitStatus")) >= periodic + 2)
            self.assertEqual(len(on_topic("GlobalSpecialMechanism")), count)
            self.state.set_global_special_mechanism_publishing(True)
            wait_for(lambda: len(on_topic("GlobalSpecialMechanism")) > count)
            self.assertEqual(on_topic("GlobalSpecialMechanism")[-1][1:3], (b"", 1))
        finally:
            self.publisher.stop()
            self.state.stop()
        self.assertFalse(any(worker.is_alive() for worker in self.publisher._workers))


class ConsoleChecks(unittest.IsolatedAsyncioTestCase):
    async def test_console_rejects_bad_arrays_atomically(self):
        from simulator.server.app import create_app
        from simulator.server.main import build_parser
        with contextlib.redirect_stdout(io.StringIO()), patch.object(MQTTPublisher, "start", return_value=False):
            app = create_app(build_parser().parse_args([]))
            async with app.fastapi_app.router.lifespan_context(app.fastapi_app):
                command = app.engineio_server.handlers["/"]["referee_command"]
                state = next(route.endpoint for route in app.fastapi_app.routes if route.path == "/api/state")
                valid = {"mechanism_id": [1, 3], "mechanism_time_sec": [0, -8]}
                save = {"command": "set_global_special_mechanism"}
                self.assertTrue((await command("test", {**save, **valid}))["ok"])
                bad = [
                    {"ally_fortress_sec": 20}, {"mechanism_id": [], "mechanism_time_sec": [1]},
                    {**valid, "mechanism_id": [True, 1]}, {**valid, "mechanism_id": [1, 2**32]},
                    {**valid, "mechanism_id": [-1, 1]}, {**valid, "mechanism_time_sec": [0, False]},
                    {**valid, "mechanism_time_sec": [0, 2**31]}, {**valid, "mechanism_time_sec": [-2**31 - 1, 0]},
                    {**valid, "mechanism_time_sec": "0,-8"}, {**valid, "mechanism_time_sec": [0, 0.1]},
                    {**valid, "expected_generation": 999},
                ]
                for fields in bad:
                    reply = await command("test", {**save, **fields})
                    self.assertFalse(reply["ok"], fields)
                    self.assertTrue(reply["error"])
                    self.assertEqual((await state())["globalSpecialMechanism"], valid)
                toggle = {"command": "set_global_special_mechanism_publishing", "enabled": False}
                self.assertFalse((await command("test", {**toggle, "enabled": 0}))["ok"])
                self.assertFalse((await command("test", {**toggle, "expected_generation": 999}))["ok"])
                self.assertTrue((await state())["globalSpecialMechanismPublishing"])
                self.assertTrue((await command("test", toggle))["ok"])
                self.assertFalse((await state())["globalSpecialMechanismPublishing"])


if __name__ == "__main__":
    unittest.main(verbosity=2)
