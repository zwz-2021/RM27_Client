"""AT-006/007/047/062/063. Offline RM27 §2.2.22 samples for the simulator and client."""
import argparse
from itertools import product
from pathlib import Path
import subprocess
import sys

from google.protobuf.descriptor_pb2 import DescriptorProto, FieldDescriptorProto as Field

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simulator.protocol.rm27_base_pb2 import TechCoreMotionStateSync
from simulator.protocol.tech_core_motion_state import (
    decode_tech_core_motion_state as decode,
    encode_tech_core_motion_state as encode,
)


# PDF p. 70. Fields 3–5 are uint32, including values outside the documented 0/1.
FIELDS = ("maximum_difficulty_level", "basic_state", "putin_state", "move_state", "rotate_state",
          "enemy_core_status", "remain_time_all", "remain_time_step")
TAGS = ("08", "10", "18", "20", "28", "30", "38", "40")
SAMPLE = "080410031801200028013002383c400f"


def valid():
    # Vary missing, explicit zero and a nonzero reading independently for all eight fields.
    # The two timers are seconds (P-004). Applicability is separate from wire presence.
    full = (4, 3, 1, 1, 1, 2, 60, 15)
    for values in product(*((None, 0, v) for v in full)):
        fields = {k: v for k, v in zip(FIELDS, values, strict=True) if v is not None}
        raw = "".join(tag + f"{v:02x}" for tag, v in zip(TAGS, values, strict=True) if v is not None)
        yield raw, fields, raw

    for name, tag in zip(FIELDS, TAGS, strict=True):
        for value, wire in ((1, "01"), (2, "02"), (3, "03"), (127, "7f"), (128, "8001"),
                            (1 << 31, "8080808008"), (0xffffffff, "ffffffff0f")):
            yield tag + wire, {name: value}, tag + wire
    yield "401e0801100238004000", dict(maximum_difficulty_level=1, basic_state=2,
                                       remain_time_all=0, remain_time_step=0), "0801100238004000"
    yield "88008100c0008200", dict(maximum_difficulty_level=1, remain_time_step=2), "08014002"
    # Unknown fields are opaque, even when they contain tags of known fields.
    yield "48ffffffffffffffffff014900010203040506074a04400038014d00010203", {}, ""
    yield "f8ffffff0f013001", dict(enemy_core_status=1), "3001"
    yield "4b" * 100 + SAMPLE + "4c" * 100 + "4001", dict(remain_time_step=1), "4001"
    # A complete field 9 ends just before an explicit zero at the local 1 MiB cap.
    yield "4afaff3f" + "00" * ((1 << 20) - 6) + "4000", dict(remain_time_step=0), "4000"


def malformed():
    for tag in TAGS:
        for tail in ("", "80", "80" * 10 + "00"):
            yield SAMPLE + tag + tail
        # Neither a valid prefix nor a later replacement can hide overflow or a wrong wire type.
        key = int(tag, 16)
        for bad in (tag + "8080808010", tag + "8180808010", tag + "ffffffffffffffffff02",
                    f"{key+1:02x}" + "00" * 8, f"{key+2:02x}0100", f"{key+3:02x}{key+4:02x}",
                    f"{key+5:02x}" + "00" * 4):
            yield bad + SAMPLE
            yield SAMPLE + bad
    for tail in ("00", "80", "888080801001", "88808080800001", "48ff", "48ffffffffffffffffff02",
                 "490001", "4a02ff", "4a8080808010", "4b1001", "4b54", "4c", "4d0001", "4e", "4f",
                 "4b" * 101 + "4c" * 101):
        yield SAMPLE + tail
    yield "4afbff3f" + "00" * ((1 << 20) - 5) + "4000"


def reject(function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except ValueError:
        return
    raise AssertionError(f"{function.__name__} accepted {repr(args)[:80]} {kwargs}")


def check_schema():
    desc = TechCoreMotionStateSync.DESCRIPTOR
    schema = DescriptorProto()
    desc.CopyToProto(schema)
    expected = [(i, k, Field.TYPE_UINT32, Field.LABEL_OPTIONAL, True) for i, k in enumerate(FIELDS, 1)]
    actual = [(f.number, f.name, f.type, f.label, f.proto3_optional) for f in schema.field]
    if desc.full_name != "rm27.wire.TechCoreMotionStateSync" or actual != expected:
        raise AssertionError(f"Unexpected descriptor: {desc.full_name} {actual}")
    for name in FIELDS:
        for bad in (True, False, -1, 1 << 32, "1", 1.0):
            reject(encode, **{name: bad})
    for bad in (None, False, 0, "4001", [64, 1]):
        reject(decode, bad)


def verify(executable):
    check_schema()
    emitted = subprocess.check_output([str(executable), "--emit"], text=True, timeout=30).splitlines()
    if emitted != [SAMPLE] or decode(bytes.fromhex(emitted[0])) != dict(zip(FIELDS, (4, 3, 1, 0, 1, 2, 60, 15))):
        raise AssertionError(f"Unexpected C++ sample: {emitted}")

    samples, bad = list(valid()), list(malformed())
    recovery = [("", {}, ""), ("4000", dict(remain_time_step=0), "4000"), ("1003", dict(basic_state=3), "1003")]
    cases = samples + [(raw, None, "invalid") for raw in bad] + recovery
    # Use stdin for the large frames and exercise recovery in the same process as the failures.
    data = "".join((raw or "-") + "\n" for raw, _, _ in cases)

    def run(option):
        return subprocess.check_output([str(executable), option], input=data, text=True, timeout=30).splitlines()

    for (raw, fields, canonical), cpp, encoded in zip(cases, run("--decode"), run("--roundtrip"), strict=True):
        payload = bytes.fromhex(raw)
        if fields is None:
            reject(decode, payload)
            if (cpp, encoded) != ("invalid", "invalid"):
                raise AssertionError(f"C++ accepted malformed {raw[:80]} ({len(payload)} bytes)")
            continue
        actual = decode(payload)
        if actual != fields or any(type(v) is not int for v in actual.values()):
            raise AssertionError(f"{raw[:80]} decoded to {actual}, expected {fields}")
        kwargs = {k: fields.get(k) for k in FIELDS}
        if encode(**fields).hex() != canonical or encode(**kwargs).hex() != canonical:
            raise AssertionError(f"Wrong Python encoding for {fields}, expected {canonical!r}")
        proto = TechCoreMotionStateSync.FromString(bytes.fromhex(canonical))
        if {k: getattr(proto, k) for k in FIELDS if proto.HasField(k)} != fields:
            raise AssertionError(f"Generated parser lost presence in {canonical!r}")
        expected = ",".join(str(fields.get(k, "-")) for k in FIELDS)
        if (cpp, encoded) != (expected, canonical or "-"):
            raise AssertionError(f"{raw[:80]} C++ {cpp} / {encoded}, expected {expected} / {canonical!r}")
    print(f"PASS: TechCoreMotionStateSync, {len(samples)} valid, {len(bad)} malformed, "
          f"{len(recovery)} recovery samples, including the 1 MiB boundary.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-check", type=Path, required=True)
    verify(parser.parse_args().client_check.resolve())
