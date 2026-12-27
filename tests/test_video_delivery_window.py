"""Independent receiving-window samples, including omissions and a later drain."""
import json
import unittest

from video_delivery_window import check_timing


def verify(timing, times, *, decoded=None, delivered=None, tail=(), omitted=0, cutoff=None, legacy=False, extra=0):
    row = dict(detail=json.dumps(timing), padding=" " * extra)
    pictures = [dict(index=i, presentedNs=t) for i, t in enumerate(times, 1)]
    queue = dict(decoded=len(times) if decoded is None else decoded,
                 delivered=sum(t is not None for t in times) if delivered is None else delivered)
    misses = dict(tail=[dict(index=i) for i in tail], omittedTail=omitted)
    check_timing(row, pictures, queue, misses, cutoff, allow_legacy=legacy)


def pair(k, a, b, start, end):
    return dict(interval=k, fromOutput=a, toOutput=b, fromNs=start, toNs=end)


class DisplayTimingTest(unittest.TestCase):
    def test_zero_one_and_two_at_equal_times(self):
        base = dict(intervals=0, elapsedNs=0, maxGapMs=0, over100ms=0)
        empty = dict(base, lastNs=None, longest=None)
        verify(empty, [])
        verify(empty, [None, 20], cutoff=10)
        verify(dict(empty, lastNs=10), [None, 10, 100], cutoff=19)
        same = dict(base, intervals=2, lastNs=10, longest=pair(1, 1, 3, 10, 10))
        verify(same, [10, None, 10, 10])
        for value in (dict(empty, lastNs=10), dict(empty, intervals=1), dict(empty, longest=pair(1, 1, 2, 1, 1))):
            with self.assertRaises(AssertionError):
                verify(value, [])
        with self.assertRaises(AssertionError):
            verify(dict(same, longest=pair(2, 3, 4, 10, 10)), [10, None, 10, 10])

    def test_first_maximum_replacements_and_larger_drain(self):
        times = [100, None, 100_000_100, 200_000_101, 300_000_102, 500_000_102]
        p = pair(2, 3, 4, times[2], times[3])
        data = dict(intervals=3, elapsedNs=300_000_002, maxGapMs=100.000001, over100ms=2,
                    lastNs=times[4], longest=p)
        verify(data, times, cutoff=times[4])
        for change in (dict(intervals=True), dict(intervals=4), dict(elapsedNs=300_000_003), dict(over100ms=1),
                       dict(maxGapMs=100), dict(lastNs=True), dict(lastNs=times[4] + 1), dict(extra=None),
                       dict(longest=None), dict(longest=pair(3, 4, 5, times[3], times[4]))):
            with self.subTest(change=change), self.assertRaises(AssertionError):
                verify(dict(data, **change), times)
        for key, value in (("fromOutput", 2), ("toOutput", 5), ("toNs", 0), ("interval", True), ("fromNs", 9),
                           ("toOutput", 4.0), ("interval", 0), ("extra", 1)):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                verify(dict(data, longest=dict(p, **{key: value})), times)
        for args in (dict(cutoff=times[4] - 1), dict(cutoff=times[5] + 1), dict(extra=512)):
            with self.assertRaises(AssertionError):
                verify(data, times, **args)

    def test_unsampled_tail_and_boundary(self):
        # Outputs 2, 5 and 7 are lost. 8 comes immediately after 6 at the sink.
        options = dict(decoded=10, delivered=7, tail=(5, 7))
        times = [10, None, 20, 30]
        data = dict(intervals=5, elapsedNs=100, maxGapMs=0.000050, over100ms=0,
                    lastNs=110, longest=pair(4, 6, 8, 45, 95))
        verify(data, times, **options)
        verify(dict(data, longest=pair(3, 4, 6, 30, 80)), times, **options)
        for p in (pair(4, 5, 8, 45, 95), pair(4, 6, 9, 45, 95), pair(4, 6, 7, 45, 95),
                  pair(4, 6, 8, 29, 79), pair(4, 6, 8, 61, 111), pair(5, 6, 8, 60, 110),
                  pair(7, 8, 9, 60, 110), pair(1, 1, 3, 10, 60)):
            with self.subTest(pair=p), self.assertRaises(AssertionError):
                verify(dict(data, longest=p), times, **options)
        # After the retained misses there is only a count. A possible rank
        # must not require a missing picture between adjacent output indices.
        verify(data, times, decoded=10, delivered=7, tail=(5,), omitted=1)
        with self.assertRaises(AssertionError):
            verify(dict(data, longest=pair(3, 4, 6, 30, 80)), times, decoded=10, delivered=7,
                   tail=(6,), omitted=1)

    def test_old_log_only_for_reference_reconstruction(self):
        old = dict(intervals=0, elapsedNs=0, maxGapMs=0, over100ms=0)
        verify(old, [], legacy=True)
        with self.assertRaises(AssertionError):
            verify(old, [])
        with self.assertRaises(AssertionError):
            verify(dict(old, longest=None), [], legacy=True)
