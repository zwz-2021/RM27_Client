"""Sampled Qt deliveries can skip pictures and restart at a new receive session."""
from copy import deepcopy
import json
import unittest

from video_delivery_samples import check_deliveries


def record(event, detail):
    return dict(event="video." + event, detail=json.dumps(detail))


def session(times, *, more=0, missed=0):
    inputs = [dict(assembledNs=10), dict(assembledNs=70)]
    frames = [dict(index=i, width=32, height=32, sha256="a" * 64, presentedNs=t)
              for i, t in enumerate(times, 1)]
    decoded = len(times) + more
    skipped = times.count(None) + missed
    return [record("input_samples", inputs), *(record("decode_frame", f) for f in frames),
            record("decode_queue", dict(decoded=decoded, delivered=decoded - skipped, undelivered=skipped))]


class VideoDeliveryTest(unittest.TestCase):
    def test_missing_picture_is_explicit_and_time_restarts(self):
        rows = session([None, 40, 100]) + session([10, None, 10]) + session([])
        groups = check_deliveries(rows)
        self.assertEqual([[f["presentedNs"] for f in group] for group in groups],
                         [[None, 40, 100], [10, None, 10], []])

    def test_invalid_time_order_count_and_session_boundary(self):
        good = session([20, None, 40])
        for rows in (session([9]), session([20, None, 19]), session([True]), session([13.0]),
                     good[1:], good[:-1], good[:2] + good[3:], good + good[1:], good[:2] + good,
                     session([20, None], more=1), session([10] * 33)):
            with self.subTest(rows=len(rows)), self.assertRaises(AssertionError):
                check_deliveries(rows)

    def test_no_missing_or_extra_fields_and_no_silent_renumbering(self):
        rows = session([20, None])
        for key, value in (("presentedNs", None), ("index", 1), ("sha256", "g" * 64),
                           ("width", True), ("height", -1), ("port", 3334)):
            changed = deepcopy(rows)
            item = json.loads(changed[2]["detail"])
            if value is None:
                del item[key]
            else:
                item[key] = value
            changed[2] = record("decode_frame", item)
            with self.subTest(key=key), self.assertRaises(AssertionError):
                check_deliveries(changed)
        rows[1]["extra"] = "x" * 512
        with self.assertRaises(AssertionError):
            check_deliveries(rows)

    def test_totals_outside_the_prefix_are_not_assigned_to_samples(self):
        times = [None, 15] * 16
        rows = session(times, more=7, missed=2)
        self.assertEqual(len(check_deliveries(rows)[0]), 32)
        for decoded, delivered, skipped in ((39, 24, 15), (39, 15, 24), (39, 20, 18), (39, 21.0, 18)):
            rows[-1] = record("decode_queue", dict(decoded=decoded, delivered=delivered, undelivered=skipped))
            with self.subTest(delivered=delivered), self.assertRaises(AssertionError):
                check_deliveries(rows)
