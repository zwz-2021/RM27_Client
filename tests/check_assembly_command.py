"""AT-006/007/012/046/062/063. Offline RM27 §2.2.21 request bytes for Python and C++."""
import argparse
from itertools import product
from pathlib import Path
import subprocess
import sys

from google.protobuf.descriptor_pb2 import DescriptorProto, FieldDescriptorProto as Field

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simulator.protocol.assembly_command import decode_assembly_command as decode, encode_assembly_command as encode
from simulator.protocol.rm27_base_pb2 import AssemblyCommand


TOPIC = "AssemblyCommand"
FIELDS = ("operation", "difficulty")
# PDF p. 69. Test raw operation and difficulty codes independently of action eligibility.
VALUES = {None: "", 0: "00", 1: "01", 2: "02", 3: "03", 4: "04", 5: "05",
          127: "7f", 128: "8001", 1 << 31: "8080808008", 0xffffffff: "ffffffff0f"}
SAMPLE = "08001004"


def valid():
    for operation, difficulty in product(VALUES, repeat=2):
        raw = ("" if operation is None else "08" + VALUES[operation])
        raw += "" if difficulty is None else "10" + VALUES[difficulty]
        yield raw, (operation, difficulty), raw
    # Reordering, repeated fields (last wins), and non-minimal tags and values.
    yield "10040800", (0, 4), SAMPLE
    yield "0801100308001000", (0, 0), "08001000"
    yield "8800820090008100", (2, 1), "08021001"
    # Known-looking bytes inside unknown fields must stay opaque.
    yield "18ffffffffffffffffff011900010203040506071a04080010041d00010203", (None, None), ""
    yield "f8ffffff0f011003", (None, 3), "1003"
    yield "1b" * 100 + SAMPLE + "1c" * 100 + "0801", (1, None), "0801"
    yield "1afaff3f" + "00" * ((1 << 20) - 6) + "0800", (0, None), "0800"


def malformed():
    for tag in (8, 16):
        for tail in ("", "80", "80" * 10 + "00"):
            yield SAMPLE + f"{tag:02x}" + tail
        # Reject bad occurrences on either side of a valid copy of the same field.
        for kind, data in ((0, "8080808010"), (0, "8180808010"), (0, "ffffffffffffffffff02"),
                           (1, "00" * 8), (2, "0100"), (3, f"{tag + 4:02x}"), (5, "00" * 4)):
            bad = f"{tag + kind:02x}" + data
            yield SAMPLE + bad
            yield bad + SAMPLE
    for tail in ("00", "80", "888080801001", "88808080800001", "18ff", "18ffffffffffffffffff02",
                 "190001", "1a02ff", "1a8080808010", "1b1001", "1b24", "1c", "1d0001", "1e", "1f",
                 "1b" * 101 + "1c" * 101):
        yield SAMPLE + tail
    # The same valid extension layout as above, one byte past the local 1 MiB limit.
    yield "1afbff3f" + "00" * ((1 << 20) - 5) + "0800"


def reject(function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except ValueError:
        return
    raise AssertionError(f"{function.__name__} accepted {repr(args)[:80]} {kwargs}")


def check_python():
    desc = AssemblyCommand.DESCRIPTOR
    schema = DescriptorProto()
    desc.CopyToProto(schema)
    expected = [(i, k, Field.TYPE_UINT32, Field.LABEL_OPTIONAL, True) for i, k in enumerate(FIELDS, 1)]
    actual = [(f.number, f.name, f.type, f.label, f.proto3_optional) for f in schema.field]
    if desc.full_name != "rm27.wire.AssemblyCommand" or actual != expected:
        raise AssertionError(f"Unexpected descriptor: {desc.full_name} {actual}")
    for name in FIELDS:
        for value in (False, True, 0.0, 1.0, "1", -1, 1 << 32):
            reject(encode, **{name: value})
    for payload in (None, False, 1, "0800", [8, 0]):
        reject(decode, TOPIC, payload)
    for topic in (None, b"AssemblyCommand", "", TOPIC.lower(), TOPIC + " ", TOPIC + "/1",
                  "TechCoreMotionStateSync", "RobotPerformanceSelectionCommand"):
        reject(decode, topic, bytes.fromhex(SAMPLE))


def check_sample(raw, values, canonical):
    fields = dict(zip(FIELDS, values, strict=True))
    present = {k: v for k, v in fields.items() if v is not None}
    actual = decode(TOPIC, bytes.fromhex(raw))
    if actual != present or any(type(v) is not int for v in actual.values()):
        raise AssertionError(f"{raw[:80]} decoded to {actual}, expected {present}")
    wire = bytes.fromhex(canonical)
    if encode(**fields) != wire or encode(**present) != wire:
        raise AssertionError(f"Wrong encoding for {fields}, expected {canonical!r}")
    proto = AssemblyCommand.FromString(wire)
    if {k: getattr(proto, k) for k in FIELDS if proto.HasField(k)} != present:
        raise AssertionError(f"Generated parser lost presence in {canonical!r}")
    return ",".join(str(present.get(k, "-")) for k in FIELDS), canonical or "-"


def verify(executable):
    check_python()
    emitted = subprocess.check_output([str(executable), "--emit"], text=True, timeout=30).splitlines()
    if emitted != [SAMPLE] or decode(TOPIC, bytes.fromhex(emitted[0])) != {"operation": 0, "difficulty": 4}:
        raise AssertionError(f"Unexpected C++ request: {emitted}")
    samples, bad = list(valid()), list(malformed())
    recovery = [("", (None, None), ""), ("0800", (0, None), "0800"), ("1000", (None, 0), "1000")]
    cases = samples + [(raw, None, "invalid") for raw in bad] + recovery
    # Keep the same process across malformed packets and the next valid requests.
    data = "".join((raw or "-") + "\n" for raw, _, _ in cases)

    def run(option):
        return subprocess.check_output([str(executable), option], input=data, text=True, timeout=30).splitlines()

    for (raw, values, canonical), cpp, encoded in zip(cases, run("--decode"), run("--roundtrip"), strict=True):
        if values is None:
            reject(decode, TOPIC, bytes.fromhex(raw))
            wanted = ("invalid", "invalid")
        else:
            wanted = check_sample(raw, values, canonical)
        if (cpp, encoded) != wanted:
            raise AssertionError(f"{raw[:80]} C++ {cpp} / {encoded}, expected {wanted}")
    print(f"PASS: AssemblyCommand, {len(samples)} valid, {len(bad)} malformed, "
          f"{len(recovery)} recovery samples, exact topic and 1 MiB boundary.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-check", type=Path, required=True)
    verify(parser.parse_args().client_check.resolve())
