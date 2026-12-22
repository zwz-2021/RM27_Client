"""AT-047/061/062/063. Exercise heavy robot samples over HTTP and two Socket.IO connections."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from time import monotonic, sleep
import unittest

from simulator.tools import check_sentry_status_console as sentry


RED = dict(maximum_difficulty_level=4, basic_state=3, putin_state=0, move_state=1, rotate_state=0,
           enemy_core_status=2, remain_time_all=38, remain_time_step=0)
BLUE = dict(basic_state=4294967295, enemy_core_status=9, remain_time_step=2147483648)
VERSION = "techCoreMotionStateGeneration"


def edit(view, sample):
    return dict(command="set_tech_core_motion_state_sample", sample=sample, expected_robot_id=view["robot"],
                expected_round=view["round"], expected_generation=view["generation"])


class TechCoreMotionStateConsoleTest(sentry.SentryStatusConsoleTest):
    # Use the same isolated run_smoke entry points and HTTP / Socket.IO clients as the sentry checks.
    def reading(self, state):
        sample = state["techCoreMotionStateSample"]
        if sample is not None:
            self.assertIsInstance(sample, dict)
            for key, value in sample.items():
                self.assertIn(key, RED)
                self.assertIs(type(value), int)
        self.assertIsInstance(state[VERSION], str)
        self.assertTrue(state[VERSION])
        self.assertEqual(state["currentRobotId"], state["robotStaticStatus"]["robot_id"])
        legacy = {key: state[key] for key in (
            "techCoreMotionState", "lastEventCommand", "performanceSample", "performanceGeneration",
            "sentryStatusSample", "sentryStatusGeneration", "dartStatusSample", "dartStatusGeneration",
        )}
        return dict(robot=state["currentRobotId"], round=state["gameStatus"]["current_round"],
                    generation=state[VERSION], sample=sample, legacy=legacy)

    def check_saved(self, before, sample, reply):
        version = reply[VERSION]
        self.assertEqual(reply, {"ok": True, VERSION: version})
        self.assertNotEqual(version, before["generation"])
        current = self.state()
        self.assertEqual(current, dict(before, generation=version, sample=sample))
        self.expect_update(self.updates, current)
        return current

    def save(self, sample):
        before = self.state()
        return self.check_saved(before, sample, self.send(edit(before, sample)))

    def mqtt_connected(self):
        response = self.http.get(self.url + "/api/state", timeout=4)
        response.raise_for_status()
        return response.json()["mqttConnected"]

    def offline(self, url, *_):
        self.open_http(url)
        with self.connect() as (self.client, self.updates):
            self.select(101)
            for sample in (BLUE, {}, None):
                self.save(sample)
                self.assertIs(self.mqtt_connected(), False)

    def exercise(self, url, *_):
        self.open_http(url)
        deadline = monotonic() + 5
        while self.mqtt_connected() is not True:
            self.assertLess(monotonic(), deadline, "Isolated broker unavailable")
            sleep(0.05)
        with self.connect() as (self.client, self.updates):
            for robot in (3, 4, 5, 6, 7, 103, 104, 105, 106, 107):
                before = self.select(robot)
                self.assertIsNone(before["sample"])
                for sample in ({}, None):
                    self.reject(edit(before, sample), before)
            for robot, saved in ((1, RED), (101, BLUE)):
                self.assertIsNone(self.select(robot)["sample"])
                for sample in (saved, {"remain_time_all": 0}, {"remain_time_step": 0}, {}, None, saved):
                    before = self.save(sample)
                current = self.save(saved)
                self.reject(edit(before, None), current)
            red = self.select(1)
            self.assertEqual(red["sample"], RED)
            self.send(dict(command="set_tech_core_motion_state", status=2, remain_time_all=17))
            legacy = dict(red["legacy"]["techCoreMotionState"], status=2, basic_state=2, remain_time_all=17)
            current = dict(red, legacy=dict(red["legacy"], techCoreMotionState=legacy))
            self.assertEqual(self.state(), current)
            self.expect_update(self.updates, current)
            self.check_rejections(current)
            self.assertEqual(self.select(101)["sample"], BLUE)
            again = self.select(1)
            self.assertEqual(again["sample"], RED)
            self.reject(edit(current, None), again)
            self.check_race()
            stale = edit(self.state(), None)

        # Save on a different connection before reconnecting with the old edit.
        with self.connect() as (self.client, self.updates):
            saved = self.save(RED)
        with self.connect() as (self.client, self.updates):
            self.reject(stale, saved)
            self.check_round_reset(saved)
            self.assertIs(self.mqtt_connected(), True)

    def check_rejections(self, before):
        packet = edit(before, {})
        for field in packet:
            self.reject({k: v for k, v in packet.items() if k != field}, before)
        for bad in (None, (packet, "extra"), dict(packet, team="red"), dict(packet, command=[])):
            self.reject(bad, before)
        for field, values in (
            ("expected_robot_id", (101, True, 1.0, "1")),
            ("expected_round", (2, True, 1.0, "1")),
            ("expected_generation", (None, False, 0, "", before["legacy"]["sentryStatusGeneration"],
                                     before["legacy"]["dartStatusGeneration"], before["legacy"]["performanceGeneration"])),
            ("sample", (False, 0, [], "", {"status": 1}, {"event_id": 14}, {"robot_id": 1},
                        {"basic_state\0junk": 3}, {"basic_state\ud800": 2})),
        ):
            for value in values:
                self.reject(dict(packet, **{field: value}), before)
        for field in RED:
            for value in (None, False, True, -1, 4294967296, 1.0, "1", [], {}):
                self.reject(edit(before, dict(RED, **{field: value})), before)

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
        for robot in (101, 1):
            self.assertIsNone(self.select(robot)["sample"])
            before = self.save(BLUE)
        self.send(dict(command="reset_all"))
        current = self.state()
        self.assertEqual((current["robot"], current["round"], current["sample"]), (1, 1, None))
        self.expect_update(self.updates, current)
        self.reject(edit(before, RED), current)
        self.assertIsNone(self.select(101)["sample"])


if __name__ == "__main__":
    unittest.main()
