"""Independent, small examples for the 30-minute recording cross-check."""
import csv
import hashlib
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import patch

import check_video_recording_reference as probe
from hevc_recording_map import run_tool
from video_decoder_reference import Frame


class RecordingReferenceTest(TestCase):
    def setUp(self):
        self.frames = [Frame(t, 2, hashlib.sha256(v).hexdigest())
                       for t, v in zip((0, 12, 23, 38), (b"aa", b"bb", b"aa", b"ab"))]
        self.pixels = [h * 64 for h in "abbd"]
        self.mapping = [
            dict(inputIndex=i, outputIndex=out, offset=2 * i - 2, size=2,
                 encodedSha256=self.frames[i - 1].digest, pixelSha256=self.pixels[out - 1])
            for i, out in enumerate([1, 4, 2, 3], 1)]
        self.rows = [
            ["ordinal", "scheduled_ns", "write_begin_ns", "write_end_ns", "output_ns", "sha256"],
            ["1", "100", "90", "100", "125", self.pixels[0]],
            ["2", "112", "112", "113", "140", self.pixels[1]],
            ["3", "123", "123", "124", "150", self.pixels[2]],
            ["4", "138", "138", "141", "155", self.pixels[3]]]
        self.run = dict(checkedPictures=2, exitCode=0, command=probe.decoder_command("ffmpeg", 2),
                        timing=dict(frames=4, inputStartNs=100, lastWriteNs=141, maxWriteSlipNs=3,
                                    maxWriteNs=10, maxOutputGapNs=15, firstOutputNs=125, lastOutputNs=155,
                                    outputFps=100_000_000., afterFinalWrite=2))

    def test_reordered_inputs_repeated_pixels_and_identical_access_units(self):
        probe.check_positions(self.mapping, self.frames, self.pixels)
        for key, value in (("inputIndex", False), ("inputIndex", 2), ("outputIndex", 3), ("outputIndex", 0),
                           ("outputIndex", -2), ("outputIndex", True), ("outputIndex", 5), ("size", 2.),
                           ("offset", 0), ("encodedSha256", self.frames[1].digest),
                           ("pixelSha256", self.pixels[0])):
            changed = self.mapping.copy()
            changed[2] = dict(changed[2], **{key: value})
            with self.subTest(field=key, value=value), self.assertRaises(AssertionError):
                probe.check_positions(changed, self.frames, self.pixels)
        for data in (self.mapping[:-1], self.mapping[::-1], self.mapping * 2):
            with self.assertRaises(AssertionError):
                probe.check_positions(data, self.frames, self.pixels)
        with self.assertRaises(AssertionError):
            probe.check_positions(self.mapping, self.frames, self.pixels[::-1])

    def test_schedule_order_and_terminal_rows(self):
        def read(rows, record=self.run):
            return probe.decoder_pixels(iter(rows), self.frames, record, self.pixels[:2])

        self.assertEqual(read(self.rows), self.pixels)
        for row, col, value in ((0, 1, "time"), (1, 1, "101"), (2, 0, "1"), (2, 1, "113"),
                                (2, 3, "110"), (2, 4, "151"), (1, 5, "d" * 64), (4, 5, "e" * 63),
                                (3, 3, "124.0"), (4, 4, "١٥٥"), (3, 4, "9" * 21)):
            broken = [r.copy() for r in self.rows]
            broken[row][col] = value
            with self.subTest(row=row, column=col), self.assertRaises(AssertionError):
                read(broken)
        for rows in (self.rows[:-1], self.rows[1:], self.rows + self.rows[1:], self.rows + [[]],
                     self.rows[:3] + self.rows[2:3] + self.rows[4:]):
            with self.assertRaises(AssertionError):
                read(rows)
        for key, value in (("exitCode", 1), ("checkedPictures", 1),
                           ("timing", dict(self.run["timing"], lastOutputNs=156))):
            with self.assertRaises(AssertionError):
                read(self.rows, dict(self.run, **{key: value}))

    def test_two_full_runs_required_including_the_last_unsampled_pixel(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            second = dict(self.run, checkedPictures=4, command=probe.decoder_command("ffmpeg", 1))
            report = dict(frames=4, seconds=1800, referencePictures=2, matchingOutputs=4,
                          compressedBytes=8, runs=[self.run, second])

            def write(threads):
                with (root / f"decode-{threads}.csv").open("w", encoding="ascii", newline="") as log:
                    csv.writer(log).writerows(self.rows)

            def read(data):
                (root / "summary.json").write_text(json.dumps(data), encoding="utf-8")
                return probe.isolated_outputs(root, self.frames, self.pixels[:2])

            write(2)
            write(1)
            self.assertEqual(read(report), self.pixels)
            for key, value in (("seconds", 30), ("matchingOutputs", 3), ("frames", 5), ("compressedBytes", 9),
                               ("referencePictures", 3), ("runs", [self.run]), ("runs", [self.run, self.run])):
                with self.subTest(key=key), self.assertRaises(AssertionError):
                    read(dict(report, **{key: value}))
            self.rows[-1][-1] = "c" * 64
            write(1)
            with self.assertRaisesRegex(AssertionError, "output 4"):
                read(report)

    def test_wraps_size_and_digests_precede_external_mapping(self):
        # Reusing the same content must not shorten the required sequence by a single frame.
        frames = [self.frames[0]] * 69632
        with TemporaryDirectory() as tmp, patch.object(probe, "isolated_outputs", return_value=[self.pixels[0]] * len(frames)), \
                patch.object(probe, "recording_map") as mapper:
            folder = Path(tmp)
            path = folder / "source.hevc"
            args = SimpleNamespace(replay=folder, decoder=folder, hevc=path)
            with patch.object(probe, "reference", return_value=(frames[:-1], self.pixels[:2])), \
                    self.assertRaisesRegex(AssertionError, "wrap"):
                probe.verify(args, folder, {})
            with patch.object(probe, "reference", return_value=(frames, self.pixels[:2])):
                for final, cause in ((b"", "size"), (b"aaa", "size"), (b"ab", "69632")):
                    path.write_bytes(b"aa" * 69631 + final)
                    with self.subTest(final=final), self.assertRaisesRegex(AssertionError, cause):
                        probe.verify(args, folder, {})
            mapper.assert_not_called()

    def test_long_run_does_not_change_the_short_recording_timeout(self):
        with patch("hevc_recording_map.subprocess.run",
                   return_value=subprocess.CompletedProcess([], 0, b"ok", b"")) as tool:
            for timeout, options in ((300, {}), (3600, dict(timeout=probe.TOOL_SECONDS)), (300, {})):
                self.assertEqual(run_tool(["ffprobe"], **options), "ok")
                self.assertEqual(tool.call_args.kwargs["timeout"], timeout)
