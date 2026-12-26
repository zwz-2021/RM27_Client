"""Continuous playback bounds and separate evidence for the sampled prefix and tail."""
import asyncio
from hashlib import sha256
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from check_simulated_video_pacing import MeasuredSocket, verify
from test_video_replay_samples import record
import video_continuous_replay as replay


def datagram(frame, part, size, data):
    return struct.pack("!HHI", frame, part, size) + data


class CaptureTest(unittest.TestCase):
    def test_complete_and_truncated_fragments(self):
        first = datagram(61441, 0, 1394, b"x" * 1392)
        last = datagram(61441, 1, 1394, b"yz")
        capture = replay.ContinuousCapture()
        capture.record(first)
        self.assertEqual(capture.inputs, [])
        with self.assertRaisesRegex(AssertionError, "Truncated"):
            capture.check([], 1, [])
        capture.record(last)
        self.assertEqual(capture.inputs, [dict(index=1, frameId=61441, bytes=1394,
                                               sha256=sha256(b"x" * 1392 + b"yz").hexdigest())])
        self.assertEqual((capture.size, capture.packets, capture.part, capture.digest), (1410, 2, 0, None))
        for packets in ([first, first], [first, last, last], [last], [first[:-1]], [last[:8]],
                        [first, datagram(61441, 1, 1393, b"a")], [first, last[:-1]], [first, last + b"z"],
                        [datagram(61442, 0, 1, b"x")], [datagram(61441, 0, 2097153, b"x" * 1392)]):
            with self.subTest(sizes=list(map(len, packets))), self.assertRaises(AssertionError):
                capture = replay.ContinuousCapture()
                for item in packets:
                    capture.record(item)

    def test_limits_are_inclusive_and_stop_recording(self):
        for name, limit in (("wireBytes", 9), ("frames", 1), ("packets", 1)):
            with self.subTest(name=name), patch.dict(replay.BUDGETS[90], {name: limit}):
                capture = replay.ContinuousCapture()
                capture.record(datagram(61441, 0, 1, b"x"))
                with self.assertRaisesRegex(AssertionError, "budget"):
                    capture.record(datagram(61442, 0, 1, b"y"))
                self.assertEqual((capture.size, capture.packets, len(capture.inputs)), (9, 1, 1))
        measured = MeasuredSocket(None)
        measured.call_limit = 1
        measured.record("start", 1, 2, 0, 0)
        with self.assertRaisesRegex(AssertionError, "call budget"):
            measured.record("read", 2, 3, 2, 0)
        self.assertEqual(len(measured.calls), 1)
        self.assertTrue(measured.call_overflow)

    def test_duration_budgets_are_independent(self):
        for seconds in (0, 1, 224, 226, True, 90., "225"):
            with self.subTest(seconds=seconds), self.assertRaises(AssertionError):
                replay.ContinuousCapture(seconds)
        for seconds, ratio in ((90, 1), (225, 2), (640, 6)):
            limits = replay.ContinuousCapture(seconds).limits
            self.assertEqual(limits, dict(frames=8192 * ratio, packets=131072 * ratio,
                                          wireBytes=134217728 * ratio, calls=65536 * ratio,
                                          sampledInputs=4096, sampledPictures=4096))

    def test_invalid_mode_or_fixture_stops_before_start(self):
        with TemporaryDirectory() as name, patch("check_simulated_video_pacing.Broker") as broker:
            for size, options in [(4801, {}), (0, {}), (3762, {"full_latency": True}),
                                  (3762, {"check_latency": True})]:
                with self.subTest(size=size, options=options), \
                        patch("check_simulated_video_pacing.recording_frames", return_value=size), \
                        self.assertRaises(AssertionError):
                    asyncio.run(verify(Path("fixture"), "Debug", Path(name), {}, continuous=True, **options))
            broker.assert_not_called()
            self.assertFalse(list(Path(name).iterdir()))


class ContinuousTest(unittest.TestCase):
    def setUp(self):
        capture = replay.ContinuousCapture()
        frames = []
        for i in range(5401):
            wire = (61441 + i) % 65536
            stamp = 1000 + i * 1_000_000_000 // 60
            frames.append((wire, 2, 1, stamp, stamp + 100))
            capture.record(datagram(wire, 0, 2, b"ab"))
        self.trace = SimpleNamespace(frames=frames, packets=5401, capture=capture, first_at=5., last_at=95.,
                                     calls=[SimpleNamespace(operation="start"), SimpleNamespace(operation="read")])
        self.sent = [dict(index=i + 1, frameId=(61441 + i) % 65536, bytes=2, sha256=sha256(b"ab").hexdigest())
                     for i in range(4096)]
        inputs = [dict(row, assembledNs=row["index"] * 10) for row in self.sent]
        pictures = [dict(index=i, width=1920, height=1080, sha256=f"{i:064x}",
                         presentedNs=i * 10 + 100 if i != 3900 else None) for i in range(1, 4097)]
        self.view = dict(
            udpLastFrameLabel="最近完整帧 · 帧号 1305 · 长度 2 字节 · 来源 127.0.0.1:55555",
            udpHeaderLabel="最近有效包 · 来源 127.0.0.1:55555 · 整包 10 字节 · 帧号 1305 · 分片号 0 · 整帧 2 字节",
            udpAssemblyLabel="本机模拟组帧 · 完整帧 5401 · 丢帧 0（超时 0 · 冲突 0 · 超出预算 0）"
                             " · 重复分片 0 · 迟到分片 0\n在途 0 帧 · 缓存 0 字节（0 片）",
            videoDecodeLabel="本机模拟解码 · 等待输入 · 已解码 5401 帧 · 1920×1080 · 排队 0 帧 / 0 字节 · 输入丢弃 0 帧")
        self.queue = dict(accepted=5401, decoded=5401, delivered=5399, undelivered=2)
        self.timing = dict(intervals=5394, elapsedNs=89_900_000_000, over100ms=0, maxGapMs=20)
        self.report = dict(sourceFrames=3762, decodeQueue=self.queue, window=self.view, displayWhileReceiving=self.timing)
        self.samples = [dict(video=dict(frame_id=x)) for x in (61441, 1306)]
        self.rows = [record("bound", {}), dict(event="video.assembly_summary", detail=self.view["udpAssemblyLabel"]),
                     dict(event="video.stopped", detail="有效包 5401 · 丢弃 0"), record("input_samples", inputs[:32]),
                     *(record("decode_frame", row) for row in pictures[:32])]
        for i in range(32, 4096, 32):
            self.rows.extend((record("replay_inputs", inputs[i:i + 32]), record("replay_frames", pictures[i:i + 32])))
        self.rows.extend([record("replay_trace", dict(limit=4096, inputs=4096, pictures=4096,
                                                      omittedInputs=1305, omittedPictures=1305)),
                          record("decode_queue", self.queue), record("display_timing", self.timing),
                          dict(event="video.decode_summary", detail=self.view["videoDecodeLabel"])])

    def verify(self):
        return replay.check_continuous(self.trace, self.sent, self.rows, self.report, self.samples, 55555)

    def test_wrap_exact_ninety_seconds_and_separate_undelivered_counts(self):
        result = self.verify()
        self.assertEqual((result["firstFrameId"], result["wrapInput"], result["lastFrameId"]), (61441, 4096, 1305))
        self.assertEqual((result["sampledDelivered"], result["unsampledDelivered"], result["unsampledUndelivered"]),
                         (4095, 1304, 1))
        self.assertEqual((result["whileReceiving"], result["drained"]), (5395, 4))
        self.assertEqual(result["sampledUndelivered"], [3900])
        self.assertNotIn("p95Ns", result)

    def test_missing_and_misattributed_evidence(self):
        for obj, key, value in ((self.sent[-1], "frameId", 65535), (self.sent[3], "sha256", "0" * 64),
                                (self.trace.capture.inputs[-1], "index", 1305),
                                (self.trace.capture.inputs[4096], "frameId", 0),
                                (self.samples[1]["video"], "frame_id", 1305),
                                (self.view, "udpHeaderLabel", self.view["udpHeaderLabel"].replace("55555", "55554")),
                                (self.view, "udpLastFrameLabel", self.view["udpLastFrameLabel"].replace("1305", "1")),
                                (self.rows[2], "detail", "有效包 5401 · 丢弃 1"),
                                (self.rows[1], "detail", self.view["udpAssemblyLabel"].replace("迟到分片 0", "迟到分片 1")),
                                (self.timing, "intervals", 4094), (self.timing, "elapsedNs", 40950),
                                (self.timing, "maxGapMs", .000019), (self.timing, "over100ms", False),
                                (self.queue, "undelivered", 0)):
            with self.subTest(field=key, value=value), patch.dict(obj, {key: value}), self.assertRaises(AssertionError):
                self.verify()
        for key, value in (("packets", 5400), ("last_at", 94.999999), ("calls", []),
                           ("calls", self.trace.calls * 2)):
            with self.subTest(field=key), patch.object(self.trace, key, value), self.assertRaises(AssertionError):
                self.verify()
        for i in (0, -3, -4, -7, -1):
            saved = self.rows.pop(i)
            with self.subTest(row=i), self.assertRaises(AssertionError):
                self.verify()
            self.rows.insert(i if i >= 0 else len(self.rows) + 1 + i, saved)
        self.verify()

    def test_first_packet_duration_is_checked_separately(self):
        frame = self.trace.frames[-1]
        self.trace.frames[-1] = (*frame[:3], frame[3] - 1, frame[4])
        with self.assertRaisesRegex(AssertionError, "90 seconds"):
            self.verify()


if __name__ == "__main__":
    unittest.main()
