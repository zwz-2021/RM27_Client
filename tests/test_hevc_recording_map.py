"""Independent equal-sized packets, repeated pictures, decoder tags and raw pixel records."""
from copy import deepcopy
import hashlib
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from check_hevc_recording_map import compare_mapping
from hevc_recording_map import encoded_units, match_recording, read_frame_hashes, run_tool


def fixture():
    # The first and third access units are identical. The reordered third
    # picture and the second picture intentionally share a pixel hash.
    units = [dict(offset=2 * i, size=2, encodedSha256=h * 64) for i, h in enumerate("abac")]
    packets = [dict(pos=str(u["offset"]), size="2", data_hash="SHA256:" + u["encodedSha256"]) for u in units]
    tagged = [dict(pts=10 * (i + 1), size="2", data_hash=p["data_hash"]) for i, p in enumerate(packets)]
    frames = [dict(pkt_pos=pos, pkt_size="2", pict_type=kind, width=1920, height=1080, pix_fmt="yuv420p")
              for pos, kind in [(0, "I"), (4, "B"), (6, "B"), (2, "P")]]
    return dict(units=units, packets=packets, frames=frames, tagged_packets=tagged,
                tags=["0 10", "1 30", "2 40", "3 20"], hashes=[h * 64 for h in "deef"])


class RecordingMapTest(unittest.TestCase):
    def test_equal_sized_inputs_and_repeated_pixels(self):
        rows = match_recording(**fixture())
        self.assertEqual([r["outputIndex"] for r in rows], [1, 4, 2, 3])
        self.assertEqual([r["pixelSha256"] for r in rows], [h * 64 for h in "dfee"])
        self.assertEqual([r["offset"] for r in rows], [0, 2, 4, 6])
        self.assertEqual(rows[0]["encodedSha256"], rows[2]["encodedSha256"])
        compare_mapping(rows, [dict(r, replayFrameId=i) for i, r in enumerate(rows)])
        changed = deepcopy(rows)
        changed[1]["pixelSha256"] = "c" * 64
        with self.assertRaises(AssertionError):
            compare_mapping(changed, rows)

    def test_long_replay_tags_cross_signed_32_bits_with_equal_pixels(self):
        args = fixture()
        # The 107376th packet of a measured 60 fps playback has PTS 2147500000.
        tags = [2147460000, 2147480000, 2147500000, 2147520000]
        for packet, pts in zip(args["tagged_packets"], tags, strict=True):
            packet["pts"] = pts
        args["tags"] = ["0 2147460000", "1 2147500000", "2 2147520000", "3 2147480000"]
        self.assertEqual([row["outputIndex"] for row in match_recording(**args)], [1, 4, 2, 3])
        self.assertEqual(args["hashes"][1], args["hashes"][2])
        for a, b in (("1 2147520000", "2 2147500000"), (f"1 {tags[2] - 2**32}", "2 2147520000")):
            args["tags"][1:3] = [a, b]
            with self.subTest(tag=a), self.assertRaises(AssertionError):
                match_recording(**args)

    def test_positions_and_tags_must_independently_agree(self):
        for kind, field in (("packets", "pos"), ("frames", "pkt_pos"), ("tagged_packets", "pts")):
            args = fixture()
            a, b = args[kind][1:3]
            a[field], b[field] = b[field], a[field]
            with self.subTest(kind=kind), self.assertRaises(AssertionError):
                match_recording(**args)
        for tag in ("1 40", "1 10", "1 20", "1 99", "1 -30", "1 30.0", "2 30", "1", ""):
            args = fixture()
            args["tags"][1] = tag
            with self.subTest(tag=tag), self.assertRaises(AssertionError):
                match_recording(**args)

    def test_missing_or_changed_bytes_or_evidence(self):
        for key in fixture():
            for extra in (True, False):
                args = fixture()
                if extra:
                    args[key].append(args[key][0])
                else:
                    args[key].pop()
                with self.subTest(key=key, extra=extra), self.assertRaises(AssertionError):
                    match_recording(**args)
        for kind, field, bad in (("packets", "data_hash", "SHA256:" + "a" * 64),
                                 ("tagged_packets", "data_hash", "SHA256:" + "a" * 64),
                                 ("tagged_packets", "pts", True), ("units", "offset", 1), ("packets", "size", "3"),
                                 ("frames", "pkt_pos", None), ("frames", "pkt_size", "3"), ("frames", "width", 0),
                                 ("frames", "pix_fmt", "nv12"), ("frames", "pict_type", "?")):
            args = fixture()
            args[kind][1][field] = bad
            with self.subTest(field=field), self.assertRaises(AssertionError):
                match_recording(**args)

    def test_raw_pixel_sizes_and_indices(self):
        header = "#hash: SHA256\n#codec_id 0: rawvideo\n#dimensions 0: 1920x1080\n"
        row = "0, 0, 0, 1, 3110400, " + "a" * 64
        text = header + row + "\n"
        self.assertEqual(read_frame_hashes(text), ["a" * 64])
        for bad in (text + row, header, row, text.replace("3110400", "3110401"), text.replace("0, 1", "1, 1"),
                    text[:-2], text.replace("1920", "1080"), text.replace("SHA256", "MD5")):
            with self.assertRaises(AssertionError):
                read_frame_hashes(bad)

    def test_final_split_unit_and_unexplained_bytes(self):
        first = bytes.fromhex("00000001260180") + b"x" * (65534 - 7)
        second = bytes.fromhex("000001020180")
        with TemporaryDirectory() as directory:
            path = Path(directory) / "input.hevc"
            path.write_bytes(first + second)
            units, digest = encoded_units(path)
            self.assertEqual(digest, hashlib.sha256(first + second).hexdigest())
            self.assertEqual(units, [dict(offset=offset, size=len(data), encodedSha256=hashlib.sha256(data).hexdigest())
                                     for offset, data in ((0, first), (65534, second))])
            for bad in (b"", b"junk" + first, b"\0\0\1"):
                path.write_bytes(bad)
                with self.assertRaises(AssertionError):
                    encoded_units(path)

    def test_even_a_successful_process_cannot_report_decode_errors(self):
        for code, errors in ((0, b"Missing reference"), (1, b""), (1, b"Malformed NAL")):
            with patch("hevc_recording_map.subprocess.run",
                       return_value=subprocess.CompletedProcess([], code, b"partial", errors)):
                with self.assertRaises(AssertionError):
                    run_tool(["ffmpeg"])
