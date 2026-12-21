"""AT-006/029/049/063. Offline C++/Python check of the RM27 §2.2.23 uplink."""
import argparse
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simulator.protocol.performance_command import decode_performance_command, encode_performance_command
from simulator.protocol.rm27_base_pb2 import RobotPerformanceSelectionCommand
from simulator.tools.check_performance_sync import fixture_bytes, fixtures, malformed


FIELDS = ("shooter", "chassis", "sentry_control")
# Literal request bytes from the field layout on pp. 70–71. Run these again
# after malformed packets, including omission, automatic and semi-automatic.
REQUESTS = {
    "": (None, None, None),
    "1800": (None, None, 0),
    "1801": (None, None, 1),
    "08011800": (1, None, 0),
    "080110021800": (1, 2, 0),
    "080210011801": (2, 1, 1),
    "080310031802": (3, 3, 2),  # Unknown codes remain raw samples.
    "088080808008108080808008188080808008": (1 << 31,) * 3,
}


def reject(function, *args, **kwargs):
    try:
        function(*args, **kwargs)
    except ValueError:
        return
    raise AssertionError(f"{function.__name__} accepted invalid input {repr(args)[:96]} {kwargs}")


def check_python():
    desc = RobotPerformanceSelectionCommand.DESCRIPTOR
    if (desc.full_name != "rm27.wire.RobotPerformanceSelectionCommand" or
            [(f.number, f.name) for f in desc.fields] != list(enumerate(FIELDS, 1)) or
            any(f.type != f.TYPE_UINT32 or f.is_repeated or not f.has_presence for f in desc.fields)):
        raise AssertionError(f"Unexpected request descriptor: {desc.full_name} {desc.fields_by_name}")
    for name in FIELDS:
        for value in (False, True, 0.0, 1.0, "1", -1, 1 << 32):
            reject(encode_performance_command, **{name: value})
    for payload in (None, False, 1, "1800", [24, 0]):
        reject(decode_performance_command, payload)
    # A well-formed unknown field fills the packet up to and just past the local limit.
    padding = bytes(1024 * 1024 - 6)
    if decode_performance_command(bytes.fromhex("180022faff3f") + padding) != {"sentry_control": 0}:
        raise AssertionError("Lost automatic control at the 1 MiB boundary")
    reject(decode_performance_command, bytes.fromhex("180022fbff3f") + padding + b"\0")


def check_sample(raw, values, canonical):
    fields = dict(zip(FIELDS, values, strict=True))
    present = {key: value for key, value in fields.items() if value is not None}
    actual = decode_performance_command(bytes.fromhex(raw))
    if actual != present or any(type(value) is not int for value in actual.values()):
        raise AssertionError(f"{raw!r}: expected {present}, decoded {actual}")
    wire = bytes.fromhex(canonical)
    if encode_performance_command(**fields) != wire or encode_performance_command(**present) != wire:
        raise AssertionError(f"Incorrect request encoding for {present}, expected {canonical!r}")
    message = RobotPerformanceSelectionCommand.FromString(wire)
    if {k: getattr(message, k) for k in FIELDS if message.HasField(k)} != present:
        raise AssertionError(f"Generated request lost field presence for {canonical!r}")
    return ",".join("-" if v is None else str(v) for v in values), canonical or "-"


def verify(executable):
    def run(*args):
        return subprocess.check_output([str(executable), *args], text=True, timeout=30).splitlines()

    check_python()
    emitted, = run("--emit")
    if emitted != "1800" or decode_performance_command(bytes.fromhex(emitted)) != {"sentry_control": 0}:
        raise AssertionError(f"Incorrect C++ automatic-control request: {emitted!r}")
    # §2.2.24 shares the wire layout. Reuse only its hand-written vectors.
    valid, bad = list(fixtures()), list(malformed())
    inputs = [raw or "-" for raw, _ in valid] + bad + [raw or "-" for raw in REQUESTS]
    expected = [check_sample(raw, values, fixture_bytes(values)) for raw, values in valid]
    for raw in bad:
        reject(decode_performance_command, bytes.fromhex(raw))
        expected.append(("invalid", "invalid"))
    expected.extend(check_sample(raw, values, raw) for raw, values in REQUESTS.items())
    # One process per operation so the recovery samples exercise the same decoder.
    decoded = run("--decode", *inputs)
    canonical = run("--roundtrip", *inputs)
    for raw, wanted, fields, encoded in zip(inputs, expected, decoded, canonical, strict=True):
        if (fields, encoded) != wanted:
            raise AssertionError(f"{raw}: expected {wanted}, C++ returned {fields!r}, {encoded!r}")
    print(f"PASS: RobotPerformanceSelectionCommand, {len(valid)} valid, {len(bad)} malformed, "
          f"{len(REQUESTS)} recovery samples, Python 1 MiB boundary.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-check", type=Path, required=True)
    verify(parser.parse_args().client_check.resolve())
