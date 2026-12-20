"""AT-029/062/063. Compare raw performance sync fields and canonical bytes in both languages."""
import argparse
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simulator.server.performance_sync import decode_performance_sync, encode_performance_sync
from simulator.tools.check_performance_sync import FIELDS, fixture_bytes, fixtures, malformed


def verify(executable):
    def run(*args):
        return subprocess.check_output([str(executable), *args], text=True, timeout=30).splitlines()

    emitted, = run("--emit")
    if emitted != "080110021800" or decode_performance_sync(bytes.fromhex(emitted)) != dict(
            shooter=1, chassis=2, sentry_control=0):
        raise AssertionError(f"incorrect C++ -> simulator sample: {emitted}")
    valid, bad = list(fixtures()), list(malformed())
    inputs = [raw or "-" for raw, _ in valid] + bad
    fields = run("--decode", *inputs)
    canonical = run("--roundtrip", *inputs)
    cases = valid + [(raw, None) for raw in bad]
    for (raw, values), cpp, encoded in zip(cases, fields, canonical, strict=True):
        try:
            decoded = decode_performance_sync(bytes.fromhex(raw))
        except ValueError:
            decoded = None
        if values is None:
            if decoded is not None or cpp != "invalid" or encoded != "invalid":
                raise AssertionError(f"bad input {raw} accepted: {decoded}, {cpp}, {encoded}")
            continue
        expected = {k: v for k, v in zip(FIELDS, values, strict=True) if v is not None}
        text = ",".join("-" if v is None else str(v) for v in values)
        wire = fixture_bytes(values)
        if decoded != expected or cpp != text or encoded != (wire or "-"):
            raise AssertionError(f"{raw!r}: expected {values}, got {decoded}, {cpp}, {encoded}")
        if encode_performance_sync(**decoded).hex() != wire:
            raise AssertionError(f"simulator encoded {decoded} incorrectly")
    print(f"PASS: RobotPerformanceSelectionSync, both directions, {len(valid)} valid, {len(bad)} malformed.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-check", type=Path, required=True)
    verify(parser.parse_args().client_check.resolve())
