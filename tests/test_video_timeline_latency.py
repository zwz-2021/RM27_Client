"""Independent timeline fixtures for complete presentation mappings, repeated pixels and failures."""
import asyncio
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from check_simulated_video_pacing import check_pacing, verify
from test_video_timeline import fixture
from video_continuous_replay import ContinuousCapture
from video_decoder_reference import Frame
from video_full_latency import latency_statistics, population_statistics, unverified
from video_timeline_latency import check_key_pictures, measure, read_map, same


def replay(n, missing=(), swap=(4096, 4097)):
    group, sent, pixels, _, _ = fixture(n, missing, first_id=61441, width=1920, height=1080)
    outputs = list(range(1, n + 1))
    a, b = swap
    outputs[a - 1], outputs[b - 1] = b, a
    mapping = [dict(inputIndex=i, outputIndex=j, size=17, encodedSha256=sent[i - 1]["sha256"],
                    pixelSha256=pixels[j - 1]) for i, j in enumerate(outputs, 1)]
    return group, sent, mapping, json.loads(group[-1]["detail"])


def raw_map(folder):
    # Two occurrences of the same encoded bytes and identical pixels still have distinct positions and tags.
    frames = [Frame(i * 16_666_667, 17, "a" * 64) for i in range(3)]
    packets = [dict(type="packet", pos=i * 17, size=17, data_hash="SHA256:" + frame.digest)
               for i, frame in enumerate(frames)]
    pictures = [dict(type="frame", pkt_pos=i * 17, pkt_size=17, width=1920, height=1080, pix_fmt="yuv420p",
                     pict_type="B") for i in (0, 2, 1)]
    entries = dict(streams=[dict(codec_name="hevc", r_frame_rate="60/1")], packets_and_frames=packets + pictures)
    tagged = [dict(pts=10 * i, size=17, data_hash=p["data_hash"]) for i, p in enumerate(packets)]
    mapping = [dict(offset=17 * i, size=17, encodedSha256=frames[i].digest, pixelSha256="b" * 64,
                    inputIndex=i + 1, outputIndex=o, pictureType="B") for i, o in enumerate((1, 3, 2))]
    hashes = ["#hash: SHA256", "#dimensions 0: 1920x1080", "#codec_id 0: rawvideo"]
    hashes.extend(f"0,{i},{i},1,3110400," + "b" * 64 for i in range(3))
    for name, content in (("source-positions.json", entries), ("tagged-packets.json", tagged),
                          ("recording-map.json", mapping)):
        (folder / name).write_text(json.dumps(content), encoding="ascii")
    (folder / "decoded-tags.txt").write_text("0 0\n1 20\n2 10\n", encoding="ascii")
    (folder / "decoded-pixels.txt").write_text("\n".join(hashes), encoding="ascii")
    return frames, mapping


class TimelineLatencyTest(unittest.TestCase):
    def test_reorder_at_id_wrap_and_null_in_tail(self):
        result, stats, window, counts = measure(*replay(4100, {2, 4097}))
        self.assertEqual(result[4095]["frameId"], 0)
        self.assertEqual(result[4095]["outputIndex"], 4097)
        self.assertEqual(result[4095]["status"], "undelivered")
        self.assertIsNone(result[4095]["durationNs"])
        self.assertEqual(result[4096]["outputIndex"], 4096)
        self.assertEqual(result[4096]["durationNs"], 16_666_667)
        self.assertEqual((stats["inputs"], stats["delivered"], stats["undelivered"], stats["unknown"]),
                         (4100, 4098, 2, 0))
        self.assertEqual((stats["rank"], stats["p95Ns"], stats["reordered"]), (3895, 33_333_334, 2))
        self.assertEqual((window["deliveries"], window["drainDeliveries"]), (4096, 2))
        self.assertEqual((counts["after4096Delivered"], counts["after4096Undelivered"]), (3, 1))
        self.assertEqual([stats["segments"][part]["delivered"] for part in ("firstSecond", "receiving", "drain")],
                         [59, 4037, 2])

    def test_second_wrap_reorder_and_missing_tail_at_capacity(self):
        result, stats, window, counts = measure(*replay(131072, {69632, 131072}, swap=(69631, 69632)))
        self.assertEqual([r["inputIndex"] for r in result if r["frameId"] == 0], [4096, 69632])
        self.assertEqual(result[4095]["durationNs"], 33_333_334)
        self.assertEqual((result[69630]["frameId"], result[69630]["outputIndex"],
                          result[69630]["durationNs"]), (65535, 69632, None))
        self.assertEqual(result[69631]["durationNs"], 16_666_667)
        self.assertEqual([r["inputIndex"] for r in result if r["status"] == "undelivered"], [69631, 131072])
        self.assertEqual((stats["inputs"], stats["rank"], stats["unknown"]), (131072, 124519, 0))
        self.assertEqual((window["drainDeliveries"], counts["after4096Undelivered"]), (1, 2))

    def test_key_pictures_must_match_sender_and_independent_mapping(self):
        mapping = [dict(inputIndex=i, pictureType="I" if i % 15 == 1 else "P") for i in range(1, 4102)]
        keys = [dict(index=i, frameId=(61440 + i) % 65536, nalType=20) for i in range(1, 4102, 15)]
        report = dict(inspectedInputs=4101, keyInterval=15, keyPictures=len(keys),
                      keyNalSha256=hashlib.sha256(bytes([20]) * len(keys)).hexdigest())
        self.assertEqual(keys[-1]["frameId"], 0)
        with TemporaryDirectory() as tmp:
            directory = Path(tmp)
            path = directory / "random-access.json"

            def verify_keys(items):
                path.write_text(json.dumps(items), encoding="ascii")
                check_key_pictures(directory, report, mapping)

            verify_keys(keys)
            for field, value in (("index", 4095), ("frameId", False), ("nalType", 15), ("nalType", 21)):
                with self.subTest(field=field, value=value), patch.dict(keys[-1], {field: value}), \
                        self.assertRaises(AssertionError):
                    verify_keys(keys)
            with patch.dict(mapping[4095], pictureType="P"), self.assertRaises(AssertionError):
                verify_keys(keys)
            with patch.dict(report, inspectedInputs=4096), self.assertRaises(AssertionError):
                verify_keys(keys)
            for changed in (keys[:-1], keys + keys[:1], list(reversed(keys)), keys * 4):
                with self.assertRaises(AssertionError):
                    verify_keys(changed)

    def test_reject_reused_output_negative_time_wrong_size_and_missing_picture(self):
        with self.assertRaisesRegex(AssertionError, "Unverified"):
            measure(*replay(4101, swap=(4094, 4099)))
        rows, sent, mapping, timing = replay(4100)
        for key, value in (("outputIndex", 4099), ("inputIndex", 4098), ("size", 19),
                           ("encodedSha256", "a" * 64), ("pixelSha256", "a" * 64)):
            with self.subTest(key=key), patch.dict(mapping[-1], {key: value}), self.assertRaises(AssertionError):
                measure(rows, sent, mapping, timing)
        with self.assertRaises(AssertionError):
            measure(rows, sent, mapping[:-1], timing)
        with self.assertRaises(AssertionError):
            measure([], [None] * 131073, [None] * 131073, timing)

    def test_evidence_from_repeated_bytes_is_not_interchangeable(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            frames, expected = raw_map(folder)
            self.assertEqual(read_map(folder, frames), expected)
            for file, a, b in (("decoded-tags.txt", "1 20", "1 10"),
                               ("tagged-packets.json", '"pts": 20', '"pts": 10'),
                               ("source-positions.json", '"pkt_pos": 34', '"pkt_pos": 17'),
                               ("decoded-pixels.txt", "bbbb", "bbba"),
                               ("recording-map.json", '"inputIndex": 1', '"inputIndex": true')):
                path = folder / file
                original = path.read_text(encoding="ascii")
                self.assertIn(a, original)
                path.write_text(original.replace(a, b, 1), encoding="ascii")
                with self.subTest(file=file), self.assertRaises(AssertionError):
                    read_map(folder, frames)
                path.write_text(original, encoding="ascii")
            with self.assertRaises(AssertionError):
                read_map(folder, frames[:2] + [Frame(33333334, 17, "c" * 64)])
            with self.assertRaises(AssertionError):
                same(dict(index=True), dict(index=1), "position")

    def test_population_cannot_shrink_or_hide_missing_evidence(self):
        rows = [dict(status="delivered", durationNs=100_000_000)] * 4750
        rows += [dict(status="undelivered", durationNs=None)] * 250
        with self.assertRaises(AssertionError):
            latency_statistics(rows)  # the legacy 4096-entry limit still applies
        self.assertTrue(population_statistics(rows)["passed"])
        rows[100] = dict(status="delivered", durationNs=100_000_001)
        summary = population_statistics(rows)
        self.assertEqual(summary["p95Ns"], 100_000_001)
        self.assertFalse(summary["passed"])
        rows[-1] = dict(status="unknown", durationNs=None)
        self.assertIsNone(population_statistics(rows)["p95Ns"])
        rows[-1] = rows[100] = dict(status="undelivered", durationNs=None)
        summary = population_statistics(rows)
        self.assertEqual((summary["unknown"], summary["undelivered"]), (0, 251))
        self.assertIsNone(summary["p95Ns"])
        self.assertFalse(summary["passed"])

    def test_opt_in_limits_and_failure_reporting(self):
        self.assertEqual(ContinuousCapture().limits["sampledPictures"], 4096)
        self.assertEqual(ContinuousCapture(timeline=True).limits["sampledPictures"], 131072)
        self.assertEqual(ContinuousCapture(1800, timeline=True).limits["sampledInputs"], 131072)
        self.assertEqual(ContinuousCapture(1800).limits["sampledPictures"], 4096)
        with self.assertRaisesRegex(AssertionError, "read-only input"):
            asyncio.run(verify(None, "Release", None, {}, check_timeline=True, continuous=True, seconds=1800))
        with self.assertRaises(AssertionError):
            ContinuousCapture(225, timeline=True)
        for options in (dict(), dict(continuous=True, seconds=640), dict(continuous=True, full_latency=True)):
            with self.subTest(options=options), self.assertRaises(AssertionError):
                asyncio.run(verify(None, "Release", None, {}, check_timeline=True, **options))
        report = dict(sentFrames=5000, displayWhileReceiving=dict(intervals=4998, elapsedNs=83_300_000_000,
                                                                  over100ms=0),
                      sendOver100ms=0, fullLatency=unverified(5000), resourceError="resources", timelineError="tags")
        with self.assertRaises(AssertionError):
            check_pacing(report)
        self.assertEqual(set(report["failedChecks"]), {"resources", "timeline"})
        self.assertIsNone(report["fullLatency"]["p95Ns"])
