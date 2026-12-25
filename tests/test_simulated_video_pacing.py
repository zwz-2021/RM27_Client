"""Exact 1080p60 pacing checks without a sender, a window or sleeps."""
import unittest

from check_simulated_video_pacing import check_decode_queue, check_pacing


def sample(intervals=55, elapsed_ns=1_000_000_000):
    return {"sentFrames": 60, "sendOver100ms": 0, "sendMaxGapMs": 20,
            "displayWhileReceiving": {"intervals": intervals, "elapsedNs": elapsed_ns,
                                      "maxGapMs": 20, "over100ms": 0}}


class DecodeQueueTest(unittest.TestCase):
    def setUp(self):
        self.report = sample()
        self.queue = {"accepted": 60, "rejected": 0, "firstRejection": None, "peakFrames": 32,
                      "peakBytes": 4 * 1024 * 1024, "clearedOnError": 0, "clearedOnStop": 0,
                      "decoded": 60, "delivered": 58, "undelivered": 2}
        self.report.update(decodeQueue=self.queue, maxFrameBytes=128 * 1024)

    def test_drain_can_deliver_more_pictures_than_in_timing_window(self):
        check_decode_queue(self.report)

    def test_require_lossless_input_and_consistent_output(self):
        for key, value in (("rejected", 1), ("firstRejection", {}), ("clearedOnError", 1), ("clearedOnStop", 1),
                           ("accepted", 59), ("decoded", 59), ("undelivered", 1), ("undelivered", True)):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                check_decode_queue({**self.report, "decodeQueue": {**self.queue, key: value}})
        self.queue.update(delivered=55, undelivered=5)
        with self.assertRaises(AssertionError):
            check_decode_queue(self.report)

    def test_require_both_peaks_inside_budget(self):
        for key, value in (("peakFrames", 0), ("peakFrames", 33), ("peakBytes", 4 * 1024 * 1024 + 1),
                           ("peakBytes", self.report["maxFrameBytes"] - 1)):
            with self.subTest(key=key, value=value), self.assertRaises(AssertionError):
                check_decode_queue({**self.report, "decodeQueue": {**self.queue, key: value}})


class DisplayPacingTest(unittest.TestCase):
    def test_exact_threshold(self):
        report = sample()
        check_pacing(report)
        self.assertEqual(report["displayAverageFps"], 55)
        self.assertEqual(report["displayIntervalCoverage"], 0.9167)

    def test_one_nanosecond_either_side(self):
        above = sample(elapsed_ns=999_999_999)
        check_pacing(above)
        self.assertGreater(above["displayAverageFps"], 55)
        below = sample(elapsed_ns=1_000_000_001)
        with self.assertRaisesRegex(AssertionError, "below 55 fps"):
            check_pacing(below)
        self.assertLess(below["displayAverageFps"], 55)

    def test_coverage_alone_does_not_meet_rate(self):
        report = sample(54)
        with self.assertRaisesRegex(AssertionError, "below 55 fps"):
            check_pacing(report)
        self.assertEqual(report["displayIntervalCoverage"], 0.9)
        self.assertEqual(report["displayAverageFps"], 54)

    def test_missing_or_impossible_samples_have_no_rate(self):
        for key, values in (("intervals", (0, -1, 60, 61, True, 55.0, None)),
                            ("elapsedNs", (0, -1, False, 1e9, None))):
            for value in values:
                with self.subTest(key=key, value=value):
                    report = sample()
                    if value is None:
                        del report["displayWhileReceiving"][key]
                    else:
                        report["displayWhileReceiving"][key] = value
                    with self.assertRaises(AssertionError):
                        check_pacing(report)
                    self.assertNotIn("displayAverageFps", report)

    def test_fast_delivery_does_not_excuse_low_coverage(self):
        report = sample(53, 900_000_000)
        with self.assertRaisesRegex(AssertionError, "less than 90%"):
            check_pacing(report)
        self.assertGreater(report["displayAverageFps"], 55)

    def test_long_gaps_still_fail_independently(self):
        for sender in (True, False):
            with self.subTest(sender=sender):
                report = sample()
                if sender:
                    report.update(sendOver100ms=1, sendMaxGapMs=101)
                else:
                    report["displayWhileReceiving"].update(over100ms=1, maxGapMs=101)
                with self.assertRaisesRegex(AssertionError, "Sender stalled" if sender else "Display stalled"):
                    check_pacing(report)
                self.assertEqual(report["displayAverageFps"], 55)


if __name__ == "__main__":
    unittest.main()
