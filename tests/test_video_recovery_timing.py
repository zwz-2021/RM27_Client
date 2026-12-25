"""Timing evidence must not turn an expired picture, acknowledgement or old observation into a pass."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, Mock, patch

from check_simulated_video_loss import check_blue_recovery
from check_udp_receive import Window
from simulator.protocol.rm27_base_pb2 import RobotDynamicStatus
from video_recovery_timing import RecoverySender, RecoveryWindow, health_delivery, save_recovery


class RecoveryTimingTest(unittest.TestCase):
    def setUp(self):
        self.start = dict(clientId="3", connection=1, kind="connect", at=1, connectedAt=1.1)
        self.sent = dict(clientId="3", connection=1, kind="broker-publish", topic="RobotDynamicStatus",
                         id=5, at=5, qos=1, retain=False,
                         hex=RobotDynamicStatus(current_health=323).SerializeToString().hex())
        self.ack = dict(clientId="3", connection=1, kind="client-puback", at=6, id=5)

    def test_first_target_after_request_with_same_connection_receipt(self):
        rows = [self.start, dict(self.sent, id=1, at=2), dict(self.sent, id=2, hex=""),
                dict(self.sent, id=3, hex="ff"), self.sent, dict(self.ack, connection=2), self.ack]
        self.assertEqual(health_delivery(rows, 3), dict(index=4, at=5, connection=1, id=5, ackIndex=6, ackAt=6))
        self.assertIsNone(health_delivery(rows, None))
        self.assertIsNone(health_delivery(rows, 7))

    def test_missing_or_ambiguous_ack_stays_unknown_even_with_later_success(self):
        for other in ([], [dict(self.ack, connection=2)], [dict(self.ack, id=4)], [dict(self.ack, at=4)],
                      [dict(self.ack, connection=True)], [dict(self.ack, clientId="4")], [self.sent, self.ack], [self.ack, self.ack],
                      [dict(self.start, kind="closed"), self.ack], [self.start, self.ack]):
            with self.subTest(other=other):
                rows = [self.start, self.sent, *other, dict(self.sent, id=6, at=8), dict(self.ack, id=6, at=9)]
                self.assertEqual(health_delivery(rows, 3),
                                 dict(index=1, at=5, connection=1, id=5, ackIndex=None, ackAt=None))
        for invalid in (None, 7):
            rows = [dict(self.start, connectedAt=invalid), self.sent, self.ack]
            self.assertIsNone(health_delivery(rows, 3)["ackAt"])
        for invalid in (dict(qos=0), dict(retain=True), dict(id=None), dict(connection=None)):
            self.assertIsNone(health_delivery([self.start, dict(self.sent, **invalid), self.ack], 3)["ackAt"])

    def test_prefix_and_partial_send_do_not_advance_blue_bounds(self):
        timing = {}
        sock = Mock()
        sock.sendto.side_effect = [9, 9, 9, 0]
        sender = RecoverySender(sock, 65536, timing)
        with patch("video_recovery_timing.monotonic", side_effect=[1, 2, 4, 8]):
            for header in ("ffff0000", "00000000", "00010000", "00020000"):
                packet = bytes.fromhex(header + "0000000141")
                sender.sendto(packet, ("127.0.0.1", 3334))
        self.assertEqual(timing, dict(firstBlueId=0, firstBlueAt=2, lastBlueId=1, lastBlueAt=4))
        self.assertEqual(sock.sendto.call_count, 4)


class RecoveryWindowTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.path = Path(directory.name)
        self.timing = dict(commandAt=None, commandOkAt=None, observedAt=None)
        self.window = RecoveryWindow(Window(None, self.path), self.timing)
        self.playing = dict(healthValue="322", videoPreviewStatus="正在播放", connectionValue="订阅就绪")
        self.current = dict(self.playing, healthValue="323")

    async def test_same_overview_read_and_pixels_precede_diagnostics(self):
        rates = dict(udpFrameRateLabel="最近 1 秒完整组帧：60 帧/秒", videoDecodeRateLabel="最近 1 秒解码输出：60 帧/秒",
                     videoPresentationRateLabel="最近 1 秒控件交付：60 帧/秒")
        setter = AsyncMock()
        views = [self.playing, self.current, dict(rgb=[[0, 0, 255]] * 4, sideMargin=[0, 0, 0]), {}, rates, {}]
        (self.path / "capture.png").touch()
        with patch.object(Window, "action", side_effect=views):
            self.assertEqual(await check_blue_recovery(self.window, setter, [], self.timing), rates)
        setter.assert_awaited_once_with(323)
        actions = self.timing["actions"]
        self.assertEqual([x["action"] for x in actions],
                         ["snapshot", "snapshot", "capturePreview", "diagnosticsTab", "snapshot", "overviewTab"])
        self.assertLessEqual(actions[0]["returnedAt"], self.timing["commandAt"])
        self.assertLessEqual(self.timing["commandOkAt"], actions[1]["requestedAt"])
        self.assertLessEqual(actions[1]["returnedAt"], self.timing["observedAt"])

    async def test_split_views_cannot_pass_and_timeout_evidence_survives(self):
        views = [self.playing, self.playing, dict(self.current, videoPreviewStatus="画面已过期")]
        with patch.object(Window, "action", side_effect=views), patch("check_udp_receive.time") as clock:
            clock.monotonic.side_effect = [1, 2, 3, 14.1]
            with self.assertRaisesRegex(AssertionError, "third MQTT value during recovery timed out"):
                await check_blue_recovery(self.window, AsyncMock(), [], self.timing)
        save_recovery(self.path, self.timing, [])
        saved = json.loads((self.path / "recovery-timing.json").read_text("utf-8"))
        self.assertEqual([r["healthValue"] for r in saved["actions"]], ["322", "322", "323"])
        self.assertIsNotNone(saved["commandOkAt"])
        self.assertIsNone(saved["observedAt"])
        self.assertIsNone(saved["delivery"])
        self.assertEqual(json.loads((self.path / "broker-client-packets.json").read_text("utf-8")), [])

    async def test_failed_command_and_failed_read_leave_no_success_time(self):
        with patch.object(Window, "action", side_effect=[self.playing, TimeoutError()]):
            with self.assertRaises(TimeoutError):
                await check_blue_recovery(self.window, AsyncMock(side_effect=TimeoutError()), [], self.timing)
            self.assertIsNotNone(self.timing["commandAt"])
            self.assertIsNone(self.timing["commandOkAt"])
            with self.assertRaises(TimeoutError):
                await self.window.action("snapshot")
        self.assertIsNone(self.timing["actions"][-1]["returnedAt"])
        self.assertIsNone(self.timing["observedAt"])
