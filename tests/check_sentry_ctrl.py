"""AT-006/050/063. Offline RM27 §2.2.31–32 request and reply cross-check."""
import argparse
from itertools import product
from pathlib import Path
import subprocess
import sys

from google.protobuf.descriptor import FieldDescriptor as Field

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simulator.protocol.rm27_base_pb2 import SentryCtrlCommand, SentryCtrlResult
from simulator.protocol.sentry_ctrl import (
    decode_sentry_ctrl_command, decode_sentry_ctrl_result,
    encode_sentry_ctrl_command, encode_sentry_ctrl_result,
)


# Communication PDF pp. 74–75. These are literal field bytes, independent of
# both Protobuf implementations. The gap at 2 is deliberate.
REQUESTS = {1: "0801", 3: "0803", 4: "0804", 5: "0805", 6: "0806", 7: "0807",
            8: "0808", 9: "0809", 10: "080a", 11: "080b", 12: "080c"}
IDS = {None: "", 0: "0800", 2: "0802", **REQUESTS, 13: "080d", 128: "088001",
       0x80000000: "088080808008", 0xffffffff: "08ffffffff0f"}
CODES = {None: "", 0: "1000", 1: "1001", 127: "107f", 128: "108001",
         0x80000000: "108080808008", 0xffffffff: "10ffffffff0f"}


def descriptor(message, name, fields):
    desc = message.DESCRIPTOR
    actual = [(f.name, f.number) for f in desc.fields]
    if (desc.full_name != "rm27.wire." + name or actual != fields or
            any(f.type != Field.TYPE_UINT32 or f.is_repeated or not f.has_presence for f in desc.fields)):
        raise AssertionError(f"Unexpected descriptor: {desc.full_name} {actual}")


def reject(function, *values):
    try:
        function(*values)
    except ValueError:
        return
    raise AssertionError(f"{function.__name__} unexpectedly accepted {repr(values)[:96]}")


def run(executable, option, arguments):
    # All cases for one operation share a process to exercise recovery.
    args = [arg or "-" for arg in arguments]
    return subprocess.check_output([str(executable), option, *args], text=True, timeout=30).splitlines()


def check_requests(executable):
    invalid = [-(1 << 63), -1, 0, 2, 13, 128, 0xffffffff, 1 << 32, (1 << 32) + 7, (1 << 63) - 1]
    values = [*REQUESTS, *invalid, 7]
    encoded = run(executable, "--encode-command", map(str, values))
    for value, cpp in zip(values, encoded, strict=True):
        expected = REQUESTS.get(value, "invalid")
        if value in REQUESTS:
            if encode_sentry_ctrl_command(value).hex() != expected:
                raise AssertionError(f"Wrong request bytes for {value}")
        else:
            reject(encode_sentry_ctrl_command, value)
        if cpp != expected:
            raise AssertionError(f"C++ request {value}: expected {expected}, got {cpp}")
    reject(encode_sentry_ctrl_command, None)
    for value in (True, False, "1", 7.0, -1, 1 << 32, (1 << 64) + 1):
        reject(encode_sentry_ctrl_command, value)
        reject(encode_sentry_ctrl_result, value, 0)
        reject(encode_sentry_ctrl_result, 7, value)


def valid_samples(reply):
    # A tuple of present/absent fields and the canonical bytes of known fields.
    if reply:
        for (command, first), (result, second) in product(IDS.items(), CODES.items()):
            yield first + second, (command, result), first + second
        yield "10000807", (7, 0), "08071000"
        yield "0807100108001000", (0, 0), "08001000"
        yield "08001000080c10ffffffff0f", (12, 0xffffffff), "080c10ffffffff0f"
        yield "08071b100118011c1000", (7, 0), "08071000"
    else:
        for command, wire in IDS.items():
            yield wire, (command,), wire
        yield "080708000802", (2,), "0802"
        yield "0800080c", (12,), "080c"
        # Field 2 belongs to the reply only, including its type and uint32 bound.
        yield "08071000", (7,), "0807"
        yield "12020800108080808010", (None,), ""
    fields = (7, None) if reply else (7,)
    yield "088700", fields, "0807"
    yield "18011900010203040506071a0208001b08021c1d000102030807", fields, "0807"
    yield "1b" * 100 + "08021001" + "1c" * 100 + "0807", fields, "0807"


def malformed(reply):
    # No invalid occurrence may be hidden behind a later valid replacement.
    for tag in (("08", "10") if reply else ("08",)):
        for value in ("8080808010", "8780808010", "ffffffffffffffffff02"):
            yield tag + value
            yield tag + value + "08071000"
            yield "08071000" + tag + value
    for wrong in (("0a00", "0d00000000", "1200", "1500000000") if reply else ("0a00", "0d00000000")):
        yield wrong
        yield wrong + "08071000"
        yield "08071000" + wrong
    yield "1b" * 101 + "1c" * 101 + "0807"
    for bad in ("00", "80", "888080801000", "08", "0880", "1080", "1880", "1900", "1a02ff",
                "1b0801", "1b24", "1c", "1d00", "1e", "1f"):
        yield "08071000" + bad


def check_boundary(decode, reply):
    # Unknown field 3, complete length-delimited payloads exactly one byte apart.
    padding = bytes((1 << 20) - 4)
    decoded = decode(bytes.fromhex("1afcff3f") + padding)
    if (reply and (not isinstance(decoded, SentryCtrlResult) or decoded.ListFields())
            or not reply and decoded is not None):
        raise AssertionError("Unexpected fields at the payload limit")
    reject(decode, bytes.fromhex("1afdff3f") + padding + b"\0")


def check_wire(executable, reply):
    decode = decode_sentry_ctrl_result if reply else decode_sentry_ctrl_command
    message = SentryCtrlResult if reply else SentryCtrlCommand
    names = ("command_id", "result_code") if reply else ("command_id",)
    check_boundary(decode, reply)
    valid, bad = list(valid_samples(reply)), list(malformed(reply))
    cases = valid + [(wire, None, "invalid") for wire in bad]
    cases.append(("08071000", (7, 0), "08071000") if reply else ("0807", (7,), "0807"))
    wires = [wire for wire, _, _ in cases]
    decoded = run(executable, "--result" if reply else "--command", wires)
    encoded = run(executable, "--roundtrip-result", wires) if reply else [None] * len(wires)
    for (wire, values, canonical), cpp, out in zip(cases, decoded, encoded, strict=True):
        payload = bytes.fromhex(wire)
        if values is None:
            reject(decode, payload)
            if cpp != "invalid" or (reply and out != "invalid"):
                raise AssertionError(f"{message.__name__}: C++ accepted {wire!r}")
            continue
        expected = ",".join("-" if v is None else str(v) for v in values)
        fields = {k: v for k, v in zip(names, values, strict=True) if v is not None}
        if cpp != expected or message(**fields).SerializeToString().hex() != canonical:
            raise AssertionError(f"{message.__name__} {wire!r}: expected {expected}, got {cpp}")
        actual = decode(payload)
        if reply:
            if (not isinstance(actual, SentryCtrlResult)
                    or {f.name: v for f, v in actual.ListFields()} != fields
                    or actual.SerializeToString().hex() != canonical
                    or encode_sentry_ctrl_result(*values).hex() != canonical
                    or out != (canonical or "-")):
                raise AssertionError(f"Result {wire!r}: expected {fields}, got {actual!r}, C++ {out!r}")
        elif type(actual) is not type(values[0]) or actual != values[0]:
            raise AssertionError(f"Command {wire!r}: expected {expected}, got {actual!r}")
    print(f"PASS: {message.__name__}, {len(valid)} valid, {len(bad)} malformed, recovery and 1 MiB boundary.")


def verify(executable):
    descriptor(SentryCtrlCommand, "SentryCtrlCommand", [("command_id", 1)])
    descriptor(SentryCtrlResult, "SentryCtrlResult", [("command_id", 1), ("result_code", 2)])
    check_requests(executable)
    check_wire(executable, reply=False)
    check_wire(executable, reply=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-check", type=Path, required=True)
    verify(parser.parse_args().client_check.resolve())
