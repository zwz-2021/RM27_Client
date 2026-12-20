"""AT-043/062/063. Compare both offline MapClickCmd codecs with RM27 §2.2.18 bytes."""
import argparse
from pathlib import Path
import subprocess
import sys

from google.protobuf.descriptor import FieldDescriptor as Field

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from simulator.protocol.rm27_base_pb2 import MapClickCmd
from simulator.server.map_click_cmd import decode_map_click_cmd, encode_map_click_cmd


# Numbered in wire order. Every subset below distinguishes absence from an explicit zero.
FIELDS = (
    ("is_send_all", Field.TYPE_UINT32, 0, "0800"),
    ("robot_id", Field.TYPE_BYTES, bytes(7), "1207" + "00" * 7),
    ("mode", Field.TYPE_UINT32, 0, "1800"),
    ("enemy_id", Field.TYPE_UINT32, 0, "2000"),
    ("ascii", Field.TYPE_UINT32, 0, "2800"),
    ("type", Field.TYPE_UINT32, 0, "3000"),
    ("map_x", Field.TYPE_FLOAT, 0.0, "3d00000000"),
    ("map_y", Field.TYPE_FLOAT, 0.0, "4500000000"),
)


def samples():
    for mask in range(1 << len(FIELDS)):
        subset = [item for i, item in enumerate(FIELDS) if mask & (1 << i)]
        yield {k: v for k, _, v, _ in subset}, "".join(wire for _, _, _, wire in subset)
    # The two seven-byte recipient lists are from PDF pp. 67–68.
    yield (dict(is_send_all=0, robot_id=bytes([1, 7, 0, 0, 0, 0, 0]), mode=4, ascii=ord("C"),
                type=1, map_x=12.5, map_y=3), "08001207010700000000001804284330013d000048414500004040")
    yield (dict(is_send_all=0, robot_id=bytes([101, 107, 0, 0, 0, 0, 0]), mode=1, enemy_id=1, type=2),
           "08001207656b0000000000180120013002")
    yield dict(is_send_all=1, mode=2, type=2, enemy_id=107), "08011802206b3002"
    yield dict(is_send_all=2, mode=3, type=1, map_x=-0.0, map_y=-1.25), "0802180330013d00000080450000a0bf"
    limit = float.fromhex("0x1.fffffep127")
    yield dict(map_x=limit, map_y=-limit), "3dffff7f7f45ffff7fff"
    yield dict(map_x=2**-149, map_y=-(2**-149)), "3d010000004501000080"
    # Raw values survive the structural codec. Sending permission is evaluated separately.
    yield dict(robot_id=b"\x00\xff\x80\x00\x07\x01\x00"), "120700ff8000070100"
    for name, kind, _, wire in FIELDS:
        if kind == Field.TYPE_UINT32:
            yield {name: 0xffffffff}, wire[:2] + "ffffffff0f"


def invalid_fields():
    for key in ("unknown", "type\x00", "map_x\x00r", "\ud800", 42, None):
        yield {key: 0}
    yield []
    yield None
    for name, kind, _, _ in FIELDS:
        if kind == Field.TYPE_UINT32:
            bad = [True, 1.0, -1, 2**32]
        elif kind == Field.TYPE_FLOAT:
            bad = [False, float("nan"), float("inf"), -float("inf"), 2**128, -(2**128), 2**-150, -(2**-150)]
        else:
            bad = [b"", bytes(6), bytes(8), [0] * 7]
        for value in [None, "1234567", *bad]:
            yield {name: value}


def malformed():
    # Later valid values must not hide earlier invalid occurrences of the same field.
    zeros = "".join(wire for _, _, _, wire in FIELDS)
    bad = ["1000", "1200", "1206" + "00" * 6, "1208" + "00" * 8, "3800", "4000"]
    for _, kind, _, wire in FIELDS:
        if kind == Field.TYPE_UINT32:
            bad.extend((f"{int(wire[:2], 16) + 2:02x}00", wire[:2] + "8080808010"))
        elif kind == Field.TYPE_FLOAT:
            bad.extend(wire[:2] + bits for bits in ("0000807f", "000080ff", "0000c07f"))
    for item in bad:
        yield item
        yield item + zeros
        yield zeros + item
    yield from ("00", "80", "08" + "80" * 9 + "02", "888080801000", "12", "1280", "12070107",
                "3d000000", "450000", "4880", "4a02ff", "4b0800", "4b54", "4c", "4d0000", "4e", "4f")


def verify(executable):
    desc = MapClickCmd.DESCRIPTOR
    actual = [(f.name, f.number, f.type) for f in desc.fields]
    expected = [(name, i, kind) for i, (name, kind, _, _) in enumerate(FIELDS, 1)]
    if (desc.full_name != "rm27.wire.MapClickCmd" or actual != expected
            or any(f.is_repeated or not f.has_presence for f in desc.fields)):
        raise AssertionError(f"Unexpected MapClickCmd descriptor: {actual}")

    cases = []
    for fields, wire in samples():
        if encode_map_click_cmd(fields).hex() != wire:
            raise AssertionError(f"Wrong encoding for {fields!r}, expected {wire!r}")
        parsed = MapClickCmd.FromString(bytes.fromhex(wire))
        if {f.name: v for f, v in parsed.ListFields()} != fields:
            raise AssertionError(f"Generated reader changed {fields!r}")
        cases.append((wire, fields, wire))
    encodes = len(cases)
    rejected = list(invalid_fields())
    for fields in rejected:
        try:
            encode_map_click_cmd(fields)
        except ValueError:
            continue
        raise AssertionError(f"Accepted invalid input {fields!r}")

    # Unknown byte fields and groups can contain bytes that would be invalid at top level.
    cases.extend([
        ("48014900010203040506074a0212004b12004c4d0000807f", {}, ""),
        ("08014b08024c0800", {"is_send_all": 0}, "0800"),
        ("450000803f3d000000003d00000080", dict(map_x=-0.0, map_y=1.0), "3d00000080450000803f"),
        ("1207010700000000001207656b0000000000", {"robot_id": bytes([101, 107, 0, 0, 0, 0, 0])},
         "1207656b0000000000"),
    ])
    bad = list(malformed())
    cases.extend((wire, None, "invalid") for wire in bad)
    cases.append(("20033002", {"enemy_id": 3, "type": 2}, "20033002"))

    # Limit each Windows command line even if more vectors are added.
    for offset in range(0, len(cases), 64):
        batch = cases[offset:offset + 64]
        args = [str(executable), "--normalize", *(wire or "-" for wire, _, _ in batch)]
        output = subprocess.check_output(args, text=True, timeout=30).splitlines()
        for (wire, fields, canonical), client in zip(batch, output, strict=True):
            try:
                decoded = decode_map_click_cmd(bytes.fromhex(wire))
            except ValueError:
                decoded = None
                simulator = "invalid"
            else:
                simulator = encode_map_click_cmd(decoded).hex()
            if decoded != fields or client != (canonical or "-") or simulator != canonical:
                raise AssertionError(f"Decode {wire!r}: expected {fields!r} / {canonical!r}, "
                                     f"C++ {client!r}, Python {decoded!r} / {simulator!r}")
    print(f"PASS: MapClickCmd, {encodes} encodes, {len(rejected)} rejected inputs, "
          f"{len(cases)} decodes ({len(bad)} malformed).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    parser.add_argument("--client-check", type=Path)
    args = parser.parse_args()
    binary_dir = ROOT / "build" / ("local-" + args.configuration.lower()) / "bin"
    verify((args.client_check or binary_dir / "RM27_MapClickCmdCheck.exe").resolve())
