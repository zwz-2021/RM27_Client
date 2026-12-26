"""Bounded pending pictures and one in-flight pipe read on the real simulator worker."""
import threading
import unittest
from unittest.mock import Mock, patch

from simulator.server.video_streamer import VideoStreamer


class ReleaseScheduleTest(unittest.TestCase):
    def timed_wait(self, timeout, arrival, late):
        sender = VideoStreamer()
        self.addCleanup(sender.stop)
        reader = Mock()
        now = 0.0
        blocks = []

        def coarse(batch, timeout):
            nonlocal now
            self.assertEqual(batch, [reader])
            blocks.append(round(timeout * 1000))
            if arrival <= now + timeout:
                now = arrival
                return Mock(done={reader})
            now += timeout + late
            return Mock(done=set())

        def pause(delay):
            nonlocal now
            self.assertGreater(delay, 0)
            self.assertLessEqual(delay, .002)
            now += delay

        reader.done.side_effect = lambda: now >= arrival
        with patch("simulator.server.video_streamer.time") as clock, \
                patch("simulator.server.video_streamer.wait", side_effect=coarse):
            clock.monotonic.side_effect = lambda: now
            clock.sleep.side_effect = pause
            ready = sender._wait_for_read(reader, timeout)
        self.assertLessEqual(clock.sleep.call_count, 14)
        return ready, round(now * 1000, 3), blocks, clock.sleep.call_count

    def test_fast_read_and_ready_near_deadline(self):
        self.assertEqual(self.timed_wait(.082, .016, .014), (True, 16, [57], 0))
        self.assertEqual(self.timed_wait(.082, .074, .014), (True, 75, [57], 2))
        self.assertEqual(self.timed_wait(.008, .003, 0), (True, 4, [], 2))

    def test_late_condition_return_does_not_add_another_tick_at_deadline(self):
        self.assertEqual(self.timed_wait(.082, .095422, .014), (False, 82, [57], 6))
        self.assertEqual(self.timed_wait(.082, .190, .035), (False, 92, [57], 0))
        self.assertEqual(self.timed_wait(.003, .05, 0), (False, 3, [], 2))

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

        def wait_for(request, timeout):
            nonlocal now
            delays.append(round(timeout * 1000))
            if request is partial:
                now = .020
                return True
            self.assertIs(request, slow)
            now += timeout
            return False

        def eof():
            nonlocal now
            now = .189
            return b""

        partial.result.return_value = b"fragment"
        slow.result.side_effect = eof
        with patch("simulator.server.video_streamer.time") as clock, \
                patch.object(sender, "_wait_for_read", side_effect=wait_for):
            clock.monotonic.side_effect = lambda: now
            sent = [(picture, round(now * 1000)) for picture in sender._frames(process, reader)]
        self.assertEqual(sent, [(b"a", 0), (b"b", 50), (b"c", 100), (b"d", 189)])
        self.assertEqual(delays, [50, 30, 50])
        partial.result.assert_called_once()
        slow.result.assert_called_once()
        sender.frame_extractor.flush.assert_called_once()

    def single_reads(self, delay_ms, wakeup_ms):
        # Real Annex B extraction: the first three slices complete one picture.
        # Subsequent reads each complete one more. Split a start code before
        # the delayed read, without resetting the existing release deadline.
        sender = VideoStreamer()
        self.addCleanup(sender.stop)
        process, reader = Mock(), Mock()
        sender._log = Mock()
        sender.running = sender.is_streaming = True
        sender.ffmpeg_process = process
        pictures = [bytes.fromhex("000001020180") + bytes([n]) for n in range(49, 60)]
        process.stdout.read1.return_value = b"".join(pictures[:3])
        resume = 48 + delay_ms
        arrivals = [(16, pictures[3]), (32, pictures[4]), (48, pictures[5]),
                    (54, pictures[6][:2]), (resume, pictures[6][2:])]
        arrivals.extend((resume + 16 * i, data) for i, data in enumerate([*pictures[7:], b""], 1))
        stream = iter(arrivals)
        now = 0
        requests = []

        def submit(*_):
            at, chunk = next(stream)
            request = Mock(at=at / 1000)
            requests.append(request)

            def result():
                nonlocal now
                now = max(request.at, now)
                return chunk
            request.result.side_effect = result
            return request

        def wait_for(request, timeout):
            nonlocal now
            if request.at <= now + timeout:
                now = max(now, request.at)
                return True
            now += timeout + wakeup_ms / 1000
            return False

        reader.submit.side_effect = submit
        with patch("simulator.server.video_streamer.time") as clock, \
                patch.object(sender, "_wait_for_read", side_effect=wait_for):
            clock.monotonic.side_effect = lambda: now
            sent = [(frame, round(now * 1000)) for frame in sender._frames(process, reader)]
        self.assertEqual([p for p, _ in sent], pictures)
        self.assertEqual(len(requests), len(arrivals))
        for request in requests:
            request.result.assert_called_once()
        process.stdout.read1.assert_called_once()
        return [t for _, t in sent]

    def test_ready_pictures_keep_normal_cadence_and_drain_in_order(self):
        self.assertEqual(self.single_reads(16, 0),
                         [32, 48, 64, 80, 96, 112, 128, 144, 144, 144, 144])

    def test_filled_queue_bridges_a_quarter_second_read(self):
        for delay in (0, 15):
            with self.subTest(wakeup_ms=delay):
                times = self.single_reads(260, delay)
                self.assertLessEqual(max(b - a for a, b in zip(times, times[1:])), 100, times)
                self.assertEqual(times[:5], [32, 48, 130 + delay, 212 + delay, 308])
                self.assertEqual(times[5:], [356, 372, 388, 388, 388, 388])

    def test_read_longer_than_two_reserved_pictures_leaves_a_real_gap(self):
        times = self.single_reads(350, 0)
        self.assertEqual(times[:5], [32, 48, 130, 212, 398])
        self.assertEqual(max(b - a for a, b in zip(times, times[1:])), 186)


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

    def test_pause_and_stop_with_both_reserves_after_two_sends(self):
        frames = [bytes.fromhex("000001020180") + bytes([n]) for n in range(49, 53)]
        process = self.pipe(frames[3], prefix=b"".join(frames[:3]))
        paused = threading.Event()

        def pause_after_second(data):
            self.send(data)
            if len(self.deliveries) == 2:
                self.sender.pause()
                paused.set()

        self.sender._send_frame = pause_after_second
        self.sender.ffmpeg_process = process
        self.sender.is_streaming = True
        self.sender.start()
        self.assertTrue(paused.wait(3))
        self.assertTrue(self.sender.paused)
        self.assertFalse(process.in_read.wait(.2))
        self.assertEqual(self.deliveries, frames[:2])
        self.sender.stop_streaming()
        self.assertTrue(process.finished.is_set())
        self.sender.resume()
        self.sender.stop()
        self.assertEqual(self.deliveries, frames[:2])
        self.assertFalse(self.sender.error)
        process.stdout.close.assert_called_once()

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
