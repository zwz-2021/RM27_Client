"""Offline Windows process evidence, independent of a live client or an installed psutil."""
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, Mock, patch

from check_simulated_video_pacing import check_pacing
from test_simulated_video_pacing import sample
from video_replay_resources import ReplayResources, own_decoder, summarize


M = 1024 * 1024
CLIENT = Path("bin/RM27_Client.exe").resolve()
FFMPEG = Path("tools/ffmpeg.exe").resolve()


def fixture():
    def stats(pid, cpu):
        return dict(pid=pid, privateBytes=200 * M, workingSetBytes=80 * M, peakWorkingSetBytes=100 * M,
                    handles=120, threads=20, cpuUs=cpu, pageFaults=cpu // 1000)

    rows = []
    for i, (phase, wall) in enumerate((("before", 8), ("playing", 15), ("playing", 20), ("drained", 26))):
        client = dict(stats(11, i * 2_000_000), parentPid=10, executable=str(CLIENT), startedUs=1_000_000)
        driver = dict(productPid=11, hwnd=99, executable=str(CLIENT), startedUtc="1970-01-01T00:00:01.0000000Z",
                      privateBytes=199 * M, workingSetBytes=81 * M, peakWorkingSetBytes=100 * M,
                      handles=119, threads=19)
        row = dict(phase=phase, requestedAt=wall, at=wall + 0.5, client=client, driver=driver,
                   host=dict(availableBytes=1024 * M, totalBytes=16 * 1024 * M, logicalProcessors=16, monitorPid=8))
        if phase == "playing":
            row.update(offset=wall - 10,
                       sender=dict(pid=22, parentPid=5, startedUs=2_000_000, executable=str(FFMPEG)),
                       decoder=dict(stats(21, i * 3_000_000), parentPid=11,
                                    startedUs=3_000_000, executable=str(FFMPEG)))
        rows.append(row)
    return dict(rows=rows, first=10, last=24, owner=5, log_bytes=5000, client_exe=CLIENT, ffmpeg=FFMPEG,
                receipt=dict(observation="closed", launcherPid=10, productPid=11, exitMs=500),
                exited=dict(client=True, sender=True, decoder=True))


class MonitorTest(unittest.IsolatedAsyncioTestCase):
    def monitor(self, directory):
        with patch("video_replay_resources.shutil.which", return_value=str(FFMPEG)):
            resource = ReplayResources(Path(directory), CLIENT)
        resource.probe = Mock()
        resource.query = AsyncMock()
        return resource

    async def test_monitor_termination_cannot_replace_a_playback_error(self):
        with TemporaryDirectory() as folder:
            monitor = self.monitor(folder)
            monitor.probe.wait = AsyncMock(side_effect=[TimeoutError(), 9])
            original = RuntimeError("Replay interrupted")
            await monitor.__aexit__(RuntimeError, original, None)
            monitor.probe.stdin.close.assert_called_once()
            monitor.probe.kill.assert_called_once()
            monitor.query.assert_not_called()
            self.assertIn("code 9", original.__notes__[0])

    async def test_monitor_failure_keeps_the_initial_missing_reply(self):
        with TemporaryDirectory() as folder:
            monitor = self.monitor(folder)
            monitor.probe.wait = AsyncMock(return_value=7)
            monitor.query.side_effect = RuntimeError("Missing reply")
            with self.assertRaisesRegex(RuntimeError, "Missing reply") as captured:
                await monitor.__aexit__(None, None, None)
            self.assertIn("code 7", captured.exception.__notes__[0])
            monitor.probe.stdin.close.assert_called_once()

    async def test_clean_close_requires_monitor_receipt_and_successful_exit(self):
        for code in (0, 7):
            with TemporaryDirectory() as folder:
                monitor = self.monitor(folder)
                monitor.probe.wait = AsyncMock(return_value=code)
                monitor.query.return_value = dict(client=True, sender=True, decoder=True)
                if code:
                    with self.assertRaisesRegex(AssertionError, "monitor exited"):
                        await monitor.__aexit__(None, None, None)
                else:
                    await monitor.__aexit__(None, None, None)
                    self.assertEqual(monitor.exited, monitor.query.return_value)
                monitor.probe.stdin.close.assert_called_once()
                monitor.query.assert_awaited_once_with("closed")
                monitor.probe.kill.assert_not_called()


class ProcessTest(unittest.TestCase):
    def test_unique_direct_software_decoder(self):
        client = Mock(pid=11)
        decoder = Mock(pid=21)
        decoder.exe.return_value = str(FFMPEG)
        decoder.name.return_value = "FFMPEG.EXE"
        decoder.ppid.return_value = 11
        args = ["ffmpeg", "-hwaccel", "none", "-threads", "2", "-filter_threads", "1",
                "-f", "hevc", "-i", "pipe:0", "-f", "yuv4mpegpipe"]
        decoder.cmdline.return_value = args
        for children in ([], [decoder, decoder]):
            client.children.return_value = children
            with self.assertRaises(AssertionError):
                own_decoder(client, FFMPEG)
        client.children.return_value = [decoder]
        self.assertIs(own_decoder(client, FFMPEG), decoder)
        for key in ("-threads", "-filter_threads"):
            i = args.index(key)
            for invalid in (args[:i] + args[i + 2:], args[:i + 1] + ["8"] + args[i + 2:],
                            [*args, key, "8"], args[:i] + args[i + 2:] + args[i:i + 2]):
                decoder.cmdline.return_value = invalid
                with self.subTest(args=invalid), self.assertRaisesRegex(AssertionError, "threads"):
                    own_decoder(client, FFMPEG)
        decoder.cmdline.return_value = args
        for method, wrong in (("ppid", 5), ("exe", "other/ffmpeg.exe"), ("cmdline", ["ffmpeg", "-i", "movie"])):
            child = deepcopy(decoder)
            getattr(child, method).return_value = wrong
            client.children.return_value = [child]
            with self.assertRaises(AssertionError):
                own_decoder(client, FFMPEG)

    def test_separate_processes_and_interval_cpu(self):
        data = fixture()
        data["rows"][0]["driver"]["handles"] = 130
        result = summarize(**data)
        self.assertTrue(result["passed"])
        self.assertEqual(result["samples"], 2)
        self.assertEqual(result["client"]["maxima"]["handles"], 130)
        self.assertEqual(result["client"]["meanCores"], .4)
        self.assertEqual(result["decoder"]["meanCores"], .6)
        self.assertEqual(result["peakCombinedPrivateBytes"], 400 * M)
        self.assertEqual(result["senderPid"], 22)
        self.assertEqual(result["decoder"]["pid"], 21)

    def test_wrong_owner_pid_reuse_executable_window_and_exit(self):
        for role, changes in (
            ("host", dict(availableBytes=-1, logicalProcessors=0, monitorPid=11, totalBytes=10)),
            ("driver", dict(productPid=22, hwnd=123, startedUtc="1970-01-01T00:00:01.500Z", executable=str(FFMPEG))),
            ("client", dict(pid=22, parentPid=5, startedUs=1000001, executable=str(FFMPEG), pageFaults=0)),
            ("decoder", dict(pid=22, parentPid=5, startedUs=3000001, executable="other/ffmpeg.exe")),
            ("sender", dict(pid=21, parentPid=11, startedUs=123, executable=str(CLIENT))),
        ):
            for key, value in changes.items():
                data = fixture()
                data["rows"][2][role][key] = value
                with self.subTest(role=role, key=key), self.assertRaises(AssertionError):
                    summarize(**data)
        for section, changes in (("receipt", dict(observation="error", launcherPid=5, productPid=21, exitMs=-1)),
                                 ("exited", dict(client=False, decoder=False, sender=1))):
            for key, value in changes.items():
                data = fixture()
                data[section][key] = value
                with self.subTest(key=key), self.assertRaises(AssertionError):
                    summarize(**data)

    def test_counter_and_schedule_rejections(self):
        for role in ("client", "decoder", "driver"):
            for key, value in (("threads", True), ("privateBytes", 0), ("handles", 1.0),
                               ("workingSetBytes", 100 * M + 1), ("peakWorkingSetBytes", 99 * M)):
                data = fixture()
                data["rows"][2][role][key] = value
                with self.subTest(role=role, key=key), self.assertRaises(AssertionError):
                    summarize(**data)
        for bad in (False, 0, 3_000_000, -1):
            data = fixture()
            data["rows"][2]["decoder"]["cpuUs"] = bad
            with self.assertRaises(AssertionError):
                summarize(**data)
        for key, value in (("offset", 5), ("offset", 10.0), ("requestedAt", 19.999),
                           ("at", 21.001), ("at", float("nan")), ("phase", "drained")):
            data = fixture()
            data["rows"][2][key] = value
            with self.assertRaises(AssertionError):
                summarize(**data)
        for index in range(4):
            data = fixture()
            data["rows"].pop(index)
            with self.assertRaises(AssertionError):
                summarize(**data)
        for changes in (dict(last=26), dict(last=20), dict(first=8), dict(last=float("inf"))):
            with self.assertRaises(AssertionError):
                summarize(**{**fixture(), **changes})

    def test_individual_maxima_and_combinations_use_unrounded_values(self):
        for role, limits in (("client", dict(handles=1600, threads=96, privateBytes=512 * M, peakWorkingSetBytes=512 * M)),
                             ("decoder", dict(handles=512, threads=48, privateBytes=384 * M, peakWorkingSetBytes=384 * M))):
            for key, limit in limits.items():
                for excess in (0, 1):
                    data = fixture()
                    data["rows"][-1 if role == "client" else 2][role][key] = limit + excess
                    result = summarize(**data)
                    self.assertEqual(result["violations"], [role + "." + key] if excess else [])
        for excess in (0, 1):
            data = fixture()
            data["rows"][1]["driver"]["privateBytes"] = 448 * M + excess
            data["rows"][1]["decoder"]["privateBytes"] = 320 * M
            data["rows"][2]["decoder"]["cpuUs"] = 21_000_000 + excess
            data["log_bytes"] = 2 * M + excess
            result = summarize(**data)
            self.assertEqual(result["violations"], ["pair.privateBytes", "pair.cpu", "client.logBytes"] if excess else [])
            self.assertEqual(result["passed"], not excess)

    def test_two_valid_traces_must_refer_to_the_same_session(self):
        resource = summarize(**fixture())
        status = dict(clockWithinLimit=True, clientDiagnostics=0, productPid=11,
                      hwnd=99, firstFrameAt=10, lastFrameAt=24)
        check_pacing(dict(sample(), resources=resource, statusTraffic=status))
        for field in ("productPid", "hwnd", "firstFrameAt", "lastFrameAt"):
            report = dict(sample(), resources=resource, statusTraffic={**status, field: -1})
            with self.subTest(field=field), self.assertRaisesRegex(AssertionError, "different windows"):
                check_pacing(report)
            self.assertEqual(report["failedChecks"], ["resourceSession"])

    def test_failures_preserve_status_and_video_checks(self):
        for case in (dict(resourceError="Incomplete"), dict(resources=dict(passed=False, violations=["pair.cpu"]))):
            report = dict(sample(), **case, sendOver100ms=1, statusError="No acknowledgements")
            with self.assertRaises(AssertionError):
                check_pacing(report)
            self.assertEqual(set(report["failedChecks"]), {"resources", "status", "sendGap"})
            self.assertEqual(report["displayAverageFps"], 55)


if __name__ == "__main__":
    unittest.main()
