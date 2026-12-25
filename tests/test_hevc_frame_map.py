"""Independent inputs, display order, byte ranges and prefix outputs for the HEVC map."""
from copy import deepcopy
import hashlib
import unittest

from check_hevc_frame_map import Capture, match_pictures, split_clip


class HevcFrameMapTest(unittest.TestCase):
    def setUp(self):
        self.units = [b"aa", b"bbb", b"cc", b"dd"]
        self.source = [hashlib.sha256(bytes([i])).hexdigest() for i in range(4)]
        self.packets = [dict(pos=offset, size=len(unit), data_hash="SHA256:" + hashlib.sha256(unit).hexdigest())
                        for offset, unit in zip((0, 2, 5, 7), self.units)]
        # Equal-sized B pictures. Their positions and pixel identities matter.
        self.frames = [dict(pkt_pos=str(pos), pkt_size=str(size), pict_type=kind)
                       for pos, size, kind in [(0, 2, "I"), (5, 2, "B"), (7, 2, "B"), (2, 3, "P")]]
        self.prefixes = [[dict(index=i, width=1920, height=1080, sha256=self.source[p]) for i, p in enumerate(order, 1)]
                         for order in ([0], [0, 3], [0, 1, 3], [0, 1, 2, 3])]

    def mapping(self, **changes):
        args = dict(units=self.units, source=self.source, packets=self.packets, frames=self.frames,
                    prefixes=self.prefixes, first_id=65534)
        return match_pictures(**{**args, **changes})

    def test_insertions_before_old_pictures_and_counter_wrap(self):
        mapping = self.mapping()
        self.assertEqual([r["inputIndex"] for r in mapping], [1, 2, 3, 4])
        self.assertEqual([r["replayFrameId"] for r in mapping], [65534, 65535, 0, 1])
        self.assertEqual([r["outputIndex"] for r in mapping], [1, 4, 2, 3])
        self.assertEqual([r["pixelSha256"] for r in mapping], [self.source[i] for i in (0, 3, 1, 2)])
        self.assertEqual([r["offset"] for r in mapping], [0, 2, 5, 7])

    def test_reject_swapped_b_pictures_or_positions_in_coded_order(self):
        for order in ([0, 2, 1, 3], [0, 3, 1, 2]):
            with self.subTest(order=order), self.assertRaises(AssertionError):
                self.mapping(frames=[self.frames[i] for i in order])

    def test_reject_equal_length_swaps_and_changed_payload(self):
        for units in (self.units[:2] + [b"dd", b"cc"], self.units[:3] + [b"de"]):
            with self.assertRaisesRegex(AssertionError, "encoded packet"):
                self.mapping(units=units)

    def test_reject_missing_duplicate_and_bad_ranges(self):
        for edit in (dict(pkt_pos=0), dict(pkt_pos=6), dict(pkt_size=3), dict(pkt_size=None),
                     dict(pkt_pos=True), dict(pkt_size="2.0"), dict(pkt_pos="-1"), dict(pict_type="?")):
            with self.subTest(edit=edit), self.assertRaises(AssertionError):
                frames = deepcopy(self.frames)
                frames[1].update(edit)
                self.mapping(frames=frames)
        for key in ("units", "source", "packets", "frames", "prefixes"):
            with self.subTest(key=key), self.assertRaises(AssertionError):
                self.mapping(**{key: getattr(self, key)[:-1]})

    def test_reject_duplicate_source_lost_picture_or_wrong_pixels(self):
        with self.assertRaises(AssertionError):
            self.mapping(source=[self.source[0]] * 4)
        for prefix, old, replacement in [(1, 1, 0), (2, 0, 2), (2, 1, 2), (3, 2, 3), (3, 0, None)]:
            with self.subTest(prefix=prefix, old=old), self.assertRaises(AssertionError):
                rows = deepcopy(self.prefixes)
                rows[prefix][old]["sha256"] = self.source[replacement] if replacement is not None else "f" * 64
                self.mapping(prefixes=rows)

    def test_one_byte_reads_and_eof_preserve_all_start_codes(self):
        units = [bytes.fromhex(h) for h in ("00000001400165000001260180", "000001020180", "00000001000180")]
        for size in (1, 2, 3, 5, 6, 65536):
            parts, tail = split_clip(b"".join(units), size)
            self.assertEqual(parts, units)
            self.assertGreater(tail, 0)

    def test_reject_wrong_id_or_fragment_during_wrap(self):
        cap = Capture()
        packets = [bytes.fromhex(h) for h in ("ffff0000000000026161", "0000000000000003626262")]
        cap.packets = packets
        cap.verify(self.units[:2], 65535)
        for bad in (packets[:1], packets[::-1], packets * 2,
                    [packets[0], bytes.fromhex("0000000100000003626262")],
                    [packets[0], bytes.fromhex("0001000000000003626262")]):
            with self.subTest(bad=bad), self.assertRaises(AssertionError):
                cap.packets = bad
                cap.verify(self.units[:2], 65535)
