"""AT-066. Process identity, fixed measurement windows, raw evidence and MQTT controls."""
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock

from check_infantry_memory import query_offsets, summarize_reads, traffic
from check_mqtt_receive import INFANTRY_TOPICS
from live_resources import MIB, measure, schedule, summarize


EXE = Path("build/local-release/bin/RM27_Client.exe")
CLOSED = {"productPid": 30, "observation": "closed"}


def fixture(offset):
    return {"offset": offset, "start": 100, "requestedAt": 100 + offset, "at": 100.05 + offset,
            "productPid": 30, "hwnd": 5, "startedUtc": "2026-01-01T09:20:00Z", "executable": str(EXE),
            "privateBytes": 12 * MIB,
            "workingSetBytes": 1000, "peakWorkingSetBytes": 2000, "handles": 52, "threads": 6}


class ResourceTest(unittest.TestCase):
    def test_read_once_and_repeated_controls_share_the_same_schedule(self):
        for case in ("idle", "status"):
            self.assertEqual(query_offsets(case, 360), [])
            self.assertEqual(query_offsets(case + "-once", 360), [0])
            self.assertEqual(query_offsets(case + "-read", 360), list(range(0, 360, 5)))
        with self.assertRaises(AssertionError):
            query_offsets("status-other", 360)

    def test_measure_query_duration_separately_from_the_process_samples(self):
        samples = [fixture(i) for i in schedule(30)]
        self.assertIsNone(summarize_reads(samples, [], [], False)["longestReadMs"])
        first = dict(offset=0, requestedAt=100.1, at=101.4)
        self.assertEqual(summarize_reads(samples, [first], [0], False)["longestReadMs"], 1300)
        labels = dict(productPid=30, hwnd=5, totalQueries=1)
        row = dict(first, labelQuery=labels)
        self.assertEqual(summarize_reads(samples, [row], [0], True)["readsDuringMeasurement"], 1)
        for change in (dict(productPid=31), dict(hwnd=6), dict(totalQueries=2)):
            with self.subTest(change=change), self.assertRaises(AssertionError):
                summarize_reads(samples, [dict(row, labelQuery=dict(labels, **change))], [0], True)
        for change in (dict(at=100.09), dict(at=105.01), dict(requestedAt=100.01),
                       dict(requestedAt=float("nan")), dict(offset=5)):
            with self.subTest(change=change), self.assertRaises(AssertionError):
                summarize_reads(samples, [dict(first, **change)], [0], False)

    def test_startup_and_post_warmup_are_separate(self):
        rows = [fixture(i) for i in schedule(360)]
        for r in rows:
            if r["offset"] >= 120:
                r["privateBytes"] = 30 * MIB + (r["offset"] - 120) * 1024
        report = summarize(rows, CLOSED, EXE, 360)
        self.assertEqual((report["samples"], report["postWarmupSamples"]), (73, 49))
        self.assertEqual(report["warmupSeconds"], 120)
        self.assertEqual(report["privateBytes"]["postWarmupDelta"], 240 * 1024)
        self.assertEqual(report["privateBytes"]["postWarmupMiBPerMinute"], .0586)
        self.assertEqual(report["workingSetBytes"]["postWarmupMiBPerMinute"], 0)
        self.assertEqual(report["handles"]["max"], 52)

    def test_wrong_window_missing_measurement_bad_values_and_timing(self):
        rows = [fixture(i) for i in schedule(30)]
        for change in (dict(productPid=31), dict(hwnd=6), dict(startedUtc="other process"),
                       dict(executable="debug/RM27_Client.exe"), dict(handles=0), dict(privateBytes=-1),
                       dict(workingSetBytes=2001), dict(threads=True), dict(at=105 - .001), dict(at=110),
                       dict(at=float("nan")), dict(start=101), dict(offset=10)):
            with self.subTest(change=change), self.assertRaises(AssertionError):
                summarize([rows[0], dict(rows[1], **change), *rows[2:]], CLOSED, EXE, 30)
        for altered in (rows[:-1], rows + [rows[-1]], rows[::-1]):
            with self.assertRaises(AssertionError):
                summarize(altered, CLOSED, EXE, 30)
        for receipt in (dict(CLOSED, productPid=100), dict(CLOSED, observation="failed")):
            with self.assertRaises(AssertionError):
                summarize(rows, receipt, EXE, 30)
        for bad in (0, 29, 31, 60.0, True):
            with self.assertRaises(ValueError):
                schedule(bad)

    def test_interruption_keeps_one_observation_and_never_invents_a_tail(self):
        request = AsyncMock(return_value=fixture(0))
        window = AsyncMock(action=request)
        interrupt = AsyncMock(side_effect=asyncio.CancelledError)
        with TemporaryDirectory() as folder:
            evidence = Path(folder)
            with self.assertRaises(asyncio.CancelledError):
                asyncio.run(measure(window, evidence, 30, interrupt))
            rows = [json.loads(s) for s in (evidence / "resources.jsonl").read_bytes().splitlines()]
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["offset"], 0)
            request.assert_awaited_once_with("processSample")
            interrupt.assert_awaited_once_with(window, 0)
            with self.assertRaises(AssertionError):
                summarize(rows, CLOSED, EXE, 30)

    def test_silence_active_traffic_and_zero_business_publications(self):
        joins = [dict(kind="connect", clientId="3"),
                 dict(kind="subscribe", clientId="3", id=1, topics=[(k, 1) for k in INFANTRY_TOPICS]),
                 dict(kind="suback", clientId="3", id=1, codes=[1] * len(INFANTRY_TOPICS))]
        live = [dict(kind="broker-publish", clientId="3", at=t, topic=topic)
                for t in (.1, .3, .5, .7, .9, 1.1)
                for topic in ("RobotStaticStatus", "RobotDynamicStatus", "GameStatus")]
        self.assertFalse(traffic(joins, 0, 1.2, False)["deliveries"])
        self.assertEqual(traffic(joins + live, 0, 1.2, True)["deliveries"]["GameStatus"], 6)
        for rows, active in ((joins + live, False), (joins, True), (joins + live[-3:], True),
                             (joins + live[:3], True), (joins + joins, False), (joins[:-1], False),
                             (joins + [dict(kind="client-publish", clientId="3")], False)):
            with self.assertRaises(AssertionError):
                traffic(rows, 0, 1.2, active)


if __name__ == "__main__":
    unittest.main()
