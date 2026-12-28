"""AT-029/062/063. Check per-seat fixtures through real HTTP and Socket.IO clients."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from queue import Queue
from threading import Barrier
from time import monotonic
import unittest

import requests
import socketio

from simulator.tools.smoke_test import run_smoke


# Explicitly distinct fixture values. An empty object must survive both JSON paths.
SAMPLES = {
    3: {},
    4: {"shooter": 0},
    5: {"chassis": 4294967295},
    103: {"sentry_control": 0},
    104: {"shooter": 1, "chassis": 2, "sentry_control": 0},
    105: {"shooter": 4294967295, "chassis": 0, "sentry_control": 4294967295},
}


def edit(view, sample):
    return dict(command="set_performance_sample", sample=sample, expected_robot_id=view["robot"],
                expected_round=view["round"], expected_generation=view["generation"])


class PerformanceConsoleTest(unittest.TestCase):
    def test_console(self):
        asyncio.run(run_smoke(exercise=self.exercise))

    def reading(self, state):
        sample = state["performanceSample"]
        if sample is not None:
            self.assertIsInstance(sample, dict)
            for value in sample.values():
                self.assertIs(type(value), int)  # False and 0 compare equal in Python.
        return dict(robot=state["currentRobotId"], round=state["gameStatus"]["current_round"],
                    generation=state["performanceGeneration"], sample=sample,
                    static=state["robotStaticStatus"], legacy=state["robotPerformanceSelectionSync"])

    def state(self):
        response = self.http.get(self.url + "/api/state", timeout=4)
        response.raise_for_status()
        return self.reading(response.json())

    @contextmanager
    def connect(self):
        updates = Queue()
        with requests.Session() as session:
            session.trust_env = False
            client = socketio.Client(http_session=session, request_timeout=4, reconnection=False)
            client.on("update", updates.put)
            try:
                client.connect(self.url, transports=["websocket"], wait_timeout=5)
                self.assertEqual(self.reading(updates.get(timeout=4)), self.state())
                yield client, updates
            finally:
                client.disconnect()

    def expect_update(self, updates, view):
        # There can still be periodic updates for an earlier revision in this queue.
        deadline = monotonic() + 4
        while True:
            packet = self.reading(updates.get(timeout=max(0, deadline - monotonic())))
            if packet == view:
                return
            self.assertLess(monotonic(), deadline, (view, packet))

    def send(self, packet):
        reply = self.client.call("referee_command", packet, timeout=5)
        self.assertIs(reply["ok"], True, (packet, reply))
        return reply

    def assert_rejected(self, reply):
        self.assertIs(reply["ok"], False, reply)
        self.assertIsInstance(reply["error"], str)
        self.assertTrue(reply["error"].strip(), reply)

    def reject(self, packet, original):
        self.assert_rejected(self.client.call("referee_command", packet, timeout=5))
        self.assertEqual(self.state(), original, packet)

    def select(self, robot):
        self.send(dict(command="set_current_robot", robot_id=robot))
        view = self.state()
        self.assertEqual((view["robot"], view["static"]["robot_id"]), (robot, robot))
        self.expect_update(self.updates, view)
        return view

    def check_saved(self, before, sample, reply):
        generation = reply["performanceGeneration"]
        self.assertIsInstance(generation, str)
        self.assertTrue(generation)
        self.assertNotEqual(generation, before["generation"])
        after = self.state()
        self.assertEqual(after, dict(before, generation=generation, sample=sample))
        self.expect_update(self.updates, after)
        return after

    def save(self, sample):
        before = self.state()
        return self.check_saved(before, sample, self.send(edit(before, sample)))

    def exercise(self, url, *_):
        self.url = url
        self.http = self.enterContext(requests.Session())
        self.http.trust_env = False
        with self.connect() as (self.client, self.updates):
            for robot in (6, 106):
                view = self.select(robot)
                self.reject(edit(view, {"chassis": 1}), view)
                self.save({"sentry_control": 1})
                self.save(None)
            for robot in (1, 7, 101, 107):
                view = self.select(robot)
                self.assertIsNone(view["sample"])
                self.reject(edit(view, {}), view)
                self.reject(edit(view, None), view)
            for robot, sample in SAMPLES.items():
                self.assertIsNone(self.select(robot)["sample"])
                self.save(dict(shooter=2, chassis=1, sentry_control=1))
                self.save(sample)
            for robot, sample in reversed(SAMPLES.items()):
                self.assertEqual(self.select(robot)["sample"], sample)
                self.save(None)
                self.save(sample)

            self.check_isolation_and_rejections()
            self.check_concurrent_edit()
            stale = edit(self.state(), None)

        # A different editor changes the same seat while the first client is offline.
        with self.connect() as (self.client, self.updates):
            saved = self.save({"chassis": 99})
        with self.connect() as (self.client, self.updates):
            self.assertEqual(self.state(), saved)
            self.reject(stale, saved)
            self.check_round_reset()

    def check_isolation_and_rejections(self):
        self.select(3)
        saved = self.save({"shooter": 0, "sentry_control": 1})
        self.send(dict(command="send_robot_static_status", robot_id=3,
                       performance_system_shooter=2, performance_system_chassis=1))
        self.send(dict(command="set_robot_performance_selection_sync", shooter=1, chassis=2, sentry_control=0))
        current = self.state()
        self.assertEqual(current["static"]["performance_system_shooter"], 2)
        self.assertEqual(current["static"]["performance_system_chassis"], 1)
        self.assertEqual(current["legacy"], dict(shooter=1, chassis=2, sentry_control=0))
        self.assertEqual((current["sample"], current["generation"]), (saved["sample"], saved["generation"]))
        self.expect_update(self.updates, current)

        packet = edit(current, {})
        for field in packet:
            self.reject({k: v for k, v in packet.items() if k != field}, current)
        for bad in (None, (packet, "extra"), dict(packet, extra=0), dict(packet, expected_robot_id=4),
                    dict(packet, expected_robot_id=3.0), dict(packet, expected_round=1.0),
                    dict(packet, expected_robot_id="3"), dict(packet, expected_round=True),
                    dict(packet, expected_round=2), dict(packet, expected_generation=None)):
            self.reject(bad, current)
        for sample in ([], 0, False, "", {"robot_id": 3}, {"shooter": 1, "extra": 2}):
            self.reject(edit(current, sample), current)
        for field in ("shooter", "chassis", "sentry_control"):
            for value in (None, 1.0, 1.5, "1", False, -1, 4294967296):
                self.reject(edit(current, SAMPLES[104] | {field: value}), current)

        self.select(103)
        again = self.select(3)
        self.assertEqual(again["sample"], current["sample"])
        self.reject(packet, again)

    def check_concurrent_edit(self):
        with self.connect() as (peer, updates):
            before = self.state()
            samples = ({}, {"shooter": 4294967295, "chassis": 2})
            ready = Barrier(2, timeout=5)

            def attempt(client, sample):
                ready.wait()
                return client.call("referee_command", edit(before, sample), timeout=5)

            with ThreadPoolExecutor(max_workers=2) as workers:
                replies = list(workers.map(attempt, (self.client, peer), samples))
            self.assertCountEqual([r["ok"] for r in replies], [True, False])
            winner = next(i for i, reply in enumerate(replies) if reply["ok"] is True)
            self.assert_rejected(replies[1 - winner])
            after = self.check_saved(before, samples[winner], replies[winner])
            self.expect_update(updates, after)
            self.reject(edit(before, None), after)

    def check_round_reset(self):
        before = self.state()
        self.send(dict(command="reset_all"))
        reset = self.state()
        self.assertEqual((reset["robot"], reset["round"], reset["sample"]), (3, 1, None))
        self.reject(edit(before, {"shooter": 2}), reset)
        for robot in SAMPLES:
            self.assertIsNone(self.select(robot)["sample"])
            self.save(SAMPLES[robot])

        stale = edit(self.state(), {"sentry_control": 0})
        for number in (2, 1):
            self.send(dict(command="set_round_config", total_rounds=3, current_round=number))
            current = self.state()
            self.assertEqual((current["round"], current["sample"]), (number, None))
            self.expect_update(self.updates, current)
            self.reject(stale, current)
        for robot in SAMPLES:
            self.assertIsNone(self.select(robot)["sample"])


if __name__ == "__main__":
    unittest.main()
