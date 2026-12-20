"""AT-048/062. Follow the isolated referee scenario with real MQTT subscribers."""

import asyncio
from contextlib import contextmanager
from queue import Empty, Queue
from time import monotonic
import unittest

import paho.mqtt.client as mqtt
import requests
import socketio

from simulator.protocol.rm27_base_pb2 import GameStatus, RobotStaticStatus
from simulator.tools.smoke_test import run_smoke


TOPIC = "RuneStatusSync"
# §2.2.27. Explicit zero measurements, no team, clock or local opportunity fields.
IDLE = bytes.fromhex("08 01 10 00 1d 00 00 00 00")
STARTED = bytes.fromhex("08 02 10 00 1d 00 00 00 00")
MANUAL = bytes.fromhex("08 02 10 04 1d 00 00 e8 40")


class RuneSubscriberTest(unittest.TestCase):
    def test_scenario_on_wire(self):
        asyncio.run(run_smoke(exercise=self.exercise))

    @contextmanager
    def subscribe(self, name, *topics):
        target = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=name, reconnect_on_failure=False)
        grants, inbox = Queue(), Queue()

        def connected(client, userdata, flags, code, properties):
            if code == 0:
                client.subscribe([(topic, 1) for topic in topics])

        def subscribed(client, userdata, mid, codes, properties):
            grants.put([code.value for code in codes])

        def received(client, userdata, message):
            inbox.put((monotonic(), message))

        target.on_connect, target.on_subscribe, target.on_message = connected, subscribed, received
        try:
            target.connect(self.host, self.port, keepalive=10)
            target.loop_start()
            self.assertEqual(grants.get(timeout=5), [1] * len(topics), name)
            yield inbox
        finally:
            target.disconnect()
            target.loop_stop()

    def command(self, name, **fields):
        reply = self.console.call("referee_command", dict(command=name, **fields), timeout=5)
        self.assertIs(reply["ok"], True, (name, fields, reply))

    def scenario(self, action, **fields):
        response = self.http.get(self.url + "/api/state", timeout=3)
        response.raise_for_status()
        current = response.json()
        self.command("rune_scenario", action=action, expected_round=current["gameStatus"]["current_round"],
                     expected_generation=current["runeScenario"]["generation"], **fields)

    def seek(self, elapsed):
        self.command("set_base_game_status", stage_elapsed_sec=elapsed, is_paused=True)

    def check(self, robot, expected, elapsed=None, round_id=1):
        """Consume every packet in order. A silent interval still needs live identity and clock ticks."""
        deadline = monotonic() + 5
        ticks = []
        game = None
        while True:
            try:
                now, message = self.inbox.get(timeout=max(0, deadline - monotonic()))
            except Empty:
                self.fail(f"Timed out at robot={robot}, round={round_id}, elapsed={elapsed}, ticks={ticks}")
            self.assertFalse(message.retain, message.topic)
            self.assertIn(message.qos, (0, 1))
            self.assertNotEqual(message.topic, "Event", f"Unexpected activation event {message.payload.hex()}")
            if message.topic == "GameStatus":
                game = GameStatus.FromString(message.payload)
                # Wait past two complete 1 Hz identity ticks before declaring silence.
                if expected is None and len(ticks) >= 2 and now - ticks[-1] >= .2:
                    self.last_report = None
                    self.silent += 1
                    break
            elif message.topic == "RobotStaticStatus":
                self.assertEqual(RobotStaticStatus.FromString(message.payload).robot_id, robot)
                ticks.append(now)
            else:
                self.assertEqual(message.topic, TOPIC)
                self.assertEqual(message.payload, expected, (robot, elapsed, message.payload.hex()))
                self.assertEqual(len(ticks), 1, "Missing or duplicate reading in a static identity cycle")
                if self.last_report is not None:
                    gap = now - self.last_report
                    self.assertTrue(.8 <= gap <= 1.2, f"Expected 1 Hz, got {gap:.3f}s")
                    self.gaps.append(round(gap, 4))
                self.last_report = now
                self.reports += 1
                break
        self.assertIsNotNone(game)
        self.assertEqual(game.current_round, round_id)
        if elapsed is not None:
            self.assertEqual((game.current_stage, game.stage_elapsed_sec, game.is_paused), (4, elapsed, True))
        print(f"robot={robot} round={round_id} elapsed={elapsed} {TOPIC}={expected.hex() if expected else 'silent'}",
              flush=True)

    def exercise(self, url, host, port, _videos):
        self.url, self.host, self.port = url, host, port
        self.last_report, self.gaps = None, []
        self.reports = self.silent = 0
        with requests.Session() as self.http:
            self.http.trust_env = False
            self.console = socketio.Client(reconnection=False, http_session=self.http, request_timeout=3)
            try:
                self.console.connect(url, transports=["websocket"], wait_timeout=5)
                with self.subscribe("observer", TOPIC, "GameStatus", "RobotStaticStatus", "Event") as self.inbox:
                    self.play()
            finally:
                self.console.disconnect()
        print(f"Observed {self.reports} reports, {self.silent} silent intervals, no events, gaps={self.gaps}")

    def play(self):
        self.check(1, None)
        self.command("activate_rune", team="blue", rune_type=2, expected_round=1)
        self.command("set_rune_metrics", team="blue", activated_arms=4, average_rings="7.25", expected_round=1)
        self.command("set_current_robot", robot_id=103)
        self.check(103, MANUAL)
        self.scenario("begin")
        self.seek(90)
        self.check(103, IDLE, 90)
        self.scenario("start", team="red", rune_type=1)
        self.check(103, IDLE, 90)
        self.command("set_current_robot", robot_id=3)
        self.check(3, STARTED, 90)

        # Leave the first subscriber online across the second subscriber's reconnect.
        for elapsed, sample in ((109, STARTED), (110, IDLE)):
            self.seek(elapsed)
            with self.subscribe("rejoining", TOPIC) as inbox:
                self.check(3, sample, elapsed)
                _, first = inbox.get(timeout=3)
                self.assertFalse(first.retain)
                self.assertIn(first.qos, (0, 1))
                self.assertEqual(first.payload, sample)

        self.seek(160)
        self.scenario("start", team="blue", rune_type=1)
        self.command("set_current_robot", robot_id=107)
        for fields in ({"robot_id": 3.9}, {"robot_id": 103.9}, {"robot_id": "3"}, {"robot_id": True},
                       {"robot_id": 999}, {"robot_id": None}, {}):
            reply = self.console.call("referee_command", dict(command="set_current_robot", **fields), timeout=5)
            selected = self.http.get(self.url + "/api/state", timeout=3).json()["currentRobotId"]
            self.assertEqual(selected, 107, (fields, reply))
            self.assertIs(reply["ok"], False, (fields, reply))
            self.assertTrue(reply.get("error"), reply)
        self.check(107, None, 160)
        self.command("set_current_robot", robot_id=104)
        self.check(104, STARTED, 160)
        self.command("set_current_robot", robot_id=105)
        self.check(105, STARTED, 160)
        self.seek(180)
        self.check(105, None, 180)  # Blue's deadline coincides with the phase change.
        self.command("set_current_robot", robot_id=4)
        self.check(4, IDLE, 180)
        self.scenario("start", team="red", rune_type=2)
        self.check(4, STARTED, 180)
        self.command("set_current_robot", robot_id=104)
        self.check(104, None, 180)
        self.seek(199)
        self.command("set_current_robot", robot_id=5)
        self.check(5, STARTED, 199)
        self.seek(200)
        self.check(5, IDLE, 200)
        self.seek(199)
        self.check(5, None, 199)
        self.command("set_current_robot", robot_id=103)
        self.check(103, None, 199)
        self.scenario("end")
        self.check(103, MANUAL, 199)
        self.command("set_round_config", current_round=2, total_rounds=3)
        self.check(103, IDLE, round_id=2)

        self.command("set_base_game_status", current_stage=0, is_paused=True)
        self.scenario("begin")
        self.seek(90)
        self.scenario("start", team="blue", rune_type=1)
        self.check(103, STARTED, 90, round_id=2)
        self.command("set_round_config", current_round=3)
        self.check(103, IDLE, round_id=3)
        self.command("set_current_robot", robot_id=7)
        self.check(7, None, round_id=3)


if __name__ == "__main__":
    unittest.main()
