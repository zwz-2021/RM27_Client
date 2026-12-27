"""P-006 固定字节与模拟器回调。只调用本地处理函数，不启动网络、线程或设备。"""

from __future__ import annotations

import asyncio
import contextlib
from copy import deepcopy
import io
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from google.protobuf.message import DecodeError

from simulator.protocol import rm27_base_pb2 as pb
from simulator.server.common_command import (
    decode_common_command, parse_common_command_data, validate_common_command,
)
from simulator.server.mqtt_publisher import MQTTPublisher


# 固定字节取自 RM26 客户端调用，独立于待验编码器。
FIXTURES = (
    (1, 100, "08011064"), (2, 10, "0802100a"),
    (3, 0, "0803"), (4, 0, "0804"),
    (5, 100, "08051064"), (5, 10, "0805100a"), (6, 60, "0806103c"),
    # RM27 普通兑换的最小步长仍以实际发数传入。
    (1, 10, "0801100a"), (2, 1, "08021001"),
)


class RecordingState:
    """只保存复活工具操作的状态，测试在调用线程内完成。"""

    lock = contextlib.nullcontext()

    def __init__(self):
        self.robot_ids = [1, 3]
        self.current_robot_id = 3  # 当前席位与旧工具首项不同。
        self._default_robot_max_hp = 1000
        self.global_unit_status = {"robot_health": [0, 0]}
        self.respawn_info = {
            rid: {"is_pending": True, "is_dead": True,
                  "current_progress": 10, "total_progress": 10}
            for rid in self.robot_ids
        }
        self.event_queue = []
        self.pay_calls = []

    def get_state(self):
        return {"robotIds": self.robot_ids, "respawnInfo": self.respawn_info}

    def exchange_immediate_respawn(self, index):
        self.pay_calls.append(index)
        return True


class CommonCommandChecks(unittest.TestCase):
    def setUp(self):
        self.quiet = contextlib.redirect_stdout(io.StringIO())
        self.quiet.__enter__()

    def tearDown(self):
        self.quiet.__exit__(None, None, None)

    def test_fixed_bytes_schema_and_presence(self):
        descriptor = pb.CommonCommand.DESCRIPTOR
        self.assertEqual([(f.name, f.number, f.type, f.has_presence)
                          for f in descriptor.fields],
                         [("cmd_type", 1, 13, True), ("param", 2, 13, True)])
        for cmd, value, hex_bytes in FIXTURES:
            with self.subTest(cmd=cmd, value=value):
                decoded = decode_common_command(bytes.fromhex(hex_bytes))
                self.assertEqual((decoded.cmd_type, decoded.param), (cmd, value))
                self.assertEqual(decoded.param_present, cmd not in (3, 4))
                console = parse_common_command_data({"cmd_type": cmd, "param": value})
                self.assertEqual((console.cmd_type, console.param), (cmd, value))
        for cmd in (3, 4):
            explicit = decode_common_command(bytes((8, cmd, 16, 0)))
            self.assertTrue(explicit.param_present)
            self.assertEqual(explicit.param, 0)
            self.assertFalse(parse_common_command_data({"cmd_type": cmd}).param_present)

    def test_bad_numeric_values_and_missing_parameters(self):
        for cmd in (None, True, False, 0, 7, -1, 1.0, "1", 2**32):
            with self.subTest(cmd=cmd), self.assertRaises(ValueError):
                validate_common_command(cmd, 10)
        for cmd in range(1, 7):
            for param in (-1, 2**32, True, False, 1.0, "0", None, [], {}):
                with self.subTest(cmd=cmd, param=param), self.assertRaises(ValueError):
                    validate_common_command(cmd, param)
        for cmd, param in ((1, 0), (1, 1), (1, 11), (2, 0), (3, 1), (3, 101),
                           (4, 3), (4, 103), (5, 1), (5, 60), (6, 0), (6, 101)):
            with self.subTest(cmd=cmd, param=param), self.assertRaises(ValueError):
                validate_common_command(cmd, param)
        for cmd in (1, 2, 5, 6):
            with self.subTest(cmd=cmd), self.assertRaises(ValueError):
                decode_common_command(bytes((8, cmd)))
            with self.assertRaises(ValueError):
                parse_common_command_data({"cmd_type": cmd})
        for data in (None, [], 0, "", {}, {"param": 0}):
            with self.subTest(data=data), self.assertRaises(ValueError):
                parse_common_command_data(data)
        for payload in (b"", b"\x10\x00", b"\x08", b"\x08\x03\x10", b"\x00"):
            with self.subTest(payload=payload), self.assertRaises((ValueError, DecodeError)):
                decode_common_command(payload)

    @staticmethod
    def mqtt(state, payload, topic="CommonCommand"):
        publisher = object.__new__(MQTTPublisher)
        publisher.state_manager = state
        publisher.current_robot_id = state.current_robot_id
        publisher._on_message(None, None, SimpleNamespace(topic=topic, payload=payload))

    def test_mqtt_rejects_bad_requests_and_does_not_apply_unimplemented_exchange(self):
        state = RecordingState()
        before = deepcopy(state.__dict__)
        bad = (b"", b"\x08", bytes.fromhex("0803 1065"), bytes.fromhex("0804 1003"),
               bytes.fromhex("0801 1001"), bytes.fromhex("0806 1065"), bytes.fromhex("0807"))
        for payload in bad:
            with self.subTest(payload=payload):
                self.mqtt(state, payload)
                self.assertEqual(state.__dict__, before)
        for cmd, _, hex_bytes in FIXTURES:
            if cmd in (3, 4):
                continue
            self.mqtt(state, bytes.fromhex(hex_bytes))
            self.assertEqual(state.__dict__, before)
        self.mqtt(state, bytes.fromhex("0804"), topic="UnrelatedTopic")
        self.assertEqual(state.__dict__, before)

    def test_mqtt_zero_is_preserved_and_never_replaced_by_robot_id(self):
        for payload in (bytes.fromhex("0804"), bytes.fromhex("08041000")):
            state = RecordingState()
            self.mqtt(state, payload)
            self.assertEqual(state.pay_calls, [0])
        for payload in (bytes.fromhex("0803"), bytes.fromhex("08031000")):
            state = RecordingState()
            self.mqtt(state, payload)
            self.assertEqual(state.global_unit_status["robot_health"], [100, 0])
            self.assertFalse(state.respawn_info[1]["is_pending"])
            self.assertTrue(state.respawn_info[3]["is_pending"])
            self.assertEqual(state.event_queue[0]["robot_index"], 0)

    def test_socketio_rejects_invalid_or_unimplemented_requests_without_mutation(self):
        import socketio
        from simulator.server.app import create_app
        from simulator.server.main import build_parser

        sio = socketio.AsyncServer(async_mode="asgi")
        with patch("simulator.server.app.socketio.AsyncServer", return_value=sio):
            app = create_app(build_parser().parse_args([]))
        state = app.fastapi_app.state.simulator.state_manager
        handler = sio.handlers["/"]["common_command"]
        sio.emit = AsyncMock()
        before = deepcopy(state.get_state())
        invalid = (None, {}, {"cmd_type": 4, "param": 103},
                   {"cmd_type": 4, "param": None}, {"cmd_type": "4", "param": 0},
                   {"cmd_type": 3, "param": 1}, {"cmd_type": 1, "param": 1},
                   {"cmd_type": 6}, {"cmd_type": 2, "param": True})
        for data in invalid:
            with self.subTest(data=data):
                asyncio.run(handler("test", data))
                self.assertEqual(sio.emit.call_args.args[1],
                                 {"success": False, "error": "invalid_payload"})
                self.assertEqual(state.get_state(), before)
        for cmd, param, _ in FIXTURES:
            if cmd in (3, 4):
                continue
            asyncio.run(handler("test", {"cmd_type": cmd, "param": param}))
            self.assertEqual(sio.emit.call_args.args[1],
                             {"success": False, "error": "not_implemented"})
            self.assertEqual(state.get_state(), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
