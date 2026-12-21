"""AT-049/062/063. Exercise commander fixtures over real HTTP and Socket.IO."""

import asyncio
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from queue import Queue
import socket
from threading import Barrier
from time import monotonic
import unittest

import requests
import socketio

from simulator.tools.smoke_test import run_smoke


RED = {"posture_id": 4294967295, "is_weakened": True, "is_powered": False}
BLUE = {"posture_id": 0, "is_weakened": False, "is_powered": True}


def edit(view, sample):
    return dict(command="set_sentry_status_sample", sample=sample, expected_robot_id=view["robot"],
                expected_round=view["round"], expected_generation=view["generation"])


class SentryStatusConsoleTest(unittest.TestCase):
    def test_console(self):
        asyncio.run(run_smoke(exercise=self.exercise))

    def test_without_mqtt(self):
        # Reserve a local port without listening, so a nearby broker cannot serve the test.
        with socket.socket() as port:
            port.bind(("127.0.0.1", 0))
            asyncio.run(run_smoke(mqtt_port=port.getsockname()[1], exercise=self.offline))

    def reading(self, state):
        sample = state["sentryStatusSample"]
        if sample is not None:
            self.assertIsInstance(sample, dict)
            for field, value in sample.items():
                self.assertIn(field, RED)
                self.assertIs(type(value), int if field == "posture_id" else bool)
        version = state["sentryStatusGeneration"]
        self.assertIsInstance(version, str)
        self.assertTrue(version)
        self.assertEqual(state["currentRobotId"], state["robotStaticStatus"]["robot_id"])
        return dict(robot=state["currentRobotId"], round=state["gameStatus"]["current_round"],
                    generation=version, sample=sample, legacy=state["sentryStatusSync"])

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
        # Ignore queued updates from earlier commands, but never a torn snapshot of this edit.
        deadline = monotonic() + 4
        while True:
            packet = self.reading(updates.get(timeout=max(0, deadline - monotonic())))
            if packet["generation"] == view["generation"] and packet["legacy"] == view["legacy"]:
                self.assertEqual(packet, view)
                return
            self.assertLess(monotonic(), deadline, (view, packet))

    def send(self, packet):
        reply = self.client.call("referee_command", packet, timeout=5)
        self.assertIs(reply["ok"], True, (packet, reply))
        return reply

    def assert_rejected(self, reply):
        self.assertIs(reply["ok"], False, reply)
        self.assertIsInstance(reply["error"], str)
        self.assertTrue(reply["error"].strip())

    def reject(self, packet, before):
        self.assert_rejected(self.client.call("referee_command", packet, timeout=5))
        self.assertEqual(self.state(), before, packet)

    def select(self, robot):
        self.send(dict(command="set_current_robot", robot_id=robot))
        current = self.state()
        self.assertEqual(current["robot"], robot)
        self.expect_update(self.updates, current)
        return current

    def check_saved(self, before, sample, reply):
        version = reply["sentryStatusGeneration"]
        self.assertNotEqual(version, before["generation"])
        current = self.state()
        self.assertEqual(current, dict(before, generation=version, sample=sample))
        self.expect_update(self.updates, current)
        return current

    def save(self, sample):
        before = self.state()
        return self.check_saved(before, sample, self.send(edit(before, sample)))

    def open_http(self, url):
        self.url = url
        self.http = self.enterContext(requests.Session())
        self.http.trust_env = False

    def offline(self, url, *_):
        self.open_http(url)
        with self.connect() as (self.client, self.updates):
            self.select(106)
            for sample in (BLUE, {}, None):
                self.save(sample)
                response = self.http.get(url + "/api/state", timeout=4)
                response.raise_for_status()
                self.assertIs(response.json()["mqttConnected"], False)

    def exercise(self, url, *_):
        self.open_http(url)
        with self.connect() as (self.client, self.updates):
            for robot in (1, 3, 7, 101, 103, 107):
                before = self.select(robot)
                self.assertIsNone(before["sample"])
                self.reject(edit(before, {}), before)
                self.reject(edit(before, None), before)
            for robot, sample in ((6, RED), (106, BLUE)):
                self.assertIsNone(self.select(robot)["sample"])
                self.save(sample)
                self.save({"is_powered": False})
                self.save({})
                self.save(None)
                self.save(sample)
            red = self.select(6)
            self.assertEqual(red["sample"], RED)
            legacy = dict(posture_id=2, is_weakened=False, is_powered=True)
            self.send(dict(command="set_sentry_status_sync", **legacy))
            current = self.state()
            self.assertEqual(current, dict(red, legacy=legacy))
            self.expect_update(self.updates, current)
            self.check_rejections(current)
            self.assertEqual(self.select(106)["sample"], BLUE)
            again = self.select(6)
            self.assertEqual(again["sample"], RED)
            self.reject(edit(current, None), again)
            self.check_race()
            stale = edit(self.state(), None)

        # A second editor saves while the original connection is down.
        with self.connect() as (self.client, self.updates):
            saved = self.save({"posture_id": 3})
        with self.connect() as (self.client, self.updates):
            self.reject(stale, saved)
            self.check_round_reset(saved)

    def check_rejections(self, before):
        packet = edit(before, {})
        for field in packet:
            self.reject({k: v for k, v in packet.items() if k != field}, before)
        for bad in (None, (packet, "extra"), dict(packet, extra=0), dict(packet, expected_robot_id=106),
                    dict(packet, expected_robot_id=6.0), dict(packet, expected_robot_id="6"),
                    dict(packet, expected_round=1.0), dict(packet, expected_round=True),
                    dict(packet, expected_round=2), dict(packet, expected_generation=None)):
            self.reject(bad, before)
        for bad in (False, 0, [], "", {"robot_id": 6}, {"posture_id": 1, "extra": True}):
            self.reject(edit(before, bad), before)
        for field, values in (
            ("posture_id", (None, False, True, -1, 4294967296, 1.0, "1")),
            ("is_weakened", (None, 0, 1, 1.0, "false")),
            ("is_powered", (None, 0, 1, 0.0, "true")),
        ):
            for value in values:
                self.reject(edit(before, dict(BLUE, **{field: value})), before)

    def check_race(self):
        with self.connect() as (peer, updates):
            before = self.state()
            ready = Barrier(2, timeout=5)
            samples = (None, {})

            def attempt(client, sample):
                ready.wait()
                return client.call("referee_command", edit(before, sample), timeout=5)

            with ThreadPoolExecutor(max_workers=2) as workers:
                replies = list(workers.map(attempt, (self.client, peer), samples))
            self.assertCountEqual([reply["ok"] for reply in replies], [True, False])
            winner = next(i for i, reply in enumerate(replies) if reply["ok"] is True)
            self.assert_rejected(replies[1 - winner])
            current = self.check_saved(before, samples[winner], replies[winner])
            self.expect_update(updates, current)
            self.reject(edit(before, RED), current)

    def check_round_reset(self, saved):
        for number in (2, 1):
            self.send(dict(command="set_round_config", total_rounds=3, current_round=number))
            current = self.state()
            self.assertEqual((current["round"], current["sample"]), (number, None))
            self.expect_update(self.updates, current)
            self.reject(edit(saved, RED), current)
        for robot in (106, 6):
            self.assertIsNone(self.select(robot)["sample"])
            before = self.save(BLUE)
        self.send(dict(command="reset_all"))
        current = self.state()
        self.assertEqual((current["robot"], current["round"], current["sample"]), (6, 1, None))
        self.reject(edit(before, RED), current)
        self.assertIsNone(self.select(106)["sample"])


if __name__ == "__main__":
    unittest.main()
