"""Real packet boundaries and independent reordered prefixes for the pacing check."""
from io import BytesIO
from pathlib import Path
import struct
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock, patch
import json

from check_simulated_video_pacing import MeasuredSocket
from video_replay_latency import ReplayCapture, measure_prefix, verify_replay


def sample():
    # Inputs 2 and 3 swap within the prefix. Input 31 maps to output 33
    # and input 33 maps back to output 31. Outputs 1 and 2 are identical.
    order = list(range(1, 35))
    order[1], order[2] = 3, 2
    order[30], order[32] = 33, 31
    hashes = [f"{max(2, i):064x}" for i in range(1, 35)]
    mapping = [dict(inputIndex=i, outputIndex=j, size=2, encodedSha256=f"{i:064x}", pixelSha256=hashes[j-1])
               for i, j in enumerate(order, 1)]
    sent = [dict(index=i, frameId=i-1, bytes=2, sha256=f"{i:064x}") for i in range(1, 33)]
    inputs = [dict(row, assembledNs=row["index"] * 10) for row in sent]
    pictures = [dict(index=i, width=1920, height=1080, sha256=hashes[i-1], presentedNs=i * 10 + 12)
                for i in range(1, 33)]
    pictures[4]["presentedNs"] = None
    return mapping, sent, inputs, pictures


class ReplayLatencyTest(unittest.TestCase):
    def test_repeated_pixels_swaps_and_cross_boundary_do_not_shift_times(self):
        result = measure_prefix(*sample())
        self.assertEqual(len(result), 32)
        self.assertEqual([item["durationNs"] for item in result[:5]], [12, 22, 2, 12, None])
        self.assertEqual(result[4]["status"], "undelivered")
        self.assertEqual(result[30]["status"], "unknown")
        self.assertEqual(result[30]["outputIndex"], 33)
        self.assertIsNone(result[30]["durationNs"])
        self.assertEqual(result[31]["durationNs"], 12)

    def test_reject_different_sends_and_wrong_pixels_even_from_unsampled_input(self):
        for group, row, field, value in ((0, 0, "outputIndex", 2), (0, 0, "inputIndex", 2), (1, 1, "frameId", 0),
                                         (2, 3, "bytes", 3), (2, 10, "sha256", "b"*64),
                                         (3, 30, "sha256", "e"*64), (3, 1, "index", 1)):
            with self.subTest(field=field), self.assertRaises(AssertionError):
                args = sample()
                args[group][row][field] = value
                measure_prefix(*args)
        for group in range(1, 4):
            with self.assertRaises(AssertionError):
                args = sample()
                args[group].pop()
                measure_prefix(*args)

    def test_negative_reordered_duration_fails_with_evidence_and_no_retained_clip(self):
        for first_delivery in (32, 29):
            mapping, sent, inputs, pictures = sample()
            pictures[1]["presentedNs"] = first_delivery
            rows = [dict(event="video.bound"), dict(event="video.input_samples", detail=json.dumps(inputs)),
                    dict(event="video.decode_summary")]
            capture = ReplayCapture()
            frames = []
            for i in range(34):
                capture.record(struct.pack("!HHI", i, 0, 2) + b"ab")
                frames.append((i, 2, 1, 11, 22))
            report = {}
            with TemporaryDirectory() as tmp, patch("video_replay_latency.recording_map",
                                                     return_value=(mapping, "f"*64)) as reference:
                folder = Path(tmp)
                if first_delivery == 29:
                    with self.assertRaisesRegex(AssertionError, "Unverified"):
                        verify_replay(capture, frames, rows, sent, pictures, folder, report)
                    data = json.loads((folder / "sample-latency.json").read_bytes())
                    self.assertIn("precedes", data[2]["reason"])
                    self.assertIsNone(data[2]["durationNs"])
                else:
                    verify_replay(capture, frames, rows, sent, pictures, folder, report)
                    counts = report["sampleLatency"]
                    self.assertEqual([counts[k] for k in ("delivered", "undelivered", "unknown", "unsampled")],
                                     [30, 1, 1, 2])
                    self.assertEqual(counts["measuredFraction"], 30/34)
                self.assertFalse(reference.call_args.args[0].exists())
                self.assertEqual(capture.packets, [])

    def test_write_only_complete_original_packets(self):
        a = struct.pack("!HHI", 0, 0, 1393) + b"a"*1392
        b = struct.pack("!HHI", 0, 1, 1393) + b"b"
        c = struct.pack("!HHI", 1, 0, 1) + b"c"
        frames = [(0, 1393, 2, 10, 20), (1, 1, 1, 30, 31)]
        capture = ReplayCapture()
        for packet in [a, b, c]:
            capture.record(packet)
        stream = BytesIO()
        capture.write_clip(stream, frames)
        self.assertEqual(stream.getvalue(), b"a"*1392 + b"bc")
        for packets in ([a, b], [a, c, b], [a, b, c, c], [a, b[:-1], c], [a, a, c], [a, b, b]):
            capture = ReplayCapture()
            for packet in packets:
                capture.record(packet)
            with self.assertRaises(AssertionError):
                capture.write_clip(BytesIO(), frames)

    def test_short_or_failed_send_and_disabled_capture(self):
        sock = Mock()
        measured = MeasuredSocket(sock)
        packet = struct.pack("!HHI", 0, 0, 2) + b"ok"
        sock.sendto.return_value = len(packet)
        measured.sendto(packet, ("127.0.0.1", 1234))
        self.assertIsNone(measured.capture)
        measured.capture = ReplayCapture()
        sock.sendto.return_value = len(packet) - 1
        with self.assertRaises(AssertionError):
            measured.sendto(packet, None)
        sock.sendto.side_effect = OSError("unavailable")
        with self.assertRaises(OSError):
            measured.sendto(packet, None)
        self.assertEqual(measured.capture.packets, [])

    def test_limits_fail_without_retaining_more_data(self):
        packet = struct.pack("!HHI", 0, 0, 1) + b"z"
        for key, limit in (("MAX_PACKETS", 1), ("MAX_BYTES", len(packet))):
            capture = ReplayCapture()
            setattr(capture, key, limit)
            capture.record(packet)
            capture.write_clip(BytesIO(), [(0, 1, 1, 0, 1)])
            capture.record(packet)
            capture.record(packet)
            self.assertEqual(capture.size, len(packet))
            with self.assertRaisesRegex(AssertionError, "budget"):
                capture.write_clip(BytesIO(), [(0, 1, 1, 0, 1)])
