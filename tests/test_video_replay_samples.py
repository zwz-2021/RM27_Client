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
    rows.append(record("replay_trace", dict(limit=4096, inputs=len(inputs), pictures=len(frames),
                                            omittedInputs=n - len(inputs), omittedPictures=m - len(frames))))
    rows.append(record("decode_queue", dict(accepted=n, decoded=m, delivered=m - m // 2, undelivered=m // 2)))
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
        for changed in (rows[:33] + rows[34:], rows[:-2] + rows[-1:], rows[:34] + rows[33:],
                        rows[:-1] + [rows[33]] + rows[-1:], rows[:33] + rows[33:35][::-1] + rows[35:],
                        rows + [record("replay_unknown", [])]):
            with self.assertRaises(AssertionError):
                read_replay(changed, sent)
        for position in (33, 34, 35, 36, 37):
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

    def test_reject_forged_omissions_and_truncated_sender(self):
        for key, value in (("limit", 8192), ("pictures", 65.0), ("inputs", 63),
                           ("omittedInputs", False), ("omittedPictures", 1)):
            rows, sent = trace(65, 65)
            rows[-2]["detail"] = json.dumps(dict(json.loads(rows[-2]["detail"]), **{key: value}))
            with self.subTest(key=key), self.assertRaises(AssertionError):
                read_replay(rows, sent)
        rows, sent = trace(4097, 33)
        with self.assertRaises(AssertionError):
            read_replay(rows, sent[:4096])
