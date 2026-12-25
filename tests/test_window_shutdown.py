"""AT-060/066. Keep the first observation failure and collect driver shutdown evidence."""
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import AsyncMock, Mock, patch

from check_udp_receive import open_window


class WindowShutdownTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        folder = TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.config = Path(folder.name) / "heavy.json"
        self.closed = self.config.with_name("closed.json")

    async def exercise(self, exit_code, *, missing=False):
        process = Mock(stdout=asyncio.StreamReader(), wait=AsyncMock(return_value=exit_code))
        process.stdin.drain = AsyncMock()
        process.stdout.feed_data(b'{"ready":true}\n{"invoked":true}\n')
        if exit_code == 0:
            process.stdout.feed_data(b'{"observation":"closed","productPid":123}\n')
        process.stdout.feed_eof()
        with patch("asyncio.create_subprocess_exec", new=AsyncMock(return_value=process)):
            async with open_window(self.config, "Test", "Release") as window:
                await window.action("actionShortcut")
                if missing:
                    raise AssertionError("missing F6 feedback")

    async def test_feedback_failure_still_saves_close_receipt(self):
        with self.assertRaisesRegex(AssertionError, "missing F6 feedback"):
            await self.exercise(0, missing=True)
        self.assertEqual(json.loads(self.closed.read_bytes()), {"observation": "closed", "productPid": 123})

    async def test_driver_failure_preserves_feedback_failure(self):
        with self.assertRaisesRegex(AssertionError, "missing F6 feedback") as caught:
            await self.exercise(1, missing=True)
        self.assertIn("Window driver exited with code 1", caught.exception.__notes__[0])
        self.assertFalse(self.closed.exists())

    async def test_driver_failure_alone_fails_check(self):
        with self.assertRaisesRegex(AssertionError, "Window driver exited with code 1"):
            await self.exercise(1)
        self.assertFalse(self.closed.exists())
