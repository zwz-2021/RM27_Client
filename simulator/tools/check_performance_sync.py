"""AT-029/063. Hand-written §2.2.24 performance reports, no network or selection command."""

from itertools import product
import unittest

from simulator.protocol import rm27_base_pb2 as pb
from simulator.protocol.optional_uint32 import decode_optional_uint32
from simulator.server.performance_sync import decode_performance_sync, encode_performance_sync


FIELDS = ("shooter", "chassis", "sentry_control")
# All presence masks, including explicit zero in every slot, and integer boundaries.
VALUES = {None: "", 0: "00", 1: "01", 2: "02", 127: "7f", 128: "8001", 4294967295: "ffffffff0f"}


def fixture_bytes(values):
    return "".join(tag + VALUES[value] for tag, value in zip(("08", "10", "18"), values, strict=True)
                   if value is not None)


def fixtures():
    for values in product(VALUES, repeat=3):
        yield fixture_bytes(values), values
    # Reordering, overwrite, non-minimal encoding and unknown extensions.
    yield "180010020801", (1, 2, 0)
    yield "080110021801080010011800", (0, 1, 0)
    yield "180118ffffffff0f10021000", (None, 0, 4294967295)
    yield "880081009000820098008000", (1, 2, 0)
    yield "20ffffffffffffffffff012108011002180000002d01020304", (None, None, None)
    yield "220608011002180108002310011802241002", (0, 2, None)
    yield "1801" + "23" * 100 + "1800" + "24" * 100, (None, None, 1)
    yield "f8ffffff0f01188001", (None, None, 128)


def malformed():
    prefix = "080110021800"
    for suffix in ("00", "80", "888080801001", "88808080800001", "20ff", "2081808080808080808002",
                   "21010203", "2202ff", "228080808010", "230801", "232c", "24", "250001", "26", "27",
                   "23" * 101 + "24" * 101):
        yield prefix + suffix
    for tag in (8, 16, 24):
        for value in ("", "80", "8080808010", "8180808010", "81808080808080808002", "80" * 10 + "00"):
            yield prefix + f"{tag:02x}" + value
        # A later valid value cannot rescue an earlier overflow or wrong wire type.
        yield f"{tag:02x}8180808010" + prefix
        for kind, payload in ((1, "00" * 8), (2, "0100"), (3, f"{tag+4:02x}"), (5, "00" * 4)):
            yield f"{tag+kind:02x}" + payload + prefix


class PerformanceSyncChecks(unittest.TestCase):
    def test_generated_fields(self):
        desc = pb.RobotPerformanceSelectionSync.DESCRIPTOR
        self.assertEqual(desc.full_name, "rm27.wire.RobotPerformanceSelectionSync")
        self.assertEqual(len(desc.fields), 3)
        for number, name in enumerate(FIELDS, 1):
            field = desc.fields_by_number[number]
            self.assertEqual((field.name, field.type, field.has_presence, field.is_repeated),
                             (name, field.TYPE_UINT32, True, False))
        with self.assertRaises(TypeError):
            decode_optional_uint32(b"", pb.RuneStatusSync.DESCRIPTOR)

    def test_raw_values_and_canonical_output(self):
        for raw, values in fixtures():
            with self.subTest(raw=raw):
                fields = dict(zip(FIELDS, values, strict=True))
                present = {k: v for k, v in fields.items() if v is not None}
                self.assertEqual(decode_performance_sync(bytes.fromhex(raw)), present)
                wire = bytes.fromhex(fixture_bytes(values))
                self.assertEqual(encode_performance_sync(**fields), wire)
                self.assertEqual(encode_performance_sync(**present), wire)
                message = pb.RobotPerformanceSelectionSync.FromString(wire)
                self.assertEqual({k: getattr(message, k) for k in FIELDS if message.HasField(k)}, present)
        self.assertEqual(decode_performance_sync(bytearray.fromhex("1800")), {"sentry_control": 0})

    def test_invalid_wire_never_returns_a_partial_report(self):
        for raw in malformed():
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                decode_performance_sync(bytes.fromhex(raw))
        for invalid in (None, False, 1, "0801", [8, 1]):
            with self.subTest(invalid=invalid), self.assertRaises(ValueError):
                decode_performance_sync(invalid)

    def test_no_coercion_or_clamping(self):
        for name in FIELDS:
            for invalid in (True, False, 1.0, "1", -1, 4294967296):
                with self.subTest(name=name, value=invalid), self.assertRaises(ValueError):
                    encode_performance_sync(**{name: invalid})

    def test_local_memory_limit(self):
        padding = bytes(1024 * 1024 - 6)
        self.assertEqual(decode_performance_sync(bytes.fromhex("180022faff3f") + padding),
                         {"sentry_control": 0})
        with self.assertRaises(ValueError):
            decode_performance_sync(bytes.fromhex("180022fbff3f") + padding + b"\0")


if __name__ == "__main__":
    unittest.main(verbosity=2)
