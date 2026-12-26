"""Handwritten receive sessions. Input 2 is output 4, even across a wire-ID wrap."""
import json
import unittest

from video_frame_latency import measure_reception, measure_sessions, receptions


def record(event, detail=None):
    return dict(event="video." + event, detail=json.dumps(detail))


def fixture(times=(11, 33, None, 61), base=0):
    pixels = [letter * 64 for letter in ("abcd" if not base else "ef01")]
    compressed = [letter * 64 for letter in ("1234" if not base else "5678")]
    mapping, sent, samples = [], [], []
    for i, (wire, out) in enumerate(zip([65534, 65535, 0, 1], [1, 4, 2, 3]), 1):
        mapping.append(dict(inputIndex=i, replayFrameId=wire, offset=(i - 1) * 2, size=2,
                            encodedSha256=compressed[i - 1], outputIndex=out, pixelSha256=pixels[out - 1]))
        sent.append(dict(index=i, frameId=wire, bytes=2, sha256=compressed[i - 1]))
        samples.append(dict(sent[-1], assembledNs=base + 10 * i))
    pictures = [dict(index=i, width=1920, height=1080, sha256=pixels[i - 1],
                     presentedNs=None if t is None else base + t) for i, t in enumerate(times, 1)]
    missed = times.count(None)
    queue = dict(accepted=4, decoded=4, delivered=4 - missed, undelivered=missed, rejected=0,
                 clearedOnStop=0, clearedOnError=0, firstRejection=None, peakFrames=1, peakBytes=2)
    rows = [record("bound"), record("assembly_summary"), record("stopped"), record("input_samples", samples),
            *(record("decode_frame", p) for p in pictures), record("decode_queue", queue),
            record("display_timing", dict(intervals=0)), record("decode_summary")]
    return rows, mapping, sent


class VideoFrameLatencyTest(unittest.TestCase):
    def test_order_is_not_the_wire_id_or_equal_index(self):
        result = measure_reception(*fixture())
        self.assertEqual([r["outputIndex"] for r in result], [1, 4, 2, 3])
        self.assertEqual([r["durationNs"] for r in result], [1, 41, 3, None])
        self.assertEqual(result[-1]["status"], "undelivered")
        self.assertIsNone(result[-1]["presentedNs"])
        self.assertTrue(result[-1]["reason"])

    def test_known_zero_and_full_drain_are_distinct_from_null(self):
        result = measure_reception(*fixture((10, 30, 40, 1_000_000_000)))
        self.assertEqual([r["durationNs"] for r in result], [0, 999_999_980, 0, 0])
        self.assertEqual([r["status"] for r in measure_reception(*fixture((None,) * 4))], ["undelivered"] * 4)

    def assert_unknown(self, *args):
        result = measure_reception(*args)
        bad = [r for r in result if r["status"] == "unknown"]
        self.assertTrue(bad, result)
        self.assertTrue(all(r["reason"] and r["durationNs"] is None for r in bad))

    def test_negative_only_after_correct_b_picture_lookup(self):
        result = measure_reception(*fixture((11, 29, 42, 60)))
        self.assertEqual(result[2]["status"], "unknown")
        self.assertIn("precedes", result[2]["reason"])
        self.assertIsNone(result[2]["durationNs"])
        self.assertEqual(result[1]["durationNs"], 40)

    def test_reopen_restarts_time_and_cannot_borrow_other_frames(self):
        old, old_map, old_sent = fixture(base=1000)
        new, new_map, new_sent = fixture()
        a, b = receptions(old + [dict(event="session.state")] + new, 2)
        self.assertEqual(measure_reception(a, old_map, old_sent)[0]["durationNs"], 1)
        self.assertEqual(measure_reception(b, new_map, new_sent)[0]["durationNs"], 1)
        self.assert_unknown(b, old_map, old_sent)
        self.assert_unknown(a, new_map, old_sent)
        self.assert_unknown(a[:5] + [b[5]] + a[6:], old_map, old_sent)
        for rows in (old[1:] + new, old[:-1] + new, old + new[:-1], old + new + old,
                     old + new[6:7] + new, new):
            with self.assertRaises(AssertionError):
                receptions(rows, 2)

    def test_broken_boundary_or_missing_send_still_reports_every_reference(self):
        old, old_map, old_sent = fixture(base=1000)
        new, new_map, new_sent = fixture()
        for rows, sent in ((old + new[1:], [old_sent, new_sent]), (old + new, [old_sent])):
            result = measure_sessions(rows, [old_map, new_map], sent)
            self.assertEqual([len(group) for group in result], [4, 4])
            for group in result:
                for item in group:
                    self.assertIn("boundary", item["reason"])
                    self.assertEqual(item["status"], "unknown")
                    self.assertIsNone(item["durationNs"])
        self.assertEqual(len(measure_reception(old, old_map, [])), 4)

    def test_incomplete_duplicate_and_swapped_records(self):
        rows, mapping, sent = fixture()
        for i in range(len(rows)):
            with self.subTest(i=i):
                self.assert_unknown(rows[:i] + rows[i + 1:], mapping, sent)
                self.assert_unknown(rows[:i + 1] + rows[i:], mapping, sent)
        rows[4], rows[5] = rows[5], rows[4]
        self.assert_unknown(rows, mapping, sent)

    def test_inconsistent_inputs_pixels_or_totals(self):
        for idx, field, value in ((3, "assembledNs", 9), (3, "assembledNs", None), (3, "bytes", 3),
                                  (3, "frameId", 0), (3, "sha256", "0" * 64), (3, "index", 1),
                                  (5, "width", 3840), (5, "presentedNs", 10), (5, "presentedNs", True),
                                  (5, "sha256", "a" * 64), (5, "sha256", "9" * 64), (5, "index", 1),
                                  (8, "accepted", 5), (8, "delivered", 4), (8, "rejected", 1),
                                  (8, "clearedOnStop", 1), (9, "intervals", 3)):
            with self.subTest(idx=idx, key=field, value=value):
                rows, mapping, sent = fixture()
                detail = json.loads(rows[idx]["detail"])
                target = detail[1] if idx == 3 else detail
                if value is None:
                    del target[field]
                else:
                    target[field] = value
                rows[idx]["detail"] = json.dumps(detail)
                self.assert_unknown(rows, mapping, sent)
        rows, mapping, sent = fixture()
        missing = json.loads(rows[6]["detail"])
        del missing["presentedNs"]
        rows[6]["detail"] = json.dumps(missing)
        self.assert_unknown(rows, mapping, sent)

    def test_map_is_a_bijection_and_ranges_are_verified(self):
        for key, value in (("inputIndex", 1), ("outputIndex", 1), ("outputIndex", 0), ("outputIndex", True),
                           ("offset", 3), ("size", 1), ("replayFrameId", 0),
                           ("encodedSha256", "f" * 64), ("pixelSha256", "a" * 64)):
            rows, mapping, sent = fixture()
            mapping[1][key] = value
            with self.subTest(key=key):
                self.assert_unknown(rows, mapping, sent)
        rows, mapping, sent = fixture()
        self.assert_unknown(rows, mapping[1:], sent)
        self.assert_unknown(rows, mapping, sent[::-1])
