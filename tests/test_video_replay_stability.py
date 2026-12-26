"""Steady-state counterexamples, independent of any client or real-time wait."""
from copy import deepcopy
import unittest

from check_simulated_video_pacing import check_pacing
from test_simulated_video_pacing import sample
from test_video_replay_resources import fixture
from video_replay_resources import summarize
from video_replay_stability import assess, inspect_metric

MIB = 1048576


def session():
    data = fixture()
    before, active, _, drained = data["rows"]
    rows = [before]
    for n in range(1, 361):
        row = deepcopy(active)
        row.update(offset=n * 5, requestedAt=10 + n * 5, at=10.1 + n * 5)
        for role in ("client", "decoder"):
            row[role].update(cpuUs=n * 2_000_000, pageFaults=n * 1000)
        rows.append(row)
    drained.update(requestedAt=1812, at=1812.5)
    drained["client"].update(cpuUs=721_000_000, pageFaults=361000)
    data.update(rows=[*rows, drained], last=1811, stability=True)
    return data


def inspect(levels, field="privateBytes"):
    return inspect_metric([i for i in levels for _ in range(24)], field)


class StabilityTest(unittest.TestCase):
    def test_warmup_and_temporary_buffers_cannot_create_false_growth(self):
        data = session()
        for n, row in enumerate(data["rows"][1:-1]):
            if n < 24:
                row["client"]["privateBytes"] += n * 10 * MIB
            elif n % 24 == 0:
                row["decoder"]["privateBytes"] += n * MIB // 4
        result = summarize(**data)
        self.assertTrue(result["passed"])
        state = result["stability"]
        self.assertEqual((result["samples"], state["samples"], state["groupSamples"]), (360, 336, 24))
        self.assertEqual(len(state["metrics"]), 9)
        self.assertEqual(state["metrics"]["client.privateBytes"]["medians"], [200 * MIB] * 14)
        self.assertEqual(state["metrics"]["pair.privateBytes"]["medians"], [400 * MIB] * 14)
        self.assertEqual(result["client"]["maxima"]["privateBytes"], 430 * MIB)
        data["rows"][1]["client"]["privateBytes"] = 512 * MIB + 1
        self.assertIn("client.privateBytes", summarize(**data)["violations"])

    def test_ramp_plateau_noise_step_and_late_growth(self):
        levels = [50 * MIB + 200000 * n for n in range(14)]
        increasing = inspect(levels)
        self.assertEqual(increasing["failures"], ["sustained", "late"])
        self.assertEqual(increasing["full"]["risingPairs"], 91)
        self.assertEqual(increasing["late"]["risingPairs"], 21)
        self.assertEqual(increasing["full"]["perMinute"], 100000)
        self.assertEqual(increasing["late"]["projectedChange"], 1200000)
        # Identical first-half slope, but no subsequent rise.
        self.assertFalse(inspect(levels[:7] + [levels[6]] * 7)["failures"])
        self.assertFalse(inspect([54 * MIB, 50 * MIB] * 7)["failures"])
        self.assertFalse(inspect([50 * MIB] * 7 + [58 * MIB] * 7)["failures"])
        self.assertEqual(inspect([50 * MIB] * 7 + [58 * MIB + 1] * 7)["failures"], ["step"])
        self.assertEqual(inspect([65 * MIB] * 7 + levels[:7])["failures"], ["late"])
        self.assertFalse(inspect(list(reversed(levels)))["failures"])

    def test_handles_threads_and_memory_are_not_interchangeable(self):
        data = session()
        for n, row in enumerate(data["rows"][25:-1]):
            group = n // 24
            row["driver"]["handles"] = 120 + group
            row["decoder"]["threads"] = 20 if group < 10 else 25
            row["decoder"]["workingSetBytes"] += group * 100000
            # Each process is below the memory growth threshold. Only the total trips it.
            for role in ("decoder", "client"):
                row[role]["privateBytes"] += group * 50000
        result = summarize(**data)
        self.assertFalse(result["passed"])
        self.assertCountEqual(result["violations"], [
            "stability.client.handles.sustained", "stability.client.handles.late",
            "stability.decoder.threads.step", "stability.decoder.workingSetBytes.sustained",
            "stability.decoder.workingSetBytes.late", "stability.pair.privateBytes.sustained",
            "stability.pair.privateBytes.late"])
        report = dict(sample(), resources=result, continuous=dict(minimumSeconds=1800))
        with self.assertRaisesRegex(AssertionError, "stability"):
            check_pacing(report)
        self.assertEqual(report["failedChecks"], ["resources", "status", "input"])

    def test_missing_late_changed_and_impossible_samples_do_not_pass(self):
        for case in ("omit", "truncated", "late", "changed", "zero"):
            data = session()
            if case == "omit":
                data["rows"].pop(300)
            if case == "truncated":
                data["rows"].pop(-2)
                data["last"] -= 5
            if case == "late":
                data["rows"][300]["at"] += 1
            if case == "changed":
                data["rows"][300]["decoder"]["pid"] += 1
            if case == "zero":
                data["rows"][300]["decoder"]["privateBytes"] = 0
            with self.subTest(case=case), self.assertRaises(AssertionError):
                summarize(**data)
        with self.assertRaises(AssertionError):
            assess(session()["rows"][1:-1] * 2)

    def test_input_must_belong_to_the_same_window_as_the_status_and_resources(self):
        resources = summarize(**session())
        status = dict(productPid=resources["client"]["pid"], hwnd=resources["hwnd"],
                      firstFrameAt=resources["firstFrameAt"], lastFrameAt=resources["lastFrameAt"],
                      lastRound=3, clockWithinLimit=True, clientDiagnostics=0, clientBusinessPublishes=0)
        action = dict(mode="button", productPid=status["productPid"], hwnd=status["hwnd"],
                      clientBusinessPublishes=0)
        for seconds in (90, 225, 640, 1800):
            report = dict(sample(), continuous=dict(minimumSeconds=seconds), resources=resources, statusTraffic=status)
            if seconds != 1800:
                check_pacing(report)  # An input action is optional on shorter runs.
            else:
                with self.assertRaisesRegex(AssertionError, "read-only input"):
                    check_pacing(report)
            for mode in ("button", "f6"):
                check_pacing(dict(report, readOnlyInput=dict(action, mode=mode)))
            for invalid in (None, {}, dict(action, mode="unknown"), dict(action, productPid=action["productPid"] + 1),
                            dict(action, hwnd=action["hwnd"] + 1), dict(action, clientBusinessPublishes=1),
                            dict(action, clientBusinessPublishes=False)):
                check = dict(report, readOnlyInput=invalid)
                with self.subTest(seconds=seconds, invalid=invalid), self.assertRaises(AssertionError):
                    check_pacing(check)
                self.assertEqual(check["failedChecks"], ["input"])

    def test_short_profiles_do_not_claim_steady_state(self):
        self.assertNotIn("stability", summarize(**fixture()))
        data = fixture()
        with self.assertRaisesRegex(AssertionError, "30 minutes"):
            summarize(**data, stability=True)
        report = dict(sample(), resources=summarize(**data), continuous=dict(minimumSeconds=1800))
        with self.assertRaisesRegex(AssertionError, "steady-state"):
            check_pacing(report)


if __name__ == "__main__":
    unittest.main()
