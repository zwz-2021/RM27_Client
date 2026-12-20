"""AT-048/062. Exercise the isolated scenario over real HTTP and Socket.IO."""

import asyncio
from contextlib import contextmanager
from queue import Queue
from time import monotonic
import unittest

import requests
import socketio

from simulator.tools.smoke_test import run_smoke


def readings(state):
    game = state["gameStatus"]
    clock = tuple(game[k] for k in ("current_round", "current_stage", "stage_elapsed_sec", "is_paused"))
    return clock, state["runeScenario"], state["refereeInfoByTeam"]


class RuneConsoleTest(unittest.TestCase):
    def test_isolated_console(self):
        asyncio.run(run_smoke(exercise=self.exercise))

    @contextmanager
    def connect(self):
        self.updates = Queue()
        with requests.Session() as session:
            session.trust_env = False
            self.client = socketio.Client(reconnection=False, http_session=session, request_timeout=3)
            self.client.on("update", self.updates.put)
            try:
                self.client.connect(self.url, transports=["websocket"], wait_timeout=5)
                yield
            finally:
                self.client.disconnect()

    def state(self):
        reply = self.http.get(self.url + "/api/state", timeout=3)
        reply.raise_for_status()
        return readings(reply.json())

    def send(self, packet, ok=True):
        if not ok:
            before = self.state()
        reply = self.client.call("referee_command", packet, timeout=5)
        self.assertIs(reply["ok"], ok, (packet, reply))
        if not ok:
            self.assertIsInstance(reply["error"], str)
            self.assertTrue(reply["error"].strip(), packet)
            self.assertEqual(self.state(), before, packet)

    def check(self, second, kind, red, blue):
        snapshot = self.state()
        clock, scene, teams = snapshot
        self.assertEqual(clock, (1, 4, second, True))
        self.assertIs(scene["active"], True)
        self.assertEqual(scene["rune_type"], kind)
        for team, expected in (("red", red), ("blue", blue)):
            self.assertEqual((teams[team]["rune_status"], scene["remaining"][team]), expected)
        # Skip in-flight updates from the preceding actions, never from another connection.
        deadline = monotonic() + 4
        while readings(self.updates.get(timeout=max(0, deadline - monotonic()))) != snapshot:
            self.assertLess(monotonic(), deadline, "HTTP and Socket.IO readings diverged")

    def exercise(self, url, *_):
        self.url = url
        self.http = self.enterContext(requests.Session())
        self.http.trust_env = False

        def context():
            clock, scene, _ = self.state()
            return dict(command="rune_scenario", expected_round=clock[0], expected_generation=scene["generation"])

        def seek(second):
            self.send(dict(command="set_base_game_status", stage_elapsed_sec=second, is_paused=True))

        manual = dict(command="activate_rune", team="blue", rune_type=2, expected_round=1)
        with self.connect():
            self.send(manual)
            old = context()
            begin = dict(old, action="begin")
            self.send(dict(begin, team="red"), False)
            self.send(begin)
            seek(90)
            self.check(90, 1, (1, 2), (1, 2))
            current = context()
            self.assertNotEqual(current, old)
            clock_edit = dict(current, command="set_base_game_status", stage_elapsed_sec=10)
            self.send(dict(clock_edit, expected_generation=old["expected_generation"]), False)
            self.send(dict(clock_edit, expected_round=2), False)
            red = dict(current, action="start", team="red", rune_type=1)
            blue = dict(red, team="blue")
            self.send(None, False)
            self.send(({"command": "rune_scenario"}, "extra"), False)
            for field in red:
                self.send({k: v for k, v in red.items() if k != field}, False)
            for name in (None, True, " ", "rune_scenarios"):
                self.send(dict(red, command=name), False)
            for invalid in ({"team": "RED"}, {"rune_type": True}, {"rune_type": "1"}, {"rune_type": 2},
                            {"action": "finish"}, {"expected_round": True}, {"expected_round": 2},
                            {"unexpected": 0}, old):
                self.send(red | invalid, False)
            self.send(red)
            self.send(manual, False)
            self.send(red, False)
            seek(109)
            self.send(blue)
            self.check(109, 1, (2, 1), (2, 1))
            paused = self.state()

        with self.connect():
            self.assertEqual(readings(self.updates.get(timeout=4)), paused)
            self.assertEqual(self.state(), paused)
            seek(110)
            self.check(110, 1, (1, 1), (2, 1))
            self.send(red)
            seek(130)
            self.check(130, 1, (1, 0), (1, 1))
            self.send(red, False)
            seek(255)
            self.send(dict(blue, rune_type=2))
            self.check(255, 2, (1, 2), (2, 1))
            seek(275)
            self.check(275, 2, (1, 2), (1, 1))
            self.send(dict(current, action="end"))
            clock, scene, teams = self.state()
            self.assertFalse(scene["active"])
            self.assertEqual(clock, (1, 4, 275, True))
            self.assertEqual(teams["blue"]["rune_status"], 2)
            self.send(clock_edit, False)
            # Another browser may already have opened and closed the scenario
            # in the same round while a manual edit was still in flight.
            for command in ("set_rune_metrics", "reset_activate_rune", "activate_rune", "finish_activate_rune"):
                for stale in (old["expected_generation"], current["expected_generation"], "", None, True):
                    self.send(dict(manual, command=command, expected_generation=stale,
                                   activated_arms=6, average_rings="7.25"), False)
            self.send(dict(manual, command="reset_activate_rune", expected_generation=scene["generation"]))
            self.assertEqual(self.state()[2]["blue"]["rune_status"], 1)
            self.send(dict(command="reset_all"))
            self.send(dict(context(), action="begin"))
            self.send(dict(command="set_round_config", total_rounds=3, current_round=2))
            clock, scene, _ = self.state()
            self.assertEqual(clock[0], 2)
            self.assertFalse(scene["active"])
            self.send(dict(command="set_base_game_status", current_stage=0, is_paused=True))
            self.send(dict(context(), action="begin"))
            seek(90)
            self.send(red, False)
            self.send(dict(red, expected_round=2), False)
            self.send(dict(red, expected_generation=context()["expected_generation"]), False)
            self.send(red | context())
            self.assertEqual(self.state()[1]["remaining"], {"red": 1, "blue": 2})


if __name__ == "__main__":
    unittest.main()
