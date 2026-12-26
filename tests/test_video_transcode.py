"""Guard the link between the simulator launcher and the bounded throughput probe."""
import hashlib
import io
from pathlib import Path
import subprocess
import sys
import tempfile
import threading
import unittest
from unittest.mock import Mock, patch

import check_simulated_video_encoder as bench
from simulator.server.video_streamer import VideoStreamer, hevc_stream_command


class VideoTranscodeTests(unittest.TestCase):
    @patch("simulator.server.video_streamer.os.process_cpu_count", create=True, return_value=16)
    def test_probe_uses_actual_launcher_arguments(self, _processors):
        video = "folder with spaces/测试.mp4"
        expected = [
            "ffmpeg", "-re", "-stream_loop", "-1", "-threads", "2", "-i", video,
            "-c:v", "libx265", "-preset", "ultrafast",
            "-x265-params", "keyint=15:min-keyint=15:scenecut=0:rc-lookahead=0:bframes=0:cutree=0:frame-threads=2:pools=8",
            "-bsf:v", "hevc_mp4toannexb",
            "-an", "-flush_packets", "1", "-f", "hevc", "-"]
        stream = Mock(ffmpeg_process=None, current_video=video, running=True, is_streaming=True,
                      _process_lock=threading.Lock())
        with patch("simulator.server.video_streamer.subprocess.Popen") as popen:
            self.assertTrue(VideoStreamer._start_ffmpeg(stream))
            self.assertEqual(popen.call_args.args, (expected,))
            self.assertEqual(popen.call_args.kwargs["stdout"], subprocess.PIPE)
            self.assertIs(stream.ffmpeg_process, popen.return_value)
        for stage in bench.STAGES:
            cmd = bench.command(Path(video), 60, stage, Path("stats"))
            self.assertNotIn("-stream_loop", cmd)
            self.assertNotIn("-re", cmd)
            output = ["-an", "-f", "null", "-"] if stage == "decode" else expected[8:]
            self.assertEqual(cmd[cmd.index("-threads"):],
                             [*expected[4:7], str(Path(video)), "-frames:v", "60", *output])

    def test_pool_limit_never_requests_more_workers_on_small_hosts(self):
        for processors in (None, 1, 4, 8, 9, 16, 64):
            with self.subTest(processors=processors), patch(
                    "simulator.server.video_streamer.os.process_cpu_count", create=True, return_value=processors):
                cmd = hevc_stream_command("video")
                params = cmd[cmd.index("-x265-params") + 1].split(":")
                pools = [part for part in params if part.startswith("pools=")]
                self.assertEqual(pools, ["pools=8"] if processors and processors > 8 else [])

    def test_invalid_budget_and_launcher_drift(self):
        for count in (0, -1, True, 1.0, 4097):
            with self.subTest(count=count), self.assertRaises(AssertionError):
                bench.command("x", count, "read", "stats")
        with patch.object(bench, "hevc_stream_command", return_value=["ffmpeg", "-i", "x"]):
            with self.assertRaisesRegex(AssertionError, "Recheck"):
                bench.command("x", 1, "extract", "stats")

    def test_exit_and_progress(self):
        start = "frame=1\ndup_frames=0\ndrop_frames=0\ntotal_size=3\nprogress=continue\n"
        end = "frame=2\ndup_frames=0\ndrop_frames=0\ntotal_size=6\nprogress=end\n"
        self.assertEqual(bench.check_progress(0, "", start + end, 2, True)["frame"], "2")
        bench.check_progress(0, "", end.replace("total_size=6", "total_size=N/A"), 2, False)
        for code, diagnostic in ((1, ""), (0, "[error] broken input"), (0, "Unknown option: foo"),
                                 (0, "x265 [fatal]"), (0, "[panic]"), (0, "Error setting option")):
            with self.subTest(diagnostic=diagnostic), self.assertRaises(AssertionError):
                bench.check_progress(code, diagnostic, end, 2, True)
        for bad in ("", start, start + start.replace("frame=1", "frame=0") + end, end + start,
                    start.replace("dup_frames=0", "dup_frames=1") + end,
                    end.replace("frame=2", "frame=2\nframe=2"), end.replace("frame=2", "frame=1"),
                    end.replace("frame=2", "frame=3"), end.replace("frame=2", "frame:-1"),
                    end.replace("drop_frames=0", "drop_frames=1"), end.replace("progress=end", "progress=?"),
                    end.replace("size=6", "size=0"), end.replace("size=6", "size=N/A"),
                    end.replace("size=6", f"size={bench.MAX_BYTES + 1}")):
            with self.subTest(progress=bad), self.assertRaises(AssertionError):
                bench.check_progress(0, "", bad, 2, True)

    def test_uses_effective_frame_threads_and_delay(self):
        threads = "x265 [info]: frame threads / pool features  : 2 / wpp(34 rows)\n"
        delays = "x265 [info]: Lookahead / bframes / badapt   : 0 / 0 / 0\n"
        mode = bench.encoder_mode(threads + delays)
        self.assertEqual(mode, dict(frameThreads=2, lookaheadFrames=0, bFrames=0, poolThreads=None))
        bench.check_encoder_mode(mode)
        pool = "x265 [info]: Thread pool created using 8 threads\n"
        bench.check_encoder_mode(bench.encoder_mode(pool + threads + delays), limited=True)
        for actual in ("", pool * 2, pool.replace("8 threads", "16 threads")):
            with self.subTest(actual=actual), self.assertRaises(AssertionError):
                bench.check_encoder_mode(bench.encoder_mode(actual + threads + delays), limited=True)
        for diagnostic in ("", threads, delays, threads * 2 + delays, threads + delays * 2):
            with self.subTest(diagnostic=diagnostic), self.assertRaises(AssertionError):
                bench.encoder_mode(diagnostic)
        for diagnostic in (threads.replace("2 /", "1 /") + delays,
                           threads + delays.replace("0 / 0 /", "0 / 1 /"),
                           threads + delays.replace("0 / 0 /", "4 / 0 /")):
            with self.subTest(diagnostic=diagnostic), self.assertRaises(AssertionError):
                bench.check_encoder_mode(bench.encoder_mode(diagnostic))

    def test_pipe_boundaries_and_flush(self):
        unit = b"\x00\x00\x01\x02\x01\x80"
        pipe = Mock()
        pipe.read1.side_effect = [unit[:2], unit[2:] + unit[:1], unit[1:], b""]
        data, sizes = bytearray(), []
        bench.read_output(pipe, data, sizes)
        self.assertEqual(data, unit * 2)
        self.assertEqual(sizes, [len(unit)] * 2)
        with patch.object(bench, "MAX_FRAMES", 1), self.assertRaisesRegex(AssertionError, "Too many"):
            bench.read_output(io.BytesIO(unit * 2), bytearray(), [])

    def test_probe_must_agree_with_extraction(self):
        capture = b"abbbc"
        sizes = [1, 3, 1]
        packets = [dict(pos=str(pos), size=str(size), data_hash="SHA256:" + hashlib.sha256(
            capture[pos:pos + size]).hexdigest(), flags="K_" if pos == 0 else "__")
                   for pos, size in zip([0, 1, 4], sizes)]
        stream = dict(width=1920, height=1080, codec_name="hevc", r_frame_rate="60/1",
                      nb_read_frames="3", has_b_frames=0)
        meta = dict(streams=[stream], packets=packets)
        self.assertEqual([u["bytes"] for u in bench.check_packets(capture, sizes, meta)], sizes)
        for change in (dict(width=1919), dict(height=720), dict(codec_name="h264"),
                       dict(r_frame_rate="30/1"), dict(nb_read_frames="2"), dict(has_b_frames=1)):
            with self.subTest(change=change), self.assertRaises(AssertionError):
                bench.check_packets(capture, sizes, dict(meta, streams=[dict(stream, **change)]))
        for change in (dict(pos="2"), dict(size="1"), dict(data_hash=""), dict(flags="K_")):
            with self.subTest(change=change), self.assertRaises(AssertionError):
                bench.check_packets(capture, sizes, dict(meta, packets=[
                    packets[0], dict(packets[1], **change), packets[2]]))
        with self.assertRaises(AssertionError):
            bench.check_packets(capture, sizes, dict(meta, packets=packets[:-1]))
        with self.assertRaises(AssertionError):
            bench.check_packets(capture + b"x", sizes, meta)

    def test_child_reaped_on_timeout_and_read_limit(self):
        original = subprocess.Popen
        children = []

        def launch(*args, **kwargs):
            child = original(*args, **kwargs)
            children.append(child)
            return child

        with tempfile.TemporaryDirectory() as tmp, patch.object(bench.subprocess, "Popen", launch):
            with self.assertRaises(TimeoutError):
                bench.measure([sys.executable, "-c", "import time; time.sleep(12)"],
                              "read", Path(tmp), 1, timeout=0.15)
            with patch.object(bench, "MAX_BYTES", 4), self.assertRaisesRegex(AssertionError, "budget"):
                bench.measure([sys.executable, "-c", "import sys; sys.stdout.buffer.write(b'x'*1000000)"],
                              "read", Path(tmp), 1, timeout=6)
        self.assertEqual(len(children), 2)
        for child in children:
            self.assertIsNotNone(child.returncode)
            self.assertTrue(child.stdout.closed)
