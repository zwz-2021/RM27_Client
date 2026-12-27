"""Independent batch boundaries and deliberately broken replay logs."""
import json
import unittest

from video_replay_samples import read_replay


def record(kind, data):
    return dict(event="video." + kind, detail=json.dumps(data, separators=(",", ":")))


def trace(n, m):
    sent = [dict(index=i, frameId=(i + 65533) % 65536, bytes=2, sha256=f"{i:064x}") for i in range(1, n + 1)]
    inputs = [dict(item, assembledNs=item["index"] * 10) for item in sent[:4096]]
    frames = [dict(index=i, width=32, height=32, sha256=f"{i:064x}", presentedNs=i * 10 + 50 if i % 2 else None)
              for i in range(1, min(m, 4096) + 1)]
    rows = [record("input_samples", inputs[:32]), *(record("decode_frame", item) for item in frames[:32])]
    for i in range(32, 4096, 32):
        if inputs[i:i + 32]:
            rows.append(record("replay_inputs", inputs[i:i + 32]))
        if frames[i:i + 32]:
            rows.append(record("replay_frames", frames[i:i + 32]))
    def missed(i):
        return dict(index=i, reason="pendingStopped" if i == m else "pendingReplaced")

    rows.append(record("replay_undelivered", dict(
        limitPerRange=32, prefix=[missed(i) for i in range(2, min(m, 64) + 1, 2)],
        tail=[missed(i) for i in range(4098, min(m, 4160) + 1, 2)],
        omittedPrefix=max(0, min(m, 4096) // 2 - 32), omittedTail=max(0, (m - 4096) // 2 - 32))))
    rows.append(record("replay_trace", dict(limit=4096, inputs=len(inputs), pictures=len(frames),
                                            omittedInputs=n - len(inputs), omittedPictures=m - len(frames))))
    rows.append(record("decode_queue", dict(accepted=n, decoded=m, delivered=m - m // 2, undelivered=m // 2)))
    # Odd outputs reach the sink, with a fixed delay. Keep any drain outside the timing window.
    window = list(range(1, min(n - 5, m) + 1, 2))
    intervals = max(0, len(window) - 1)
    pair = dict(interval=1, fromOutput=1, toOutput=3, fromNs=60, toNs=80) if intervals else None
    rows.append(record("display_timing", dict(intervals=intervals, over100ms=0, elapsedNs=intervals * 20,
                                               maxGapMs=0.000020 if intervals else 0, longest=pair,
                                               lastNs=window[-1] * 10 + 50 if window else None)))
    return rows, sent


class ReplaySamplesTest(unittest.TestCase):
    def test_independent_counts_from_zero_to_overflow(self):
        for n, m in [(0, 0), (32, 32), (33, 32), (32, 33), (65, 0), (65, 34),
                     (4095, 4096), (4096, 4096), (4097, 4100)]:
            with self.subTest(inputs=n, pictures=m):
                rows, sent = trace(n, m)
                inputs, frames, counts = read_replay(rows, sent)
                self.assertEqual((len(inputs), len(frames)), (min(n, 4096), min(m, 4096)))
                self.assertEqual((counts["omittedInputs"], counts["omittedPictures"]),
                                 (max(n - 4096, 0), max(m - 4096, 0)))
                self.assertEqual([f["presentedNs"] for f in frames],
                                 [i * 10 + 50 if i % 2 else None for i in range(1, min(4096, m) + 1)])

    def test_reject_incomplete_duplicate_swapped_or_oversized_batches(self):
        rows, sent = trace(65, 65)
        for changed in (rows[:33] + rows[34:], rows[:-3] + rows[-2:], rows[:34] + rows[33:],
                        rows[:-2] + [rows[33]] + rows[-2:], rows[:33] + rows[33:35][::-1] + rows[35:],
                        rows + [record("replay_unknown", [])]):
            with self.assertRaises(AssertionError):
                read_replay(changed, sent)
        for position in (33, 34, 35, 36, 37, 38):
            with self.assertRaises(AssertionError):
                read_replay(rows[:position] + [dict(rows[position], extra="x"*8192)] + rows[position+1:], sent)

    def test_reject_wrong_shape_time_order_pixels_and_null_counts(self):
        for position, change in [(33, {"assembledNs": 0}), (33, {"index": 32}), (33, {"bytes": False}),
                                 (33, {"sha256": "f"*64}), (33, {"ip": "127.0.0.1"}),
                                 (34, {"index": 34}), (34, {"presentedNs": 0}), (34, {"width": 0}),
                                 (34, {"presentedNs": None}), (34, {"sha256": "x"*64}),
                                 (34, {"presentedNs": True}), (34, {"port": 1})]:
            rows, sent = trace(65, 65)
            items = json.loads(rows[position]["detail"])
            items[0].update(change)
            rows[position]["detail"] = json.dumps(items)
            with self.subTest(position=position, change=change), self.assertRaises(AssertionError):
                read_replay(rows, sent)
        for mutation in ("drop", "duplicate", "missingTime"):
            rows, sent = trace(65, 65)
            data = json.loads(rows[34]["detail"])
            if mutation == "missingTime":
                del data[0]["presentedNs"]
            elif mutation == "drop":
                data.pop()
            else:
                data.append(data[-1])
            rows[34]["detail"] = json.dumps(data)
            with self.assertRaises(AssertionError):
                read_replay(rows, sent)

    def test_omissions_are_required_for_live_logs_and_separately_bounded(self):
        rows, sent = trace(4200, 4200)
        _, _, counts = read_replay(rows, sent)
        data = counts["undelivered"]
        self.assertEqual([v["index"] for v in data["prefix"]], list(range(2, 65, 2)))
        self.assertEqual([v["index"] for v in data["tail"]], list(range(4098, 4161, 2)))
        self.assertEqual((data["omittedPrefix"], data["omittedTail"]), (2016, 20))
        previous = rows[:-1] + [record("display_timing", dict(
            intervals=2097, elapsedNs=41940, maxGapMs=0.00002, over100ms=0))]
        with self.assertRaises(AssertionError):
            read_replay(previous, sent)
        self.assertIn("undelivered", read_replay(previous, sent, allow_legacy=True)[2])
        old = previous[:-4] + previous[-3:]
        with self.assertRaises(AssertionError):
            read_replay(old, sent)
        self.assertNotIn("undelivered", read_replay(old, sent, allow_legacy=True)[2])
        for bad in (rows + [rows[-4]], rows[:-4] + [rows[-3], rows[-4]] + rows[-2:],
                    rows[:-4] + [dict(rows[-4], extra="x"*8192)] + rows[-3:]):
            with self.assertRaises(AssertionError):
                read_replay(bad, sent, allow_legacy=True)

    def test_reject_invalid_indices_reasons_and_counts(self):
        rows, sent = trace(4100, 4100)
        data = json.loads(rows[-4]["detail"])
        for group, pos, change in [
                ("prefix", 0, dict(index=True)), ("prefix", 1, dict(index=3)),
                ("prefix", 0, dict(reason="currentStopped")), ("prefix", 0, dict(reason="unknown")),
                ("tail", 0, dict(index=4096)), ("tail", 0, dict(index=4100)),
                ("tail", 1, dict(index=4098)), ("tail", 1, dict(index=4101)),
                ("tail", 1, dict(reason="pendingReplaced")), ("tail", 0, dict(reason="pendingStopped")),
                ("tail", 0, dict(extra=1)), ("tail", 0, dict(reason="currentStopped"))]:
            with self.subTest(group=group, pos=pos, change=change), self.assertRaises(AssertionError):
                broken = json.loads(rows[-4]["detail"])
                broken[group][pos].update(change)
                read_replay(rows[:-4] + [record("replay_undelivered", broken)] + rows[-3:], sent)
        for change in (dict(omittedTail=True), dict(omittedPrefix=0), dict(limitPerRange=32.0), dict(extra=1),
                       dict(prefix=[]), dict(tail=data["tail"][::-1]), dict(omittedTail=2), dict(tail=[])):
            with self.subTest(change=change), self.assertRaises(AssertionError):
                broken = record("replay_undelivered", dict(data, **change))
                read_replay(rows[:-4] + [broken] + rows[-3:], sent, allow_legacy=True)

    def test_stop_with_a_current_and_pending_picture(self):
        rows, sent = trace(4096, 4099)
        data = json.loads(rows[-4]["detail"])
        data["tail"] = [dict(index=4097, reason="currentStopped"), dict(index=4098, reason="pendingReplaced"),
                        dict(index=4099, reason="pendingStopped")]
        rows[-2] = record("decode_queue", dict(accepted=4096, decoded=4099, delivered=2048, undelivered=2051))
        rows[-4] = record("replay_undelivered", data)
        self.assertEqual(read_replay(rows, sent)[2]["undelivered"], data)
        for bad in ("currentStopped", "currentReplaced"):
            data["tail"][1]["reason"] = bad
            rows[-4] = record("replay_undelivered", data)
            with self.assertRaises(AssertionError):
                read_replay(rows, sent)

    def test_reject_forged_omissions_and_truncated_sender(self):
        for key, value in (("limit", 8192), ("pictures", 65.0), ("inputs", 63),
                           ("omittedInputs", False), ("omittedPictures", 1)):
            rows, sent = trace(65, 65)
            rows[-3]["detail"] = json.dumps(dict(json.loads(rows[-3]["detail"]), **{key: value}))
            with self.subTest(key=key), self.assertRaises(AssertionError):
                read_replay(rows, sent)
        rows, sent = trace(4097, 33)
        with self.assertRaises(AssertionError):
            read_replay(rows, sent[:4096])
