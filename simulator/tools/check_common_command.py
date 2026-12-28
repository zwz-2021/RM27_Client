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
from simulator.server.state_manager import StateManager


# 固定字节取自 RM26 客户端调用，独立于待验编码器。
FIXTURES = (
    (1, 100, "08011064"), (2, 10, "0802100a"),
    (3, 0, "0803"), (4, 0, "0804"),
    (5, 100, "08051064"), (5, 10, "0805100a"), (6, 60, "0806103c"),
    # RM27 普通兑换的最小步长仍以实际发数传入。
    (1, 10, "0801100a"), (2, 1, "08021001"),
)


def respawn_state(*, paid: bool) -> StateManager:
    """红 1 故意不作为请求对象。蓝 101 只依据本席待复活同步和所属方后勤结算。"""
    state = StateManager()
    state.select_robot(101)
    state.game_status.update(current_stage=4, is_paused=False)
    state.robot_static_status["alive_state"] = 2
    state.global_unit_status["robot_health"][state.robot_ids.index(101)] = 0
    state.set_robot_respawn_status(
        101, is_pending_respawn=True, current_respawn_progress=3 if paid else 10,
        total_respawn_progress=10, can_free_respawn=not paid,
        gold_cost_for_respawn=100, can_pay_for_respawn=paid,
    )
    return state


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
        with patch("simulator.server.mqtt_publisher.mqtt.Client"):
            publisher = MQTTPublisher(state, current_robot_id=state.current_robot_id)
        publisher.connected = True
        publisher.client.is_connected.return_value = True
        generation, robot_id, current_round = state.request_context()
        receipt = SimpleNamespace(is_published=lambda: True)
        publisher._seat_round.remember(generation, current_round, receipt)
        publisher._seat_identity.remember(generation, robot_id, receipt)
        publisher._on_message(publisher.client, None, SimpleNamespace(topic=topic, payload=payload))

    def test_mqtt_rejects_bad_requests_and_supply_while_dead(self):
        state = respawn_state(paid=True)
        before = deepcopy(state.get_state())
        bad = (b"", b"\x08", bytes.fromhex("0803 1065"), bytes.fromhex("0804 1003"),
               bytes.fromhex("0801 1001"), bytes.fromhex("0806 1065"), bytes.fromhex("0807"))
        for payload in bad:
            with self.subTest(payload=payload):
                self.mqtt(state, payload)
                self.assertEqual(state.get_state(), before)
        for cmd, _, hex_bytes in FIXTURES:
            if cmd in (3, 4):
                continue
            self.mqtt(state, bytes.fromhex(hex_bytes))
            self.assertEqual(state.get_state(), before)
        self.mqtt(state, bytes.fromhex("0804"), topic="UnrelatedTopic")
        self.assertEqual(state.get_state(), before)

    def test_mqtt_zero_is_preserved_and_never_replaced_by_robot_id(self):
        for cmd, paid in ((3, False), (4, True)):
            for param in ("", "1000"):
                state = respawn_state(paid=paid)
                blue = state.robot_ids.index(101)
                before = state.global_unit_status["robot_health"].copy()
                self.mqtt(state, bytes.fromhex(f"08{cmd:02x}{param}"))
                before[blue] = 400 if paid else 40
                self.assertEqual(state.global_unit_status["robot_health"], before)
                self.assertEqual(state.global_logistics_status["blue_economy"], 450 if paid else 550)
                self.assertEqual(state.global_logistics_status["red_economy"], 550)
                self.assertEqual(state.robot_static_status["alive_state"], 1)
                self.assertFalse(state.robot_respawn_statuses[101]["is_pending_respawn"])

    def test_socketio_rejects_invalid_or_outside_battle_requests_without_mutation(self):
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
            response = sio.emit.call_args.args[1]
            self.assertFalse(response["success"])
            if cmd in (1, 2, 5):
                self.assertIn("比赛阶段", response["error"])
            else:
                self.assertEqual(response["error"], "not_implemented")
            self.assertEqual(state.get_state(), before)


if __name__ == "__main__":
    unittest.main(verbosity=2)
