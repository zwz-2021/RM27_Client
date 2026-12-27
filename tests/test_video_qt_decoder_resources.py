"""Independent Qt decoder fixtures. No real process, video or wall-clock delay is needed."""
from copy import deepcopy
from pathlib import Path
import struct
import subprocess
import unittest
from unittest.mock import Mock, patch

from check_video_decoder_resources import decoder_command
from check_video_qt_decoder_resources import HEADER, check_command, check_rows, plan, process_report, wait_until
from live_resources import MIB
from video_decoder_reference import Frame


class ProbeRows(unittest.TestCase):
    def setUp(self):
        self.frames = [Frame(0, 17, "b" * 64), Frame(100, 29, "c" * 64), Frame(200, 3, "e" * 64)]
        self.pixels = ["a" * 64, "b" * 64, "a" * 64]
        self.rows = [
            ["1", "99", "100", "1", "17", "170", self.pixels[0]],
            ["2", "200", "209", "2", "46", "270", self.pixels[1]],
            ["3", "301", "303", "1", "3", "350", self.pixels[2]],
        ]
        self.summary = dict(inputs=3, outputs=3, finishedNs=395)

    def review(self, rows):
        return check_rows(iter([HEADER, *rows]), self.frames, self.pixels, self.summary)

    def test_binary_plan_and_queue_window(self):
        data = plan(self.frames)
        self.assertEqual(len(data), 3 * 48)
        self.assertEqual(struct.unpack(">IQI32s", data[48:96]), (2, 100, 29, b"\xcc" * 32))
        result = self.review(self.rows)
        self.assertEqual((result["peakQueuedFrames"], result["peakQueuedBytes"]), (2, 46))
        self.assertEqual((result["maxActiveGapNs"], result["afterFinalWrite"], result["maxWriteSlipNs"]),
                         (100, 1, 9))

    def test_earliness_queue_output_and_shutdown_are_independently_checked(self):
        for column, value in ((0, "1"), (1, "199"), (1, "210"), (2, "190"), (3, "0"), (3, "3"),
                              (4, "29"), (5, "169"), (5, "351"), (5, "2.0"), (6, self.pixels[0])):
            rows = deepcopy(self.rows)
            rows[1][column] = value
            with self.subTest(column=column, value=value), self.assertRaises(AssertionError):
                self.review(rows)
        for changed in (self.rows[:-1], self.rows + self.rows[:1], self.rows[::-1]):
            with self.assertRaises(AssertionError):
                self.review(changed)
        for key, value in (("outputs", 2), ("inputs", 2), ("finishedNs", 349), ("finishedNs", 17000000000)):
            with patch.dict(self.summary, {key: value}), self.assertRaises(AssertionError):
                self.review(self.rows)


class ProbeObservations(unittest.TestCase):
    def setUp(self):
        ffmpeg = str(Path("ffmpeg.exe").resolve())
        probe = str(Path("RM27_HevcStreamResourceProbe.exe").resolve())
        command = decoder_command(ffmpeg, 2)
        command[-1] = r"\\.\pipe\rm27-hevc-12345678-1234-1234-1234-123456789abc"
        self.run = dict(requestedAt=1, startedAt=1.02, clientPid=11, decoderPid=12, monitorPid=10,
                        clientStartedUs=101, decoderStartedUs=102, command=command, ffmpeg=ffmpeg, probe=probe,
                        exitCode=0, childExited=True, exitedAt=1804)
        self.times = dict(inputStartNs=1, lastWriteNs=1801000000001, maxWriteSlipNs=100000000, outputFps=55)
        self.rows = []
        for sec in range(5, 1801, 5):
            common = dict(privateBytes=40 * MIB, workingSetBytes=41 * MIB, peakWorkingSetBytes=42 * MIB,
                          handles=170, threads=7, cpuUs=sec * 300000, pageFaults=sec)
            self.rows.append(dict(offset=sec, requestedAt=1.03 + sec, at=1.04 + sec,
                                  client=dict(common, pid=11, parentPid=10, startedUs=101, executable=probe),
                                  decoder=dict(common, pid=12, parentPid=11, startedUs=102, executable=ffmpeg)))

    def report(self):
        return process_report(self.rows, self.run, 1800, self.times)

    def test_process_wait_rechecks_an_early_wake_and_reports_exit(self):
        proc = Mock()
        proc.wait.side_effect = subprocess.TimeoutExpired("probe", 1)
        with patch("check_video_qt_decoder_resources.time.monotonic", side_effect=[3, 4.99987, 5]):
            wait_until(proc, 5)
        self.assertEqual(proc.wait.call_count, 2)
        proc.wait.side_effect = None
        with patch("check_video_qt_decoder_resources.time.monotonic", return_value=4), \
                self.assertRaisesRegex(AssertionError, "exited"):
            wait_until(proc, 5)

    def test_exact_named_pipe_command_and_separate_identities(self):
        self.assertTrue(self.report()["passed"])
        cmd = self.run["command"]
        for bad in (decoder_command("ffmpeg.exe", 2), [*cmd[:-1], r"\\.\pipe\other"],
                    [*cmd[:-1], cmd[-1] + "-extra"], decoder_command("ffmpeg.exe", 1)[:-1] + cmd[-1:]):
            with self.assertRaises(AssertionError):
                check_command(bad, self.run["ffmpeg"])
        for key, value in (("clientPid", 10), ("monitorPid", 12), ("clientStartedUs", 100),
                           ("decoderPid", 13), ("childExited", False), ("exitCode", 7),
                           ("exitedAt", 1800), ("startedAt", 1.16)):
            with patch.dict(self.run, {key: value}), self.assertRaises(AssertionError):
                self.report()
        for role, key, value in (("client", "pid", 27), ("decoder", "startedUs", 101),
                                 ("decoder", "parentPid", 10), ("client", "privateBytes", 0)):
            with patch.dict(self.rows[25][role], {key: value}), self.assertRaises(AssertionError):
                self.report()
        with patch.dict(self.rows[0], at=6.01 + 1), self.assertRaises(AssertionError):
            self.report()
        self.rows.pop()
        with self.assertRaises(AssertionError):
            self.report()

    def test_combined_growth_and_run_failures_remain_visible(self):
        # A sub-threshold rise in each process can still fail the combined budget.
        for row in self.rows:
            for key in ("client", "decoder"):
                row[key]["privateBytes"] += 400 * row["offset"]
        self.times.update(maxWriteSlipNs=100000001, outputFps=54.99999)
        r = self.report()
        self.assertFalse(r["passed"])
        self.assertFalse(r["client"]["violations"] or r["decoder"]["violations"])
        self.assertEqual(set(r["violations"]), {"pair.privateBytes.sustained", "pair.privateBytes.late",
                                                "inputSchedule", "decodeRate"})
        for key in ("client", "decoder"):
            self.rows[0][key]["privateBytes"] = 600 * MIB
        failures = self.report()["violations"]
        self.assertTrue({"client.privateBytes", "decoder.privateBytes", "pair.privateBytes"} <= set(failures))
