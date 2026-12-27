"""Synthetic replay records independent of the Qt packer."""
import base64
import hashlib
import json
from unittest import TestCase

from video_timeline import read_timeline, read_times


def row(name, data):
    return dict(event="video." + name, detail=json.dumps(data, separators=(",", ":")))


def pack(name, content, times, is_picture):
    records = []
    for start in range(0, len(times), 1024):
        part = times[start:start + 1024]
        base = next((t for t in part if t is not None), 0)
        raw = b"".join(b"\xff" * 5 if t is None else (t - base).to_bytes(5, "big") for t in part)
        digest = hashlib.sha256(b"P" if is_picture else b"I")
        for i, t in enumerate(part, start + 1):
            a, b, sha = content[i - 1]
            for number in (i, a, b):
                digest.update(number.to_bytes(4, "big"))
            digest.update((-1 if t is None else t).to_bytes(8, "big", signed=True))
            digest.update(bytes.fromhex(sha))
        records.append(row(name, dict(first=start + 1, baseNs=base, offsets=base64.b64encode(raw).decode(),
                                      sha256=digest.hexdigest())))
    return records


def fixture(n, missing=(), *, first_id=65534, width=32, height=32):
    sent = [dict(index=i, frameId=(first_id + i - 1) % 65536, bytes=17, sha256=f"{i:064x}") for i in range(1, n + 1)]
    pixels = [f"{i % 900:064x}" for i in range(n)]
    assembled = [(i + 1) * 16666667 for i in range(n)]
    delivered = [None if i + 1 in missing else t + 33333334 for i, t in enumerate(assembled)]
    received = [(i, t) for i, t in enumerate(delivered, 1) if t is not None and t <= assembled[-1]]
    gaps = [b[1] - a[1] for a, b in zip(received, received[1:])]
    pair = None
    if gaps:
        k = gaps.index(max(gaps))
        a, b = received[k:k + 2]
        pair = dict(interval=k + 1, fromOutput=a[0], toOutput=b[0], fromNs=a[1], toNs=b[1])
    timing = dict(intervals=len(gaps), elapsedNs=sum(gaps), maxGapMs=max(gaps, default=0) / 1e6,
                  over100ms=sum(t > 100000000 for t in gaps),
                  lastNs=received[-1][1] if received else None, longest=pair)
    records = [row("input_samples", [dict(s, assembledNs=t) for s, t in zip(sent[:32], assembled)])]
    for i, (sha, t) in enumerate(zip(pixels[:32], delivered), 1):
        records.append(row("decode_frame", dict(index=i, width=width, height=height, sha256=sha, presentedNs=t)))
    missed = dict(limitPerRange=32)
    for key, low, high in (("prefix", 0, 4096), ("tail", 4096, n)):
        positions = sorted(i for i in missing if low < i <= high)
        missed[key] = [dict(index=i, reason="pendingReplaced" if i < n else "pendingStopped")
                       for i in positions[:32]]
        missed["omitted" + key.capitalize()] = max(0, len(positions) - 32)
    records.append(row("timeline_undelivered", missed))
    inputs = [(s["frameId"], 17, s["sha256"]) for s in sent]
    records.extend(pack("timeline_inputs", inputs, assembled, False))
    records.extend(pack("timeline_frames", [(width, height, sha) for sha in pixels], delivered, True))
    records.append(row("timeline_trace", dict(limit=131072, batch=1024, inputs=n, pictures=n,
                                              omittedInputs=0, omittedPictures=0, complete=True)))
    records.append(row("decode_queue", dict(accepted=n, decoded=n, delivered=n - len(missing),
                                             undelivered=len(missing), rejected=0, clearedOnError=0, clearedOnStop=0)))
    records.append(row("display_timing", timing))
    return records, sent, pixels, assembled, delivered


class TimelineTest(TestCase):
    def test_empty_partial_and_capacity_with_drain(self):
        for n, omitted in ((0, ()), (1, ()), (2, (2,)), (32, {1, 4}), (1024, ()), (1025, (1025,)),
                           (4289, {1, 15, 4096, 4097, 4098, 4222}), (131072, set(range(4097, 5121)))):
            with self.subTest(n=n):
                rows, sent, pixels, times, output = fixture(n, omitted)
                a, b, data = read_timeline(rows, sent, pixels, (32, 32))
                self.assertEqual((a, b), (times, output))
                self.assertTrue(data["complete"])
                if n == 131072:
                    self.assertEqual(data["undelivered"]["omittedTail"], 992)
                    self.assertEqual(a[-1], 2184533377024)
                    self.assertEqual(sent[-1]["frameId"], 65533)
                    self.assertLess(sum(len(json.dumps(r)) + 1 for r in rows), 2097152)

    def test_order_tail_time_and_count_changes(self):
        rows, sent, pixels, _, _ = fixture(4100, (2, 4098))
        def verify(data):
            return read_timeline(data, sent, pixels, (32, 32))

        for i in (0, 1, 33, 34, 38, 39, 43, -3, -1):
            with self.subTest(missing=i), self.assertRaises(AssertionError):
                verify(rows[:i] + rows[i + 1:] if i != -1 else rows[:-1])
        for r in (rows + [rows[34]], rows[:34] + rows[35:37][::-1] + rows[34:35] + rows[37:],
                  rows + [row("replay_trace", {})], rows + [rows[-1]]):
            with self.assertRaises(AssertionError):
                verify(r)
        for i, key, value in ((34, "baseNs", 0), (34, "first", True), (34, "extra", 1), (35, "first", 1),
                              (38, "offsets", "broken"), (38, "offsets", "//////8="), (39, "sha256", "a" * 64),
                              (43, "baseNs", 2**63), (-3, "complete", False), (-3, "complete", 1),
                              (-3, "omittedPictures", 1), (-3, "batch", 2048), (-2, "rejected", 1),
                              (1, "presentedNs", 50000002), (-1, "over100ms", 1)):
            item = json.loads(rows[i]["detail"])
            item[key] = value
            changed = rows.copy()
            changed[i] = row(rows[i]["event"][6:], item)
            with self.subTest(i=i, key=key), self.assertRaises(AssertionError):
                verify(changed)
        item = json.loads(rows[33]["detail"])
        item["tail"][0]["index"] = 4099
        with self.assertRaises(AssertionError):
            verify(rows[:33] + [row("timeline_undelivered", item)] + rows[34:])
        with self.assertRaises(AssertionError):
            verify(rows[:34] + [dict(rows[34], extra="x" * 8192)] + rows[35:])

    def test_wrong_unsampled_input_or_pixel(self):
        rows, sent, pixels, _, _ = fixture(4100)
        for key, value in (("index", 1), ("frameId", 0), ("bytes", 18), ("sha256", "0" * 64)):
            with self.subTest(field=key), self.assertRaises(AssertionError):
                changed = sent[:-1] + [dict(sent[-1], **{key: value})]
                read_timeline(rows, changed, pixels, (32, 32))
        with self.assertRaises(AssertionError):
            read_timeline(rows, sent, pixels[:-2] + pixels[-2:][::-1], (32, 32))
        with self.assertRaises(AssertionError):
            read_timeline(rows, sent, pixels, (32, 34))

    def test_known_native_vector_and_malformed_offsets(self):
        # Times exceed 32 bits. A null remains different from a zero offset.
        data = dict(first=1, baseNs=10006000000, offsets="//////8AAAAAAA==",
                    sha256="58940fa64fe1ef0a228840f2fac06f76ed876f67360c5c7f9a10db9241b918e3")
        refs = [b"c".hex() * 32, b"d".hex() * 32]
        self.assertEqual(read_times([row("timeline_frames", data)], refs, (32, 32)), [None, 10006000000])
        for bad in ("//////8AAAAAAB==", "//////8AAAAAAA=", "!", 5, "AAAAAAACVFgvPw=="):
            with self.assertRaises(AssertionError):
                read_times([row("timeline_frames", dict(data, offsets=bad))], refs, (32, 32))
