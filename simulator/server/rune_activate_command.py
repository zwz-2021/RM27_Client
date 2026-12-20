"""Offline RM27 §2.2.26 codec. No MQTT, seat selection or state changes."""

from ..protocol.optional_uint32 import decode_optional_uint32
from ..protocol.rm27_base_pb2 import RuneActivateCommand


def encode_rune_activate_command() -> bytes:
    """The only defined request is to start activation."""
    return RuneActivateCommand(activate=1).SerializeToString()


def decode_rune_activate_command(payload: bytes) -> int | None:
    """Return the raw optional field. A value of 1 grants no permission to act."""
    return decode_optional_uint32(payload, RuneActivateCommand.DESCRIPTOR).get("activate")
