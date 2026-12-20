"""AT-006/049/063. Check the §2.2.28 sentry downlink without a broker or a live seat."""
import argparse
from itertools import product
from pathlib import Path
import subprocess
import sys

from google.protobuf.descriptor import FieldDescriptor as Field

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simulator.protocol.rm27_base_pb2 import SentryStatusSync
from simulator.protocol.sentry_status import decode_sentry_status


FIELDS = (("posture_id", 1, Field.TYPE_UINT32), ("is_weakened", 2, Field.TYPE_BOOL),
          ("is_powered", 3, Field.TYPE_BOOL))


def samples():
    # PDF p. 73. Each flag can be absent, explicitly false or true, independently.
    postures = ((None, ""), (0, "0800"), (1, "0801"), (2, "0802"), (3, "0803"),
                (4, "0804"), (128, "088001"), (0x80000000, "088080808008"), (0xffffffff, "08ffffffff0f"))
    weakened = ((None, ""), (False, "1000"), (True, "1001"))
    powered = ((None, ""), (False, "1800"), (True, "1801"))
    for (p, first), (w, second), (b, third) in product(postures, weakened, powered):
        wire = first + second + third
        yield wire, (p, w, b), wire

    # Reordering, last valid occurrence, and unknown fields (including opaque groups).
    yield "180010010802", (2, True, False), "080210011800"
    yield "080110001801080310011800", (3, True, False), "080310011800"
    yield "2001210001020304050607220210022308021802242500010203", (None, None, None), ""
    yield "08012308021002241801", (1, None, True), "08011801"
    # Ignore nested fields at the parser's 100-group limit, then resume at top level.
    yield "23" * 100 + "1002" + "24" * 100 + "0802", (2, None, None), "0802"


def malformed():
    # Invalid earlier occurrences must not disappear behind a later replacement.
    for bad in ("0a00", "1200", "1a00", "088080808010", "08ffffffffffffffffff02",
                "1002", "1802", "10ff01", "188180808010"):
        yield bad
        yield bad + "080110001800"
        yield "080110001800" + bad
    yield "23" * 101 + "24" * 101 + "0802"
    yield from ("00", "80", "888080801000", "0880", "10", "1880", "2080", "2100", "2202ff",
                "230801", "232c", "24", "2500", "26", "27")


def check_boundary():
    # Field 4 is unknown. Both frames are complete, one byte apart at the local 1 MiB limit.
    padding = bytes((1 << 20) - 4)
    if decode_sentry_status(bytes.fromhex("22fcff3f") + padding).ListFields():
        raise AssertionError("Unexpected fields at the payload limit")
    try:
        decode_sentry_status(bytes.fromhex("22fdff3f") + padding + b"\0")
    except ValueError:
        return
    raise AssertionError("Accepted a complete frame over the payload limit")


def verify(executable):
    desc = SentryStatusSync.DESCRIPTOR
    actual = tuple((f.name, f.number, f.type) for f in desc.fields)
    if (desc.full_name != "rm27.wire.SentryStatusSync" or actual != FIELDS
            or any(f.is_repeated or not f.has_presence for f in desc.fields)):
        raise AssertionError(f"Unexpected SentryStatusSync descriptor: {desc.full_name} {actual}")
    check_boundary()

    valid, bad = list(samples()), list(malformed())
    cases = valid + [(wire, None, "invalid") for wire in bad]
    cases.append(("08031800", (3, None, False), "08031800"))  # Recovery after malformed input.

    def run(option):
        args = [wire or "-" for wire, _, _ in cases]
        return subprocess.check_output([str(executable), option, *args], text=True, timeout=30).splitlines()

    for (wire, values, canonical), cpp, encoded in zip(cases, run("--decode"), run("--roundtrip"), strict=True):
        try:
            message = decode_sentry_status(bytes.fromhex(wire))
        except ValueError:
            if values is None and cpp == encoded == "invalid":
                continue
            raise AssertionError(f"Rejected {wire!r}: expected {values}, C++ {cpp!r} / {encoded!r}") from None
        if values is None or not isinstance(message, SentryStatusSync):
            raise AssertionError(f"Unexpected simulator result for {wire!r}: {message!r}")
        fields = {name: v for (name, _, _), v in zip(FIELDS, values, strict=True) if v is not None}
        expected = ",".join("-" if v is None else str(int(v)) for v in values)
        if {f.name: v for f, v in message.ListFields()} != fields or cpp != expected:
            raise AssertionError(f"{wire!r}: expected {fields}, got {message!r}, C++ {cpp!r}")
        if (message.SerializeToString().hex() != canonical or encoded != (canonical or "-")
                or SentryStatusSync(**fields).SerializeToString().hex() != canonical):
            raise AssertionError(f"Wrong encoding for {fields}: expected {canonical!r}, C++ {encoded!r}")
    print(f"PASS: SentryStatusSync, {len(valid)} valid, {len(bad)} malformed, recovery and 1 MiB boundary.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-check", type=Path, required=True)
    verify(parser.parse_args().client_check.resolve())
