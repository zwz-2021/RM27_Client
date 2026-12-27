"""Independent numerical and trace examples for a complete replay, including the final drain."""
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from check_simulated_video_pacing import check_pacing, verify
from video_full_latency import delivery_window, latency_statistics, require_capacity, verify_full_replay
from video_input_samples import observe_sender
from video_replay_latency import ReplayCapture


def results(times):
    return [dict(durationNs=t, status="delivered" if t is not None else "undelivered") for t in times]


def record(event, value):
    return dict(event="video." + event, detail=json.dumps(value, separators=(",", ":")))


def fixture():
    # Input 31 corresponds to output 33 and vice versa. Outputs 31 and 33 have
    # equal pixels, output 2 is skipped, and the last two appear during drain.
    sent = [dict(index=i, frameId=i-1, bytes=42, sha256=f"{i:064x}") for i in range(1, 35)]
    inputs = [dict(item, assembledNs=item["index"] * 10) for item in sent]
    pictures = [dict(index=i, width=1920, height=1080, sha256=f"{31 if i == 33 else i:064x}",
                     presentedNs=i * 10 + 20 if i != 2 else None) for i in range(1, 35)]
    mapping = [dict(inputIndex=i, outputIndex=j, size=42, encodedSha256=sent[i-1]["sha256"],
                    pixelSha256=pictures[j-1]["sha256"])
               for i, j in enumerate([*range(1, 31), 33, 32, 31, 34], 1)]
    timing = dict(intervals=30, elapsedNs=310, maxGapMs=0.000020, over100ms=0, lastNs=340,
                  longest=dict(interval=1, fromOutput=1, toOutput=3, fromNs=30, toNs=50))
    queue = dict(accepted=34, decoded=34, delivered=33, undelivered=1)
    rows = [record("bound", {}), record("input_samples", inputs[:32]),
            *(record("decode_frame", f) for f in pictures[:32]),
            record("replay_inputs", inputs[32:]), record("replay_frames", pictures[32:]),
            record("replay_undelivered", dict(limitPerRange=32, prefix=[dict(index=2, reason="pendingReplaced")],
                                                tail=[], omittedPrefix=0, omittedTail=0)),
            record("replay_trace", dict(limit=4096, inputs=34, pictures=34, omittedInputs=0, omittedPictures=0)),
            record("decode_queue", queue), record("display_timing", timing), record("decode_summary", {})]
    return rows, sent, mapping, dict(decodeQueue=queue, displayWhileReceiving=timing)


class FullLatencyTest(unittest.TestCase):
    def test_nearest_rank_and_exact_nanoseconds(self):
        for count, rank in ((1, 1), (19, 19), (20, 19), (21, 20), (100, 95), (3822, 3631), (4096, 3892)):
            for offset in (-1, 0, 1):
                with self.subTest(count=count, offset=offset):
                    values = [100_000_001] * (count - rank) + [100_000_000 + offset] + [0] * (rank - 1)
                    stats = latency_statistics(results(values))
                    self.assertEqual(stats["rank"], rank)
                    self.assertEqual(stats["p95Ns"], 100_000_000 + offset)
                    self.assertEqual(stats["deliveredP95Ns"], stats["p95Ns"])
                    self.assertEqual(stats["passed"], offset <= 0)

    def test_undelivered_cannot_improve_the_population_or_hide_an_unknown(self):
        ok = latency_statistics(results([21] * 19 + [None]))
        self.assertEqual(ok["measuredFraction"], 0.95)
        self.assertEqual(ok["p95Ns"], 21)
        self.assertTrue(ok["passed"])
        slow = latency_statistics(results([21] * 37 + [100_000_001, None, None]))
        self.assertEqual(slow["deliveredP95Ns"], 21)
        self.assertEqual(slow["p95Ns"], 100_000_001)
        self.assertFalse(slow["passed"])
        for values in ([None], [0] * 18 + [None, None]):
            stats = latency_statistics(results(values))
            self.assertIsNone(stats["p95Ns"])
            self.assertFalse(stats["passed"])
        items = results([10] * 99 + [None])
        items[-1]["status"] = "unknown"
        stats = latency_statistics(items)
        self.assertEqual((stats["unknown"], stats["undelivered"]), (1, 0))
        self.assertIsNone(stats["p95Ns"])
        self.assertFalse(stats["passed"])

    def test_reject_invalid_evidence_and_sample_limit(self):
        for n in (0, 1.0, True, -1, 4097):
            with self.assertRaises(AssertionError):
                require_capacity(n)
            with self.assertRaises(AssertionError):
                with observe_sender(None, limit=n):
                    self.fail("Unexpected recording")
        for status, value in (("delivered", False), ("delivered", -1), ("delivered", 1.0),
                              ("delivered", None), ("undelivered", 0), ("unknown", 1), ("other", None)):
            with self.assertRaises(AssertionError):
                latency_statistics([dict(status=status, durationNs=value)])

    def test_over_budget_replay_fails_before_launch_and_after_an_extra_send(self):
        with TemporaryDirectory() as tmp, patch("check_simulated_video_pacing.recording_frames", return_value=4037), \
                patch("check_simulated_video_pacing.Broker") as broker:
            with self.assertRaisesRegex(AssertionError, "4097"):
                asyncio.run(verify(Path("fixture.mp4"), "Debug", Path(tmp), {}, full_latency=True))
            broker.assert_not_called()
            with self.assertRaisesRegex(AssertionError, "4097"):
                verify_full_replay(ReplayCapture(), range(4097), [], [], Path(tmp), {})
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_rebuild_display_intervals_with_a_replacement_and_a_drain(self):
        pictures = [dict(index=i, presentedNs=t) for i, t in enumerate([5, None, 100000005, 200000006, 400000000], 1)]
        timing = dict(intervals=2, elapsedNs=200000001, maxGapMs=100.000001, over100ms=1)
        result = delivery_window(pictures, 300000000, timing)
        self.assertEqual(result, dict(deliveries=3, drainDeliveries=1, longestGapNs=100000001,
                                      fromOutput=3, toOutput=4))
        for k, v in (("intervals", 1), ("intervals", 4), ("elapsedNs", 200000000),
                     ("maxGapMs", 100.0), ("over100ms", 2)):
            with self.assertRaises(AssertionError):
                delivery_window(pictures, 300000000, dict(timing, **{k: v}))
        for last in (200000005, 400000001):
            with self.assertRaises(AssertionError):
                delivery_window(pictures, last, timing)

    def test_reordered_repeated_pixels_across_batch_boundary_and_drain(self):
        rows, sent, mapping, report = fixture()
        with TemporaryDirectory() as tmp, patch("video_full_latency.mapped_replay", return_value=(mapping, "a"*64)):
            verify_full_replay(ReplayCapture(), range(34), rows, sent, Path(tmp), report)
            data = json.loads((Path(tmp) / "full-latency.json").read_bytes())
            self.assertEqual([data[i]["durationNs"] for i in (0, 1, 30, 32, 33)], [20, None, 40, 0, 20])
            self.assertEqual(report["undeliveredPictures"]["prefix"], [dict(index=2, reason="pendingReplaced")])
            self.assertEqual(report["verifiedDisplayWindow"]["drainDeliveries"], 2)
            self.assertEqual(report["fullLatency"]["p95Ns"], 40)
            self.assertTrue(report["fullLatency"]["passed"])

    def test_report_every_failed_threshold_without_masking_the_latency(self):
        report = dict(sentFrames=60, sendOver100ms=1, sendMaxGapMs=100.001,
                      displayWhileReceiving=dict(intervals=52, elapsedNs=1_000_000_000, over100ms=1),
                      fullLatency=latency_statistics(results([100_000_001] * 60)))
        with self.assertRaises(AssertionError):
            check_pacing(report)
        self.assertEqual(set(report["failedChecks"]), {"coverage", "sendGap", "displayGap", "displayRate", "latency"})
        report.update(sendOver100ms=0, displayWhileReceiving=dict(intervals=55, elapsedNs=1_000_000_000, over100ms=0))
        with self.assertRaisesRegex(AssertionError, "within 100 ms"):
            check_pacing(report)
        self.assertEqual(report["failedChecks"], ["latency"])
        report["fullLatency"] = latency_statistics(results([100_000_000] * 60))
        check_pacing(report)
        self.assertEqual(report["failedChecks"], [])

    def test_wrong_tail_frame_sender_and_negative_mapped_duration(self):
        for change in ("wrong-pixels", "truncated", "negative"):
            rows, sent, mapping, report = fixture()
            with self.subTest(change=change), TemporaryDirectory() as tmp, \
                    patch("video_full_latency.mapped_replay", return_value=(mapping, "a"*64)):
                if change == "wrong-pixels":
                    mapping[-1]["pixelSha256"] = "f"*64
                elif change == "truncated":
                    sent.pop()
                else:
                    item = json.loads(rows[32]["detail"])
                    self.assertEqual(item["index"], 31)
                    rows[32] = record("decode_frame", dict(item, presentedNs=329))
                with self.assertRaises(AssertionError):
                    verify_full_replay(ReplayCapture(), range(34), rows, sent, Path(tmp), report)
                if change == "negative":
                    self.assertEqual(report["fullLatency"]["unknown"], 1)
                    self.assertIsNone(report["fullLatency"]["p95Ns"])
                    self.assertFalse(report["fullLatency"]["passed"])
