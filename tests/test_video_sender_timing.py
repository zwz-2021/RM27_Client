"""Independent sender clocks and finite Annex B streams for the local replay check."""

import csv
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch

from check_simulated_video_pacing import MeasuredStreamer
from video_sender_timing import ReadWait, SenderCall, save_read_waits, save_sender_timing, send_gaps


class SenderTimingTest(unittest.TestCase):
    def setUp(self):
        # IDs wrap in the middle of one batch. Source frame counts and actual
        # encoder starts are independent; neither is inferred from the ID.
        self.frames = [(65534, 1, 1, 200, 220), (65535, 9, 1, 340, 350), (0, 4, 1, 363, 369),
                       (1, 5, 1, 399, 411), (2, 7, 1, 489, 500)]
        self.calls = [
            SenderCall(0, "start", 1, 92, 0, 0),
            SenderCall(0, "read", 100, 120, 10, 0),
            SenderCall(0, "push", 123, 132, 10, 1),
            SenderCall(1, "read", 230, 250, 3, 0),
            SenderCall(1, "push", 255, 258, 3, 0),
            SenderCall(1, "read", 263, 315, 6, 0),
            SenderCall(1, "push", 318, 330, 6, 2),
            SenderCall(3, "read", 376, 378, 0, 0),
            SenderCall(3, "flush", 382, 390, 0, 1),
            SenderCall(4, "start", 420, 435, 0, 0),
            SenderCall(4, "read", 438, 456, 7, 0),
            SenderCall(4, "push", 461, 470, 7, 1),
            SenderCall(5, "read", 510, 200_000_000, 0, 0),  # stop interrupted the last read
        ]

    def test_multiple_reads_shared_batch_drain_and_reopen(self):
        gaps = send_gaps(self.frames, self.calls, 2)
        fields = ("index", "frame", "gapNs", "reads", "readNs", "extractNs", "otherNs",
                  "flushes", "starts", "startNs", "nominalLoop")
        self.assertEqual([tuple(gap[key] for key in fields) for gap in gaps], [
            (1, 65535, 120, 2, 72, 15, 33, 0, 0, 0, False),
            (2, 0, 13, 0, 0, 0, 13, 0, 0, 0, True),
            (3, 1, 30, 1, 2, 8, 20, 1, 0, 0, False),
            (4, 2, 78, 1, 18, 9, 36, 0, 1, 15, True),
        ])

    def test_only_count_completed_sends_when_stopped_mid_batch(self):
        self.assertEqual(send_gaps(self.frames[:2], self.calls[:7], 5),
                         send_gaps(self.frames, self.calls, 5)[:1])

    def test_reject_overlaps_incomplete_or_misattributed_events(self):
        for index, changes in [(3, dict(start_ns=219)), (4, dict(start_ns=249)), (6, dict(end_ns=341)),
                               (4, dict(size=4)), (6, dict(outputs=1)), (7, dict(sent=2)),
                               (8, dict(operation="push")), (9, dict(operation="read"))]:
            with self.subTest(index=index, changes=changes), self.assertRaises(AssertionError):
                calls = self.calls.copy()
                calls[index] = calls[index]._replace(**changes)
                send_gaps(self.frames, calls, 2)
        for missing in (0, 4, 7, 11):
            with self.subTest(missing=missing), self.assertRaises(AssertionError):
                send_gaps(self.frames, self.calls[:missing] + self.calls[missing + 1:], 2)

    def test_over_100ms_uses_nanoseconds_before_rounding(self):
        frames = [(4, 3, 1, 100, 120), (5, 3, 1, 100_000_120, 100_000_150),
                  (6, 4, 1, 200_000_151, 200_000_190)]
        calls = [SenderCall(0, "start", 10, 20, 0, 0), SenderCall(0, "read", 30, 40, 10, 0),
                 SenderCall(0, "push", 50, 60, 10, 3)]
        with TemporaryDirectory() as directory:
            path = Path(directory)
            result = save_sender_timing(path, frames, calls, 3)
            self.assertEqual(result["sendMaxGapMs"], 100.0)
            self.assertEqual(result["sendOver100ms"], 1)
            self.assertEqual(result["frameAfterMaxGap"], 6)
            self.assertEqual(result["longestSendGap"]["gapNs"], 100_000_001)
            with (path / "sender-gaps.csv").open(encoding="utf-8", newline="") as file:
                self.assertEqual([int(row["otherNs"]) for row in csv.DictReader(file)], [100_000_000, 100_000_001])
            with (path / "sender-calls.csv").open(encoding="utf-8", newline="") as file:
                self.assertEqual([row["operation"] for row in csv.DictReader(file)], ["start", "read", "push"])

    def test_one_read_crosses_one_send_and_does_not_charge_its_datagrams(self):
        frames = [(65535, 3, 1, 100, 120), (0, 3, 1, 140, 145), (1, 3, 1, 180, 190)]
        calls = [SenderCall(0, "start", 1, 20, 0, 0), SenderCall(0, "read", 30, 40, 6, 0),
                 SenderCall(0, "push", 50, 60, 6, 2), SenderCall(1, "read", 130, 165, 3, 0),
                 SenderCall(2, "push", 165, 168, 3, 1)]
        with self.assertRaises(AssertionError):  # impossible on the original serial path
            send_gaps(frames, calls, 3)
        gaps = send_gaps(frames, calls, 3, max_pending=1)
        self.assertEqual([(g["reads"], g["readNs"], g["extractNs"], g["otherNs"]) for g in gaps],
                         [(1, 10, 0, 10), (1, 20, 3, 12)])
        with TemporaryDirectory() as directory:
            path = Path(directory)
            stats = save_sender_timing(path, frames, calls, 3, max_pending=1)
            self.assertEqual(stats["readyToSend"], dict(frames=3, meanNs=44, p95Ns=80, maxNs=80))
            with (path / "sender-ready.csv").open(encoding="utf-8", newline="") as file:
                self.assertEqual([int(row["waitNs"]) for row in csv.DictReader(file)], [40, 80, 12])
        for index, changes in [(2, dict(outputs=3)), (2, dict(end_ns=105)),
                               (3, dict(sent=2)), (3, dict(end_ns=185)), (4, dict(end_ns=181))]:
            altered = calls.copy()
            altered[index] = altered[index]._replace(**changes)
            with self.subTest(changes=changes), self.assertRaises(AssertionError):
                send_gaps(frames, altered, 3, max_pending=1)

    def test_two_pending_sends_split_one_read_across_three_gaps(self):
        frames = [(1, 3, 1, 100, 120), (2, 3, 1, 140, 145),
                  (3, 3, 1, 160, 170), (4, 3, 1, 195, 210)]
        calls = [SenderCall(0, "start", 1, 20, 0, 0), SenderCall(0, "read", 30, 40, 9, 0),
                 SenderCall(0, "push", 50, 60, 9, 3), SenderCall(1, "read", 130, 182, 3, 0),
                 SenderCall(3, "push", 183, 190, 3, 1)]
        gaps = send_gaps(frames, calls, 4, max_pending=2)
        self.assertEqual([(g["readNs"], g["extractNs"], g["otherNs"]) for g in gaps],
                         [(10, 0, 10), (15, 0, 0), (12, 7, 6)])
        for budget in (0, 1, 3, -1, 2.0, True):
            with self.subTest(budget=budget), self.assertRaises(AssertionError):
                send_gaps(frames, calls, 4, max_pending=budget)
        calls[2] = calls[2]._replace(outputs=4)
        with self.assertRaises(AssertionError):
            send_gaps(frames, calls, 4, max_pending=2)

    def test_reader_waits_are_a_separate_clock_and_can_finish_late_with_data(self):
        frames = [(65535, 1, 1, 200, 220), (0, 4, 1, 180_000_220, 180_000_240)]
        waits = [ReadWait(0, 100, 160, 50, False), ReadWait(1, 220, 100_000_220, 100_000_000, False),
                 ReadWait(1, 100_000_220, 178_000_220, 60_000_000, True),
                 ReadWait(2, 180_001_000, 280_001_001, 82_000_000, True)]
        with TemporaryDirectory() as directory:
            path = Path(directory)
            result = save_read_waits(path, frames, waits)
            self.assertEqual(result["waits"], 4)
            self.assertEqual(result["timeouts"], 2)
            self.assertEqual(result["over100ms"], 1)
            self.assertEqual(result["maxExcessNs"], 18_000_001)
            self.assertEqual(result["readyAfterDeadline"], 2)
            with (path / "sender-waits.csv").open(encoding="utf-8", newline="") as file:
                records = list(csv.DictReader(file))
            self.assertEqual([int(x["sent"]) for x in records], [0, 1, 1, 2])
            self.assertEqual([x["ready"] for x in records], ["False", "False", "True", "True"])
            for fields in (dict(sent=0), dict(sent=3), dict(start_ns=210), dict(timeout_ns=0),
                           dict(ready=1), dict(end_ns=200), dict(end_ns=180_000_221)):
                with self.subTest(fields=fields), self.assertRaises(AssertionError):
                    save_read_waits(path, frames, [waits[0], waits[1]._replace(**fields)])
            for invalid in ([], [waits[1], waits[1]], [waits[2], waits[1]]):
                with self.assertRaises(AssertionError):
                    save_read_waits(path, frames, invalid)

    def test_deadline_observations_and_pipe_reads_share_the_record_limit(self):
        with patch("simulator.server.video_streamer.socket.socket"), \
                patch("simulator.server.video_streamer.VideoStreamer._wait_for_read", return_value=False) as wait:
            streamer = MeasuredStreamer("127.0.0.1", 3334)
            self.addCleanup(streamer.stop)
            trace = streamer.sock
            self.assertFalse(streamer._wait_for_read(None, .05))
            self.assertEqual(trace.waits, [])
            trace.call_limit = 2
            trace.record("start", 1, 2, 0, 0)
            self.assertFalse(streamer._wait_for_read(None, .082))
            wait.assert_called_with(None, .082)
            self.assertEqual(len(trace.calls), 1)
            self.assertEqual(len(trace.waits), 1)
            self.assertEqual(trace.waits[0].timeout_ns, 82_000_000)
            self.assertFalse(trace.waits[0].ready)
            with self.assertRaisesRegex(AssertionError, "budget"):
                trace.record("read", 3, 4, 5, 0)
            self.assertTrue(trace.call_overflow)

    def test_web_worker_uses_real_extractor_and_unchanged_wire_on_restart(self):
        # Four synthetic first slices, split inside the first start code.
        pictures = [bytes.fromhex("000001020180") + bytes([i]) for i in range(1, 5)]
        stream = b"".join(pictures)
        encoders = [Mock(), Mock()]
        pipes = [process.stdout for process in encoders]
        for process in encoders:
            process.stdout.read1.side_effect = [stream[:2], stream[2:], b""]
            process.poll.return_value = process.wait.return_value = 0
        with patch("simulator.server.video_streamer.socket.socket") as socket_factory, \
                patch("simulator.server.video_streamer.subprocess.Popen", side_effect=encoders):
            streamer = MeasuredStreamer("127.0.0.1", 3334)
            # This case exercises EOF, not a timer racing the mock worker.
            streamer._SEND_INTERVAL_LIMIT = 5
            streamer.sock.call_limit = 100
            streamer._log = Mock()
            streamer.running = streamer.is_streaming = True
            streamer._stop_event.wait = Mock(side_effect=AssertionError("worker went idle"))
            raw = socket_factory.return_value
            raw.sendto.side_effect = lambda packet, target: len(packet)
            pipes[-1].close.side_effect = lambda: setattr(streamer, "running", False)
            try:
                streamer._stream_loop()
            finally:
                streamer.stop()
        for pipe in pipes:
            pipe.close.assert_called_once()
        raw.close.assert_called_once()
        expected = [(i.to_bytes(2, "big") + bytes.fromhex("000000000007") + picture, ("127.0.0.1", 3334))
                    for i, picture in enumerate(pictures * 2)]
        self.assertEqual([call.args for call in raw.sendto.call_args_list], expected)
        trace = streamer.sock
        self.assertEqual([(w.sent, w.ready) for w in trace.waits], [(0, True), (4, True)])
        gaps = send_gaps(trace.frames, trace.calls, 4, max_pending=2)
        # Both pictures from push are held until EOF on each pass.
        self.assertEqual([row["reads"] for row in gaps], [0, 0, 0, 3, 0, 0, 0])
        self.assertEqual([row["index"] for row in gaps if row["flushes"]], [4])
        self.assertEqual([row["index"] for row in gaps if row["starts"]], [4])
        self.assertEqual([c.outputs for c in trace.calls if c.operation in ("push", "flush")], [0, 2, 2] * 2)


if __name__ == "__main__":
    unittest.main()
