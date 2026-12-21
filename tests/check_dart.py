"""AT-006/051/063. Offline C++/Python checks for RM27 §§2.2.29–30."""
import argparse
from itertools import product
from pathlib import Path
import subprocess
import sys

from google.protobuf.descriptor import FieldDescriptor as Field

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simulator.protocol.dart import decode_dart_command, decode_dart_status, encode_dart_command, encode_dart_status
from simulator.protocol.rm27_base_pb2 import DartCommand, DartSelectTargetStatusSync


# Hand-written field bytes from the communication PDF pp. 73–74. Field 2 is
# a boolean switch on the command, but an unsigned gate state on the report.
TARGETS = {None: "", 0: "0800", 1: "0801", 2: "0802", 3: "0803", 4: "0804", 5: "0805",
           6: "0806", 127: "087f", 128: "088001", 1 << 31: "088080808008", 0xffffffff: "08ffffffff0f"}
SWITCH = {None: "", False: "1000", True: "1001"}
CONFIRM = {None: "", False: "1800", True: "1801"}
GATES = {None: "", 0: "1000", 1: "1001", 2: "1002", 3: "1003", 127: "107f",
         128: "108001", 1 << 31: "108080808008", 0xffffffff: "10ffffffff0f"}


def reject(function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except ValueError:
        return
    raise AssertionError(f"{function.__name__} accepted {repr(args)[:96]} {kwargs}")


def valid(command):
    # Raw input, expected fields in tag order and their canonical encoding.
    choices = (TARGETS, SWITCH, CONFIRM) if command else (TARGETS, GATES)
    for values in product(*choices):
        raw = "".join(table[value] for table, value in zip(choices, values, strict=True))
        yield raw, values, raw
    if command:
        yield "180110000805", (5, False, True), "080510001801"
        yield "080510011801080010001800", (0, False, False), "080010001800"
        yield "880081009000800098008100", (1, False, True), "080110001801"
    else:
        yield "10020805", (5, 2), "08051002"
        yield "0805100208001000", (0, 0), "08001000"
        yield "8800810090008200", (1, 2), "08011002"
        # The report has no field 3. Well-formed extensions have no confirmation semantics.
        yield "080510001801", (5, 0), "08051000"
        yield "1802", (None, None), ""
        yield "1a0210011880808080101002", (None, 2), "1002"
    expected = (1, None, None) if command else (1, None)
    yield "20ffffffffffffffffff012100010203040506072d000102032204100218010801", expected, "0801"
    yield "23" * 100 + "080510021802" + "24" * 100 + "0801", expected, "0801"
    yield "f8ffffff0f010801", expected, "0801"


def malformed(command):
    good = "080510001801" if command else "08051002"
    for tag in ((8, 16, 24) if command else (8, 16)):
        for tail in ("", "80", "80" * 10 + "00"):
            yield good + f"{tag:02x}" + tail
        # A later valid duplicate must never hide a bad earlier occurrence.
        for value in ("8080808010", "8180808010", "ffffffffffffffffff02"):
            bad = f"{tag:02x}" + value
            yield bad
            yield bad + good
            yield good + bad
        for kind, content in ((1, "00" * 8), (2, "0100"), (3, f"{tag+4:02x}"), (5, "00" * 4)):
            yield f"{tag+kind:02x}" + content + good
    if command:
        for bad in ("1002", "1802", "108002", "18ffffffff0f"):
            yield bad
            yield bad + good
            yield good + bad
    for bad in ("00", "80", "888080801001", "88808080800001", "20ff", "20ffffffffffffffffff02",
                "210001", "2202ff", "228080808010", "230801", "232c", "24", "250001", "26", "27",
                "23" * 101 + "24" * 101):
        yield good + bad


def check_python(message, name, fields, encode, decode):
    desc = message.DESCRIPTOR
    expected = [(i, key, kind) for i, (key, kind) in enumerate(fields, 1)]
    if (desc.full_name != "rm27.wire." + name or [(f.number, f.name, f.type) for f in desc.fields] != expected or
            any(f.is_repeated or not f.has_presence for f in desc.fields)):
        raise AssertionError(f"Unexpected descriptor: {desc.full_name} {desc.fields_by_name}")
    for key, kind in fields:
        invalid = (0, 1, 2, -1, "1", 0.0, 1.0) if kind == Field.TYPE_BOOL else (True, False, -1, 1 << 32, "1", 1.0)
        for value in invalid:
            reject(encode, **{key: value})
    for payload in (None, False, 0, "1000", [16, 0]):
        reject(decode, payload)
    # Field 4 is an opaque extension. Both frames are structurally complete.
    padding = bytes((1 << 20) - 6)
    result = decode(bytes.fromhex("100022faff3f") + padding)
    zero = False if message is DartCommand else 0
    if result != {"open": zero} or type(result["open"]) is not type(zero):
        raise AssertionError(f"Lost explicit open at 1 MiB: {result}")
    reject(decode, bytes.fromhex("100022fbff3f") + padding + b"\0")


def check_wire(executable, mode, message, name, fields, encode, decode):
    check_python(message, name, fields, encode, decode)
    samples, bad = list(valid(mode == "command")), list(malformed(mode == "command"))
    recovery = ("", "1800", "1801") if mode == "command" else ("", "1000", "1002")
    by_wire = {sample[0]: sample for sample in samples}
    cases = samples + [(raw, None, "invalid") for raw in bad] + [by_wire[raw] for raw in recovery]

    # Each operation sees the bad packets and subsequent recovery in one process.
    def run(operation):
        args = [str(executable), f"--{operation}-{mode}", *(raw or "-" for raw, _, _ in cases)]
        return subprocess.check_output(args, text=True, timeout=30).splitlines()

    for (raw, values, canonical), cpp, encoded in zip(cases, run("decode"), run("roundtrip"), strict=True):
        payload = bytes.fromhex(raw)
        if values is None:
            reject(decode, payload)
            if (cpp, encoded) != ("invalid", "invalid"):
                raise AssertionError(f"{name}: C++ accepted malformed {raw}")
            continue
        kwargs = {key: v for (key, _), v in zip(fields, values, strict=True)}
        expected = {key: value for key, value in kwargs.items() if value is not None}
        actual = decode(payload)
        if actual != expected or any(type(actual[key]) is not type(value) for key, value in expected.items()):
            raise AssertionError(f"{name} {raw!r}: decoded {actual}, expected {expected}")
        wire = bytes.fromhex(canonical)
        if encode(**expected) != wire or encode(**kwargs) != wire:
            raise AssertionError(f"{name} {expected}: expected encoding {canonical!r}")
        proto = message.FromString(wire)
        if {key: getattr(proto, key) for key in kwargs if proto.HasField(key)} != expected:
            raise AssertionError(f"{name}: generated parser lost presence in {canonical!r}")
        values_text = ",".join("-" if value is None else str(int(value)) for value in values)
        if (cpp, encoded) != (values_text, canonical or "-"):
            raise AssertionError(f"{name} {raw!r}: C++ {cpp} {encoded}, expected {values_text} {canonical!r}")
    print(f"PASS: {name}, {len(samples)} valid, {len(bad)} malformed, 3 recovery samples and 1 MiB boundary.")


def verify(executable):
    emitted = subprocess.check_output([str(executable), "--emit"], text=True, timeout=30).splitlines()
    if (emitted != ["080510001801", "08051002"] or
            decode_dart_command(bytes.fromhex(emitted[0])) != dict(target_id=5, open=False, launch_confirm=True) or
            decode_dart_status(bytes.fromhex(emitted[1])) != dict(target_id=5, open=2)):
        raise AssertionError(f"Unexpected C++ dart samples: {emitted}")
    check_wire(executable, "command", DartCommand, "DartCommand",
               (("target_id", Field.TYPE_UINT32), ("open", Field.TYPE_BOOL), ("launch_confirm", Field.TYPE_BOOL)),
               encode_dart_command, decode_dart_command)
    check_wire(executable, "status", DartSelectTargetStatusSync, "DartSelectTargetStatusSync",
               (("target_id", Field.TYPE_UINT32), ("open", Field.TYPE_UINT32)),
               encode_dart_status, decode_dart_status)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-check", type=Path, required=True)
    verify(parser.parse_args().client_check.resolve())
