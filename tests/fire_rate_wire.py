"""AT-020. RobotDynamicStatus field 3, fixed communication PDF §2.2.11, page 62."""
import json
import subprocess

from simulator.protocol.rm27_base_pb2 import RobotDynamicStatus


FIELD = "last_projectile_fire_rate"
# 1d is tag 3 with wire type 5. The four bytes that follow are little-endian binary32.
CANONICAL = (
    ("", {}),
    ("15 00 00 08 41 20 00 28 1b", {"current_heat": 8.5, "reserved": 0, "current_buffer_energy": 27}),
    ("15 00 00 08 41 1d 00 00 48 41 20 00 28 1b",
     {"current_heat": 8.5, FIELD: 12.5, "reserved": 0, "current_buffer_energy": 27}),
    ("1d 00 00 00 00", {FIELD: 0.0}),
    ("1d 00 00 00 80", {FIELD: -0.0}),
    ("1d cd cc cc 3d", {FIELD: 0.10000000149011612}),
    ("1d 01 00 00 00", {FIELD: 2.0 ** -149}),
    ("1d 00 00 80 00", {FIELD: 2.0 ** -126}),
    ("1d ff ff 7f 7f", {FIELD: 3.4028234663852886e38}),
    ("1d ff ff 7f ff", {FIELD: -3.4028234663852886e38}),
    ("1d 00 00 00 bf", {FIELD: -0.5}),
)

# Singular fields take their last valid occurrence. A tag inside an unknown
# group, or a byte sequence inside an opaque extension, is not a top-level reading.
COMPATIBLE = (
    ("1d 00 00 48 41 20 00 1d 00 00 00 00", {FIELD: 0.0, "reserved": 0}),
    ("1d 00 00 00 00 1d 00 00 00 bf 1d 00 00 48 41", {FIELD: 12.5}),
    ("a2 01 06 1d 00 00 80 7f 00 1d cd cc cc 3d", {FIELD: 0.10000000149011612}),
    ("a3 01 1b 18 01 1d 00 00 80 7f 1c a4 01 28 1b", {"current_buffer_energy": 27}),
    ("1d 00 00 48 41 a3 01 1d 00 00 00 00 a4 01", {FIELD: 12.5}),
)

MALFORMED = (
    "1d", "1d 00", "1d 00 00", "1d 00 00 48", "1d 00 00 48 41 1d 00",
    "18 00", "19 00 00 00 00 00 00 00 00", "1a 04 00 00 48 41", "1b 1c", "1c", "1e", "1f",
    "18 01 1d 00 00 48 41", "1d 00 00 48 41 1a 00", "1b 1c 1d 00 00 48 41",
    "1d 00 00 80 7f", "1d 00 00 80 ff", "1d 00 00 c0 7f",
    "1d 00 00 80 7f 1d 00 00 48 41", "1d 00 00 80 ff 1d 00 00 00 00",
    "1d 00 00 48 41 1d 00 00 c0 7f", "1d 00 00 00 00 1d 01 00 80 7f 20 00 1d 00 00 48 41",
    "a3 01 18 00 a4 01 18 00 1d 00 00 48 41", "a3 01 1d 00 00 48 41 ac 01",
)


def check_fire_rate_wire(executable, directory):
    path = directory / "fire-rate.bin"
    command = [str(executable), "--decode", "RobotDynamicStatus", str(path)]
    for wire, expected in CANONICAL:
        if RobotDynamicStatus(**expected).SerializeToString() != bytes.fromhex(wire):
            raise AssertionError(f"Python fire rate encoding differs from {wire}")
    for wire, expected in CANONICAL + COMPATIBLE:
        payload = bytes.fromhex(wire)
        parsed = RobotDynamicStatus.FromString(payload)
        actual = {field.name: value for field, value in parsed.ListFields()}
        if actual != expected:
            raise AssertionError(f"Python fire rate {wire}: {actual} != {expected}")
        path.write_bytes(payload)
        reply = subprocess.run(command, capture_output=True)
        if reply.returncode or json.loads(reply.stdout) != expected:
            raise AssertionError(f"C++ fire rate {wire}: {reply.stdout!r} {reply.stderr!r}")
    for wire in MALFORMED:
        path.write_bytes(bytes.fromhex(wire))
        reply = subprocess.run(command, capture_output=True)
        if reply.returncode != 1 or reply.stdout or not reply.stderr.strip():
            raise AssertionError(f"C++ failed to reject fire rate {wire}: {reply}")

    emitted = (directory / "RobotDynamicStatus.bin").read_bytes()
    if emitted != bytes.fromhex("08 c1 02 15 00 00 48 41 1d 00 00 56 41 20 00 48 ff ff ff ff 0f"):
        raise AssertionError(f"C++ dynamic fixture differs from literal bytes: {emitted.hex()}")
    sample = RobotDynamicStatus.FromString(emitted)
    if not sample.HasField(FIELD) or sample.last_projectile_fire_rate != 13.375:
        raise AssertionError(f"Python decoding of C++ fire rate failed: {sample}")
    print(f"PASS: T-020 fire rate, {len(CANONICAL)} literal samples, {len(COMPATIBLE)} compatible, "
          f"{len(MALFORMED)} malformed, C++ fixture decoded in Python.")
