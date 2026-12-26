"""Independent UDP budget and reception boundary oracles for the assembly trace."""
import json
import unittest

from test_video_frame_latency import fixture, record
from video_assembly_peaks import check_assembly_peaks, check_serial_peaks
from video_frame_latency import measure_reception


def rows(peaks):
    return [record("bound"), record("assembly_summary"), record("assembly_peaks", peaks), record("stopped")]


EMPTY = dict(frameBytes=0, frameFragments=0, pendingFrames=0, bufferedBytes=0, bufferedFragments=0)
SINGLE = dict(frameBytes=2, frameFragments=1, pendingFrames=1, bufferedBytes=2, bufferedFragments=1)
MULTI = dict(frameBytes=2097152, frameFragments=4096, pendingFrames=8, bufferedBytes=4194304, bufferedFragments=8192)


class AssemblyPeaksTest(unittest.TestCase):
    def test_empty_single_and_independent_high_water_marks(self):
        for expected in (EMPTY, SINGLE, MULTI,
                         dict(frameBytes=1392, frameFragments=2, pendingFrames=2, bufferedBytes=1392,
                              bufferedFragments=3)):
            self.assertEqual(check_assembly_peaks(rows(expected), expected), expected)
        for size, parts in ((1, 1), (1392, 1), (1393, 2), (2097152, 1507)):
            peaks = dict(SINGLE, frameBytes=size, frameFragments=parts, bufferedBytes=size, bufferedFragments=parts)
            self.assertEqual(check_serial_peaks(rows(peaks), size, parts), peaks)

    def test_missing_duplicate_misplaced_and_cross_reception(self):
        a, b, c, d = rows(SINGLE)
        for damaged in ([], [a, b, d], [b, c, d], [a, b, c, c, d], [a, b, d, c], [a, b, c],
                        [a, c, b, d], [a, b, c, d, c], rows(EMPTY) + rows(SINGLE)):
            with self.assertRaises(AssertionError):
                check_assembly_peaks(damaged, SINGLE)
        with self.assertRaises(AssertionError):
            check_assembly_peaks(rows(EMPTY), SINGLE)

    def test_strict_payload_shape_types_and_limits(self):
        def reject(data):
            with self.assertRaises(AssertionError):
                check_assembly_peaks(rows(data), data)

        for name, maximum in MULTI.items():
            for bad in (-1, True, None, str(maximum), float(maximum), maximum + 1):
                reject(dict(MULTI, **{name: bad}))
            reject({k: v for k, v in MULTI.items() if k != name})
            reject(dict(EMPTY, **{name: 1}))
        for other in ([], None, dict(SINGLE, sourceAddress="127.0.0.1"), dict(SINGLE, frameBytes=1393),
                      dict(SINGLE, bufferedBytes=1), dict(SINGLE, bufferedBytes=3),
                      dict(SINGLE, pendingFrames=2), dict(SINGLE, bufferedFragments=2),
                      dict(SINGLE, frameFragments=2), dict(SINGLE, frameBytes=1, frameFragments=2)):
            reject(other)
        for detail in ('{"frameBytes":2,' + json.dumps(SINGLE)[1:], "{", None, " " * 256 + json.dumps(SINGLE)):
            broken = rows(SINGLE)
            broken[2]["detail"] = detail
            with self.assertRaises((AssertionError, ValueError)):
                check_assembly_peaks(broken, SINGLE)

    def test_wrong_serial_count_and_nonserial_peak(self):
        for size, parts in ((0, 0), (1392, 2), (1393, 1), (2, True), (2.0, 1), (1, 1)):
            with self.assertRaises(AssertionError):
                check_serial_peaks(rows(SINGLE), size, parts)
        with self.assertRaises(AssertionError):
            check_serial_peaks(rows(dict(SINGLE, pendingFrames=2, bufferedFragments=2)), 2, 1)

    def test_old_latency_record_has_no_peaks_and_new_corrupt_record_is_unknown(self):
        trace, mapping, sent = fixture()
        old = measure_reception(trace, mapping, sent)
        trace.insert(2, record("assembly_peaks", SINGLE))
        self.assertEqual(measure_reception(trace, mapping, sent), old)
        trace[2] = record("assembly_peaks", EMPTY)
        self.assertTrue(all(r["status"] == "unknown" and r["durationNs"] is None
                            for r in measure_reception(trace, mapping, sent)))


if __name__ == "__main__":
    unittest.main()
