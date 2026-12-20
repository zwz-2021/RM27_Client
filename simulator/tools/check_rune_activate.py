"""Offline RM27 §2.2.26 fixtures. No broker, publication or authorization."""

import unittest
from contextlib import redirect_stdout
from io import StringIO
from types import SimpleNamespace
from unittest.mock import patch

from simulator.protocol import rm27_base_pb2 as pb
from simulator.server.mqtt_publisher import MQTTPublisher
from simulator.server.rune_activate_command import decode_rune_activate_command, encode_rune_activate_command
from simulator.server.state_manager import StateManager


# Literals independent of the generated schema and the C++ fixtures.
RAW_FIELDS = {
    "": None, "0800": 0, "0801": 1, "0803": 3, "087f": 127, "088001": 128,
    "08ffffffff0f": 4294967295, "088100": 1, "880001": 1,
    "08030801": 1, "08010800": 0, "080108ffffffff0f": 4294967295,
    "10010801": 1, "080112020800": 1, "13080114": None, "120208010800": 0,
    "1000131b08011c140805": 5, "1100010203040506071d04030201": None,
    "10ffffffffffffffffff010800": 0, "13" * 100 + "14" * 100 + "0801": 1,
}
MALFORMED = (
    "00", "01", "08", "0880", "090000000000000000", "0a0101", "0b0c", "0d00000000", "0e", "0f",
    "088080808010", "088180808010", "0881808080808080808002", "08" + "80" * 10 + "00",
    "888080801001", "88808080800001", "0d000000000801", "0881808080100801", "0801088180808010",
    "080100", "080108", "08011080", "08011081808080808080808002", "0801110011", "08011202ff",
    "0801128080808010", "0801130801", "080114", "0801131c", "08011d000000", "13" * 101 + "14" * 101,
)


class RuneActivateChecks(unittest.TestCase):
    def test_schema_and_only_defined_request(self):
        desc = pb.RuneActivateCommand.DESCRIPTOR
        self.assertEqual(desc.full_name, "rm27.wire.RuneActivateCommand")
        field, = desc.fields
        self.assertEqual((field.name, field.number, field.type), ("activate", 1, field.TYPE_UINT32))
        self.assertTrue(field.has_presence)
        self.assertFalse(field.is_repeated)
        self.assertEqual(pb.RuneActivateCommand().SerializeToString(), b"")
        self.assertEqual(pb.RuneActivateCommand(activate=0).SerializeToString(), b"\x08\x00")
        self.assertEqual(encode_rune_activate_command(), b"\x08\x01")
        # Identical bytes under the downlink topic mean inactive.
        self.assertEqual(pb.RuneStatusSync.FromString(b"\x08\x01").rune_status, 1)

    def test_raw_presence_repetition_and_extensions(self):
        for raw, expected in RAW_FIELDS.items():
            with self.subTest(raw=raw):
                self.assertEqual(decode_rune_activate_command(bytes.fromhex(raw)), expected)
        self.assertEqual(decode_rune_activate_command(bytearray([8, 1])), 1)

    def test_invalid_does_not_yield_a_partial_request(self):
        for raw in MALFORMED:
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                decode_rune_activate_command(bytes.fromhex(raw))
        for payload in (None, True, 1, "0801", [8, 1]):
            with self.subTest(payload=payload), self.assertRaises(ValueError):
                decode_rune_activate_command(payload)

    def test_local_memory_guard(self):
        padding = bytes(1024 * 1024 - 6)
        self.assertEqual(decode_rune_activate_command(bytes.fromhex("12faff3f") + padding + b"\x08\x01"), 1)
        with self.assertRaises(ValueError):
            decode_rune_activate_command(bytes.fromhex("12fbff3f") + padding + b"\0\x08\x01")

    def test_legacy_callback_remains_narrower_than_the_wire_decoder(self):
        with redirect_stdout(StringIO()), patch("simulator.server.mqtt_publisher.mqtt.Client"):
            state = StateManager()
            pub = MQTTPublisher(state)
            pub.select_robot(103)
            pub.connected = True
            pub.client.is_connected.return_value = True

            def receive(payload, *, retained=False, client=None, topic="RuneActivateCommand"):
                msg = SimpleNamespace(topic=topic, payload=payload, retain=retained)
                pub._on_message(pub.client if client is None else client, None, msg)

            for raw in (*RAW_FIELDS, *MALFORMED):
                if raw != "0801":
                    receive(bytes.fromhex(raw))
                    self.assertEqual(state.get_rune_status("blue")["rune_status"], 1, raw)
            request = encode_rune_activate_command()
            receive(request, retained=True)
            receive(request, client=object())
            receive(request, topic="RuneStatusSync")
            self.assertEqual(state.get_rune_status("blue")["rune_status"], 1)
            receive(request)
            self.assertEqual(state.get_rune_status("blue")["rune_status"], 2)
            self.assertEqual(state.get_rune_status("red")["rune_status"], 1)
            pub.client.publish.assert_not_called()


if __name__ == "__main__":
    unittest.main(verbosity=2)
