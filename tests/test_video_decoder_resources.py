"""Independent fixtures for isolated replay inputs, pipe output and process observations."""
import hashlib
from io import BytesIO
from pathlib import Path
import sys
from unittest import TestCase
from unittest.mock import patch

import check_video_decoder_resources as probe
import video_decoder_reference as source
from live_resources import MIB


class DecoderFixture(TestCase):
    def setUp(self):
        self.payload = [b"first", b"x" * 1393]
        self.sent = [dict(index=i, frameId=61440 + i, bytes=len(data), sha256=hashlib.sha256(data).hexdigest())
                     for i, data in enumerate(self.payload, 1)]
        self.wire = [dict(frame="61441", bytes="5", datagrams="1", first_ns="1500", last_ns="2000"),
                     dict(frame="61442", bytes="1393", datagrams="2", first_ns="4200", last_ns="4900")]

    def test_last_fragment_schedule_and_exact_size(self):
        frames, packets, wire = source.timeline(self.sent, self.wire)
        self.assertEqual([x.delay_ns for x in frames], [0, 2900])
        self.assertEqual((packets, wire), (3, 1422))
        raw = b"".join(self.payload)
        self.assertEqual(list(source.verified_frames(BytesIO(raw), frames)), self.payload)
        for data in (raw[:-1], b"a" + raw[1:], raw + b"more"):
            with self.subTest(size=len(data)), self.assertRaises(AssertionError):
                list(source.verified_frames(BytesIO(data), frames))

    def test_bad_input_and_fragment_observations(self):
        for field, value in (("index", 0), ("index", True), ("bytes", 2097153), ("sha256", "a" * 63),
                             ("frameId", 2), ("bytes", False)):
            with self.subTest(field=field, value=value), self.assertRaises(AssertionError):
                source.timeline([dict(self.sent[0], **{field: value}), self.sent[1]], self.wire)
        for field, value in (("bytes", "1"), ("first_ns", "1999"), ("last_ns", "4000"),
                             ("last_ns", "1000008000"), ("frame", "1"), ("datagrams", "1")):
            with self.subTest(field=field), self.assertRaises(AssertionError):
                source.timeline(self.sent, [self.wire[0], dict(self.wire[1], **{field: value})])
        with self.assertRaises(ValueError):
            source.timeline(self.sent, self.wire[:-1])
        source.timeline(self.sent, self.wire, resource_window=(0.000003, 0.000005))
        for window in ((0.0, 0.000005), (12.0, 13.0)):
            with self.assertRaises(AssertionError):
                source.timeline(self.sent, self.wire, resource_window=window)
        for field, value in (("frames", 1), ("packets", 2), ("wireBytes", 1421)):
            with self.subTest(field=field), patch.dict(source.BUDGET, {field: value}), self.assertRaises(AssertionError):
                source.timeline(self.sent, self.wire)

    def test_yuv_ownership_and_boundaries(self):
        header = b"YUV4MPEG2 W1920 H1080 F60:1 Ip A1:1 C420mpeg2 XYSCSS=420MPEG2\n"
        frame = b"FRAME\nabcdef"
        second = b"FRAME\n123456"
        hashes = [hashlib.sha256(x[-6:]).hexdigest() for x in (frame, second)]
        with patch.object(probe, "PIXELS", 6):
            for reference in [hashes[:1], hashes]:
                output = probe.receive(BytesIO(header + frame + second), 2, reference)
                self.assertEqual([v for t, v in output], hashes)
            for prefix in (header.replace(b"1920", b"1280"), header.replace(b"420mpeg2", b"422"),
                           header.replace(b"F60", b"F30"), header[:-1] + b" X" * 1024 + b"\n"):
                with self.assertRaises(AssertionError):
                    probe.receive(BytesIO(prefix + frame), 1, hashes[:1])
            for body in (frame, frame + second[:-1], second + frame, frame + frame,
                         frame + second + b"!", frame + b"BROKEN\n123456"):
                with self.subTest(body=body), self.assertRaises(AssertionError):
                    probe.receive(BytesIO(header + body), 2, hashes)

    def test_schedule_starts_at_actual_first_flush(self):
        frames, _, _ = source.timeline(self.sent, self.wire)
        first = probe.Future()
        pipe = BytesIO()
        # verify, write, flush, then use the actual first completion as zero
        with patch.object(probe.time, "monotonic_ns", side_effect=[0, 100, 220, 300, 3120, 3220]), \
                patch.object(probe.time, "sleep") as sleep:
            writes = probe.feed(pipe, BytesIO(b"".join(self.payload)), frames, first)
        self.assertEqual(first.result(timeout=1), 220)
        self.assertEqual(writes, [(100, 220), (3120, 3220)])
        sleep.assert_called_once_with(2820 / 1e9)
        self.assertTrue(pipe.closed)

    def test_input_and_output_order_are_separate(self):
        frames, _, _ = source.timeline(self.sent, self.wire)
        writes = [(0, 10), (2910, 2920)]
        pictures = [(2000, "a"), (6000, "b")]
        times = probe.timing(frames, 10, writes, pictures)
        self.assertEqual((times["maxWriteSlipNs"], times["maxOutputGapNs"], times["afterFinalWrite"]), (10, 4000, 1))
        for tx, rx in ((writes[:1], pictures), (writes, pictures[::-1]), (writes[::-1], pictures),
                       ([(1, 2), writes[1]], pictures), (writes, pictures[:1])):
            with self.assertRaises(AssertionError):
                probe.timing(frames, 10, tx, rx)

    def test_only_thread_count_differs(self):
        two = probe.decoder_command("ffmpeg", 2)
        self.assertEqual(two[two.index("-filter_threads") + 1], "1")
        self.assertEqual(two[two.index("-threads") + 1], "2")
        self.assertEqual(two[two.index("-i") + 1], "pipe:0")
        self.assertEqual(two[-1], "pipe:1")
        two[two.index("-threads") + 1] = "1"
        self.assertEqual(two, probe.decoder_command("ffmpeg", 1))
        for value in (False, True, 4):
            with self.assertRaises(AssertionError):
                probe.decoder_command("ffmpeg", value)

    def test_blocked_pipe_ends_after_two_empty_intervals(self):
        activity = probe.Event()
        self.assertEqual(probe.check_activity(activity, 0, 5), 0)
        activity.set()
        self.assertEqual(probe.check_activity(activity, 0, 10), 10)
        self.assertFalse(activity.is_set())
        self.assertEqual(probe.check_activity(activity, 10, 15), 10)
        with self.assertRaisesRegex(AssertionError, "two sampling intervals"):
            probe.check_activity(activity, 10, 20)

    def test_reap_on_read_error_and_bad_exit(self):
        with self.assertRaisesRegex(RuntimeError, "cancel"):
            with source.child([sys.executable, "-B", "-c", "import time; time.sleep(30)"], decode=True) as proc:
                raise RuntimeError("cancel")
        self.assertIsNotNone(proc.poll())
        self.assertTrue(proc.stdin.closed and proc.stdout.closed)
        for command in ("raise SystemExit(7)", "import sys;sys.stderr.write('broken decode')"):
            with self.assertRaises(AssertionError):
                with source.child([sys.executable, "-B", "-c", command], decode=True) as proc:
                    proc.stdin.close()
                    self.assertEqual(proc.stdout.read(), b"")
            self.assertIsNotNone(proc.poll())


class DecoderObservations(TestCase):
    def setUp(self):
        self.path = Path(sys.executable).resolve()
        self.rows = []
        for offset in range(5, 1801, 5):
            usage = dict(pid=12, parentPid=10, startedUs=90, executable=str(self.path),
                         privateBytes=64 * MIB, workingSetBytes=50 * MIB, peakWorkingSetBytes=52 * MIB,
                         threads=8, handles=221, cpuUs=offset * 400000, pageFaults=offset)
            self.rows.append(dict(offset=offset, requestedAt=7 + offset, at=7.1 + offset, decoder=usage))

    def assess(self, rows, seconds=1800):
        return probe.sample_report(rows, 7, 8 + seconds, seconds, self.path, 10, (12, 90))

    def test_growth_and_peak_are_independent(self):
        full = self.assess(self.rows)
        self.assertEqual(full["violations"], [])
        self.assertAlmostEqual(full["meanCores"], 0.4)
        self.assertEqual(self.assess(self.rows[:6], 30)["metrics"], {})
        self.rows[0]["decoder"]["privateBytes"] = 384 * MIB + 1
        for row in self.rows[24:]:
            row["decoder"]["handles"] += row["offset"] // 120
        report = self.assess(self.rows)
        self.assertEqual(set(report["violations"]), {"privateBytes", "handles.sustained", "handles.late"})
        self.assertEqual(report["metrics"]["handles"]["full"]["risingPairs"], 91)

    def test_missing_late_and_unrelated_process(self):
        with self.assertRaises(AssertionError):
            self.assess(self.rows[:-1])
        for name, value in (("pid", 3), ("parentPid", 1), ("startedUs", 91), ("executable", "other.exe"),
                            ("privateBytes", 0), ("cpuUs", 0), ("pageFaults", 0)):
            with self.subTest(name=name), patch.dict(self.rows[15]["decoder"], {name: value}):
                with self.assertRaises(AssertionError):
                    self.assess(self.rows)
        for fld, value in (("requestedAt", 10), ("at", 88.1), ("offset", 85)):
            with self.subTest(fld=fld), patch.dict(self.rows[15], {fld: value}), self.assertRaises(AssertionError):
                self.assess(self.rows)
