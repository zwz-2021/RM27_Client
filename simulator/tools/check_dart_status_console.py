"""AT-051/062/063. Check §2.2.30 fixtures through two real console connections."""

from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
import unittest

from simulator.tools import check_sentry_status_console as sentry


RED = {"target_id": 5, "open": 2}
BLUE = {"target_id": 4294967295, "open": 4294967295}


def edit(view, sample):
    return dict(command="set_dart_status_sample", sample=sample, expected_robot_id=view["robot"],
                expected_round=view["round"], expected_generation=view["generation"])


class DartStatusConsoleTest(sentry.SentryStatusConsoleTest):
    # Reuse both run_smoke entry points and the HTTP / Socket.IO client helpers.
    def reading(self, state):
        sample = state["dartStatusSample"]
        if sample is not None:
            self.assertIsInstance(sample, dict)
            for field, value in sample.items():
                self.assertIn(field, RED)
                self.assertIs(type(value), int)
        version = state["dartStatusGeneration"]
        self.assertIsInstance(version, str)
        self.assertTrue(version)
        self.assertEqual(state["currentRobotId"], state["robotStaticStatus"]["robot_id"])
        other = {key: state[key] for key in (
            "dartStatus", "dartStatusByTeam", "selectedDartTeam", "lastEventCommand",
            "sentryStatusSample", "sentryStatusGeneration", "sentryStatusSync",
            "performanceSample", "performanceGeneration",
        )}
        return dict(robot=state["currentRobotId"], round=state["gameStatus"]["current_round"],
                    generation=version, sample=sample, legacy=other)

    def check_saved(self, before, sample, reply):
        version = reply["dartStatusGeneration"]
        self.assertEqual(reply, {"ok": True, "dartStatusGeneration": version})
        self.assertNotEqual(version, before["generation"])
        current = self.state()
        self.assertEqual(current, dict(before, generation=version, sample=sample))
        self.expect_update(self.updates, current)
        return current

    def save(self, sample):
        before = self.state()
        return self.check_saved(before, sample, self.send(edit(before, sample)))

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
                for sample in ({}, None):
                    self.reject(edit(before, sample), before)
            for robot, saved in ((6, RED), (106, BLUE)):
                self.assertIsNone(self.select(robot)["sample"])
                for sample in ({}, {"open": 0}, {"target_id": 0}, {"target_id": 6, "open": 3},
                               {"target_id": 0, "open": 0}, None, saved):
                    self.save(sample)
            red = self.select(6)
            self.assertEqual(red["sample"], RED)
            current = self.check_independence(red)
            self.check_rejections(current)
            current = self.save({"open": 1})
            self.assertEqual(self.select(106)["sample"], BLUE)
            again = self.select(6)
            self.assertEqual(again["sample"], {"open": 1})
            self.reject(edit(current, None), again)
            self.check_race()
            stale = edit(self.state(), None)

        # The original editor reconnects after someone else has saved.
        with self.connect() as (self.client, self.updates):
            saved = self.save(RED)
        with self.connect() as (self.client, self.updates):
            self.reject(stale, saved)
            self.check_round_reset(saved)

    def check_independence(self, before):
        self.send(dict(command="set_dart_gate_status", team="red", target_id=2, open_state=1))
        manual = {"target_id": 2, "open": 1}
        teams = dict(before["legacy"]["dartStatusByTeam"], red=manual)
        expected = dict(before["legacy"], dartStatus=manual, dartStatusByTeam=teams, selectedDartTeam="red")
        self.assertEqual(self.state(), dict(before, legacy=expected))
        self.expect_update(self.updates, dict(before, legacy=expected))

        sentry_view = dict(before, generation=expected["sentryStatusGeneration"])
        reply = self.send(sentry.edit(sentry_view, sentry.RED))
        expected.update(sentryStatusSample=sentry.RED, sentryStatusGeneration=reply["sentryStatusGeneration"])
        current = self.state()
        self.assertEqual(current, dict(before, legacy=expected))
        self.expect_update(self.updates, current)
        return current

    def check_rejections(self, before):
        packet = edit(before, {})
        for field in packet:
            self.reject({k: v for k, v in packet.items() if k != field}, before)
        for bad in (None, (packet, "extra"), dict(packet, team="red"), dict(packet, command=[])):
            self.reject(bad, before)
        for field, values in (
            ("expected_robot_id", (106, True, 6.0, "6")),
            ("expected_round", (2, True, 1.0, "1")),
            ("expected_generation", (None, False, 0, "", before["legacy"]["sentryStatusGeneration"],
                                     before["legacy"]["performanceGeneration"])),
            ("sample", (False, 0, [], "", {"robot_id": 6}, {"target_id": 1, "open_state": 2})),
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
        for robot in (106, 6):
            self.assertIsNone(self.select(robot)["sample"])
            before = self.save(BLUE)
        self.send(dict(command="reset_all"))
        current = self.state()
        self.assertEqual((current["robot"], current["round"], current["sample"]), (6, 1, None))
        self.expect_update(self.updates, current)
        self.reject(edit(before, RED), current)
        self.assertIsNone(self.select(106)["sample"])


if __name__ == "__main__":
    unittest.main()
