"""AT-012/048/062. Compare real RM27 Python and C++ codecs without a network."""
import argparse
from pathlib import Path
import subprocess
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from simulator.protocol.rm27_base_pb2 import RuneActivateCommand
from simulator.server.rune_activate_command import decode_rune_activate_command, encode_rune_activate_command
from simulator.tools.check_rune_activate import MALFORMED, RAW_FIELDS


def verify(executable):
    def run(*args):
        return subprocess.check_output([str(executable), *args], text=True, timeout=30).splitlines()

    emitted, = run("--emit")
    if emitted != "0801" or encode_rune_activate_command().hex() != emitted:
        raise AssertionError("both encoders must produce 08 01")
    message = RuneActivateCommand.FromString(bytes.fromhex(emitted))
    if not message.HasField("activate") or message.activate != 1:
        raise AssertionError("C++ request missing the explicit opening value")

    # Pass unmodified bytes, including malformed inputs, to both decoders.
    cases = {key: "missing" if value is None else str(value) for key, value in RAW_FIELDS.items()}
    cases.update(dict.fromkeys(MALFORMED, "invalid"))
    # Exercise both sides of every uint32 varint width change via Python's encoder.
    for bits in (7, 14, 21, 28, 32):
        for value in (2**bits - 1, 2**bits):
            if value < 2**32:
                cases[RuneActivateCommand(activate=value).SerializeToString().hex()] = str(value)
    client = run("--decode", *(raw or "-" for raw in cases))
    for (raw, expected), actual in zip(cases.items(), client, strict=True):
        try:
            field = decode_rune_activate_command(bytes.fromhex(raw))
            simulator = "missing" if field is None else str(field)
        except ValueError:
            simulator = "invalid"
        if actual != expected or simulator != expected:
            raise AssertionError(f"{raw!r}: expected {expected}, C++ {actual}, Python {simulator}")
    print(f"PASS: RuneActivateCommand, both directions, {len(cases)} inputs ({len(MALFORMED)} malformed).")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-check", type=Path, required=True)
    verify(parser.parse_args().client_check.resolve())
