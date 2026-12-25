"""Exact 1080p60 pacing checks without a sender, a window or sleeps."""
import unittest

from check_simulated_video_pacing import check_pacing


def sample(intervals=55, elapsed_ns=1_000_000_000):
    return {"sentFrames": 60, "sendOver100ms": 0, "sendMaxGapMs": 20,
            "displayWhileReceiving": {"intervals": intervals, "elapsedNs": elapsed_ns,
                                      "maxGapMs": 20, "over100ms": 0}}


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
