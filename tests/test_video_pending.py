"""Bounded pending pictures and one in-flight pipe read on the real simulator worker."""
import threading
import unittest
from unittest.mock import Mock, patch

from simulator.server.video_streamer import VideoStreamer


class ReleaseScheduleTest(unittest.TestCase):
    def test_partial_read_does_not_extend_deadline_and_a_slow_read_releases_both(self):
        process, reader = Mock(), Mock()
        sender = VideoStreamer()
        self.addCleanup(sender.stop)
        sender._log = Mock()
        sender.running = sender.is_streaming = True
        sender.ffmpeg_process = process
        sender.frame_extractor = Mock()
        sender.frame_extractor.push.side_effect = [[b"a", b"b", b"c"], []]
        sender.frame_extractor.flush.return_value = [b"d"]
        process.stdout.read1.return_value = b"initial batch"
        # Next read completes after 20 ms without a picture. The one after
        # that does not finish until 189 ms, then EOF drains the final AU.
        partial, slow = Mock(), Mock()
        reader.submit.side_effect = [partial, slow]
        now = 0
        delays = []

        def wait_for(requests, timeout):
            nonlocal now
            delays.append(round(timeout * 1000))
            request, = requests
            if request is partial:
                now = .020
                return Mock(done={partial})
            self.assertIs(request, slow)
            now += timeout
            return Mock(done=set())

        def eof():
            nonlocal now
            now = .189
            return b""

        partial.result.return_value = b"fragment"
        slow.result.side_effect = eof
        with patch("simulator.server.video_streamer.time") as clock, \
                patch("simulator.server.video_streamer.wait", side_effect=wait_for):
            clock.monotonic.side_effect = lambda: now
            sent = [(picture, round(now * 1000)) for picture in sender._frames(process, reader)]
        self.assertEqual(sent, [(b"a", 0), (b"b", 50), (b"c", 100), (b"d", 189)])
        self.assertEqual(delays, [50, 30, 50])
        partial.result.assert_called_once()
        slow.result.assert_called_once()
        sender.frame_extractor.flush.assert_called_once()


class PendingPictureTest(unittest.TestCase):
    def setUp(self):
        self.sender = VideoStreamer()
        self.sender._log = Mock()
        self.addCleanup(self.close_sender)
        self.sent = threading.Event()
        self.deliveries = []
        self.sender._send_frame = self.send
        self.sender._SEND_INTERVAL_LIMIT = .05

    def close_sender(self):
        self.sender.stop()
        self.assertFalse(self.sender._worker.is_alive())
        self.assertIsNone(self.sender.ffmpeg_process)

    def send(self, data):
        self.deliveries.append(data)
        self.sent.set()

    def pipe(self, picture, *, prefix=b""):
        # Three first slices yield one complete AU. Keep stdout open forever
        # after that, until the same process is terminated.
        process = Mock()
        process.in_read = threading.Event()
        process.finished = threading.Event()
        process.threads = []
        process.poll.return_value = None
        process.terminate.side_effect = process.finished.set
        process.wait.return_value = 0

        def read(_size):
            process.threads.append(threading.current_thread())
            if len(process.threads) == 1:
                return prefix + picture * 3
            process.in_read.set()
            if not process.finished.wait(5):
                raise TimeoutError("Process was never reaped")
            return b""

        process.stdout.read1.side_effect = read
        return process

    def start(self, process):
        self.sender.ffmpeg_process = process
        self.sender.is_streaming = True
        self.sender.start()
        self.assertTrue(process.in_read.wait(3))

    def test_timeout_releases_the_only_picture_while_read_is_still_pending(self):
        picture = bytes.fromhex("00000102018034")
        process = self.pipe(picture)
        self.start(process)
        self.assertTrue(self.sent.wait(3))
        self.assertFalse(process.finished.is_set())
        self.assertEqual(self.deliveries, [picture])
        self.sender.stop()
        self.assertEqual(len(process.threads), 2)
        self.assertTrue(all(not t.is_alive() for t in process.threads))
        process.stdout.close.assert_called_once()
        self.assertFalse(self.sender.error)

    def test_two_releases_during_one_read_preserve_order(self):
        first = bytes.fromhex("00000102018031")
        second = bytes.fromhex("00000102018032")
        process = self.pipe(second, prefix=first)
        done = threading.Event()

        def collect(frame):
            self.send(frame)
            if len(self.deliveries) == 2:
                done.set()

        self.sender._send_frame = collect
        self.start(process)
        self.assertTrue(done.wait(3))
        self.assertEqual(len(process.threads), 2)
        self.assertFalse(process.finished.is_set())
        self.assertEqual(self.deliveries, [first, second])

    def test_pause_while_reading_and_resume(self):
        picture = bytes.fromhex("00000102018035")
        process = self.pipe(picture)
        # Pause from inside the first read before its data can be used.
        read = process.stdout.read1.side_effect

        def pause_then_read(size):
            if not process.threads:
                self.sender.pause()
                process.in_read.set()
            return read(size)
        process.stdout.read1.side_effect = pause_then_read
        self.start(process)
        self.assertTrue(self.sender.paused)
        self.assertFalse(self.sent.wait(.15))
        self.sender.resume()
        self.assertTrue(self.sent.wait(3))
        self.assertEqual(self.deliveries, [picture])

    def test_stop_with_two_pending_discards_old_pictures_and_old_eof(self):
        first = self.pipe(bytes.fromhex("00000102018036"), prefix=bytes.fromhex("00000102018035"))
        picture = bytes.fromhex("00000102018037")
        second = self.pipe(picture)
        self.sender._SEND_INTERVAL_LIMIT = 5
        with patch("simulator.server.video_streamer.subprocess.Popen", return_value=second):
            self.start(first)
            self.sender.stop_streaming()
            self.assertTrue(first.finished.is_set())
            self.sender._SEND_INTERVAL_LIMIT = .05
            self.sender.current_video = __file__
            self.assertTrue(self.sender.start_streaming())
            self.assertTrue(second.in_read.wait(3))
            self.assertTrue(self.sent.wait(3))
            self.assertEqual(self.deliveries, [picture])
            self.assertFalse(self.sender.error)
            self.sender.stop_streaming()
        for process in (first, second):
            process.stdout.close.assert_called_once()

    def test_error_while_reading_releases_pipe_before_worker_join(self):
        process = self.pipe(bytes.fromhex("00000102018038"))
        self.sender._send_frame = Mock(side_effect=OSError("test datagram failed"))
        self.start(process)
        self.assertTrue(process.finished.wait(3))
        self.assertFalse(self.sender.is_streaming)
        self.assertIn("test datagram failed", self.sender.error)
        self.sender.stop()
        self.assertTrue(all(not t.is_alive() for t in process.threads))


if __name__ == "__main__":
    unittest.main()
