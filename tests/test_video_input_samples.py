"""Independent checks for the selected simulator's bounded input log."""
from copy import deepcopy
import json
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from video_input_samples import check_inputs, observe_sender


class VideoInputTest(unittest.TestCase):
    def setUp(self):
        self.expected = [
            dict(index=1, frameId=65535, bytes=3,
                 sha256="3cd0a1300d20d8d433a93b8968ec5e291fed0dafba29b29a2a238104d350b36a"),
            dict(index=2, frameId=0, bytes=3,
                 sha256="ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"),
        ]
        self.samples = [dict(row, assembledNs=10 + i) for i, row in enumerate(self.expected)]

    @staticmethod
    def session(items, accepted):
        return [dict(event="video.input_samples", detail=json.dumps(items)),
                dict(event="video.decode_queue", detail=json.dumps(dict(accepted=accepted)))]

    def test_sender_forwards_actual_arguments_and_stops_at_32(self):
        original = Mock(return_value=(1, 11))
        module = SimpleNamespace(send_video_frame=original)
        with observe_sender(module) as sent:
            for i in range(35):
                frame = bytes.fromhex("00ff7e") if i == 0 else b"abc"
                self.assertEqual(module.send_video_frame(None, "target", 65535 + i, frame), (1, 11))
                original.assert_called_with(None, "target", 65535 + i, frame)
        self.assertIs(module.send_video_frame, original)
        self.assertEqual(sent[:2], self.expected)
        self.assertEqual(len(sent), 32)
        self.assertEqual(original.call_count, 35)
        check_inputs(self.session([dict(x, assembledNs=i) for i, x in enumerate(sent)], 35), [sent])

    def test_send_failure_does_not_add_input_or_leave_observer(self):
        original = Mock(side_effect=OSError())
        module = SimpleNamespace(send_video_frame=original)
        with self.assertRaises(OSError), observe_sender(module) as sent:
            module.send_video_frame(None, "target", 1, b"abc")
        self.assertEqual(sent, [])
        self.assertIs(module.send_video_frame, original)

    def test_times_restart_only_between_sessions(self):
        rows = self.session(self.samples, 2)
        next_session = self.session([dict(self.samples[0], assembledNs=0)], 1)
        check_inputs(rows + next_session, [self.expected, self.expected[:1]])
        for incomplete in (rows, rows + rows, rows + next_session[:-1]):
            with self.assertRaises(AssertionError):
                check_inputs(incomplete, [self.expected, self.expected[:1]])

    def test_reject_bad_clock_wrong_bytes_unexpected_fields_and_overflow(self):
        for key, value in [("assembledNs", 9), ("assembledNs", True), ("assembledNs", None),
                           ("index", 1), ("frameId", 65535), ("sha256", "0" * 64), ("bytes", 2),
                           ("port", 3334), ("extra", "x" * 8192)]:
            items = deepcopy(self.samples)
            items[1][key] = value
            with self.subTest(key=key, value=str(value)[:8]), self.assertRaises(AssertionError):
                check_inputs(self.session(items, 2), [self.expected])
        for count in (0, 1, 2.0, 3):
            with self.assertRaises(AssertionError):
                check_inputs(self.session(self.samples, count), [self.expected])
        with self.assertRaises(AssertionError):
            check_inputs(self.session(self.samples[:1] * 33, 33), [self.expected[:1] * 33])
