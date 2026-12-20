"""AT-012/038/062/063. Compare CustomControl codecs with independent RM27 §2.2.2 wire samples."""
import argparse
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simulator.protocol.rm27_base_pb2 import CustomControl
from simulator.server.custom_control import decode_custom_control, encode_custom_control


def item(data):
    if data is None:
        return "missing"
    if not isinstance(data, bytes):
        raise AssertionError(f"Expected raw bytes, got {type(data)}")
    return data.hex() or "empty"


def verify(executable):
    def run(mode, inputs):
        return subprocess.check_output([str(executable), mode, *inputs], text=True, timeout=30).splitlines()

    desc = CustomControl.DESCRIPTOR
    field, = desc.fields
    if (desc.full_name != "rm27.wire.CustomControl" or (field.name, field.number, field.type)
            != ("data", 1, field.TYPE_BYTES) or not field.has_presence or field.is_repeated):
        raise AssertionError("Expected CustomControl with only optional bytes data = 1")

    # Field 1, wire type 2. The length counts the bytes after the single-byte length prefix.
    binary = bytes.fromhex("00ff800afe") * 12
    samples = [(None, "")]
    samples.extend((binary[:n], f"0a{n:02x}" + binary[:n].hex()) for n in range(61))
    samples.extend([(binary + b"x", "invalid"), (b"\xff\x00", "0a02ff00")])
    encoded = run("--encode", (item(data) for data, _ in samples))
    cases = []
    for (data, expected), client in zip(samples, encoded, strict=True):
        try:
            simulator = encode_custom_control(data).hex()
        except ValueError:
            simulator = "invalid"
        if client != (expected or "-") or simulator != expected:
            raise AssertionError(f"Encode {item(data)}: expected {expected!r}, C++ {client}, Python {simulator}")
        if expected != "invalid":
            parsed = CustomControl.FromString(bytes.fromhex(expected))
            if parsed.HasField("data") != (data is not None) or parsed.data != (data or b""):
                raise AssertionError(f"Generated reader lost presence or content for {expected!r}")
            cases.append((expected, item(data)))

    # Unknown fields do not count against data. Only the last valid data field is returned.
    full = "0a3c" + binary.hex()
    long_field = "0a3d" + binary.hex() + "00"
    cases.extend([
        ("1001", "missing"), ("123d" + "ff" * 61 + "0a00", "empty"),
        ("130a01ff140a017f", "7f"), ("0a01001d01020304", "00"),
        (full + "0a00", "empty"), ("0a00" + full, binary.hex()), (full + full, binary.hex()),
    ])
    # A later valid field cannot hide a bad occurrence. Check both orders and a valid recovery.
    bad_fields = (long_field, "0801", "090000000000000000", "0b0c", "0d00000000")
    malformed = [wire for bad in bad_fields for wire in (bad, bad + "0a00", "0a00" + bad)]
    malformed.extend(("00", "0a", "0a80", "0a02ff", "0a3c" + binary[:-1].hex(), "0a8080808010",
                      "0a001080", "0a001203ff", "0a0013", "0a0014", "0a00131c", "0a001e", "0a001f"))
    cases.extend((wire, "invalid") for wire in malformed)
    cases.append(("0a0300ff80", "00ff80"))
    decoded = run("--decode", (wire or "-" for wire, _ in cases))
    for (wire, expected), client in zip(cases, decoded, strict=True):
        try:
            simulator = item(decode_custom_control(bytes.fromhex(wire)))
        except ValueError:
            simulator = "invalid"
        if client != expected or simulator != expected:
            raise AssertionError(f"Decode {wire!r}: expected {expected}, C++ {client}, Python {simulator}")
    print(f"PASS: CustomControl, {len(samples)} encodes, {len(cases)} decodes ({len(malformed)} malformed).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    parser.add_argument("--client-check", type=Path)
    args = parser.parse_args()
    binary_dir = ROOT / "build" / ("local-" + args.configuration.lower()) / "bin"
    verify((args.client_check or binary_dir / "RM27_CustomControlCheck.exe").resolve())
