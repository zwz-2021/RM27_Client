"""Reject stale feedback, replayed input receipts, wrong windows and infantry publishes."""
import asyncio
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import IsolatedAsyncioTestCase, TestCase
from unittest.mock import patch

from check_simulated_video_pacing import check_pacing, verify
from video_read_only_input import exercise, verify_input


NOTICE = "步兵席只读，请在官方操作端执行赛事操作。"
SEAT = dict(connectionValue="订阅就绪", seatLabel="本地席位 · 步兵（只读）", identityValue="ID 3 · 步兵")
OWNER = dict(productPid=873, hwnd=4660)


class EvidenceTest(TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path = Path(temp.name)
        view = dict(**SEAT, videoPreviewStatus="正在播放")
        self.rows = [
            dict(phase="before", requestedAt=10, at=10.1, sent=422, view=view,
                 labels=dict(**SEAT, labelQuery=dict(**OWNER, totalQueries=2))),
            dict(phase="request", at=10.11, sent=423, action="actionShortcut"),
            dict(phase="reply", at=10.15, sent=426, invoked=True),
            dict(phase="after", requestedAt=10.16, at=10.23, sent=431, view=dict(view, actionFeedbackLabel=NOTICE),
                 labels=dict(**SEAT, labelQuery=dict(**OWNER, totalQueries=3)))]
        self.status = dict(**OWNER, firstFrameAt=3, lastFrameAt=94, clientBusinessPublishes=0)
        self.packets = [dict(clientId="3", kind="broker-publish", topic="GameStatus", at=t) for t in (9.9, 10.4)]
        state = dict(foreground=False, hasForeground=False, isolated=True, inputDesktop=False, target=True,
                     focus=True, active=True, feedback="", buttonFocus=True)
        self.key = dict(**OWNER, frequency=10_000, keyDown=True, keyUp=True,
                        initial=dict(state, buttonFocus=False, ticks=305), beforeKey=dict(state, ticks=306),
                        afterKey=dict(state, ticks=310, feedback=NOTICE))
        button = dict(**OWNER, outcome="invoked", attempts=[dict(state="ready")])
        self.tab = dict(button, control="diagnosticsTab")
        self.button = dict(button, control="competitionActionButton")

    def save(self, name, records):
        (self.path / name).write_text("".join(json.dumps(r) + "\n" for r in records), encoding="utf-8")

    def read(self, mode="f6", controls=None, keys=None):
        self.save("read-only-input.jsonl", [dict(mode=mode, **row) for row in self.rows])
        if mode == "f6" or keys is not None:
            self.save("shortcut.jsonl", [self.key] if keys is None else keys)
        if controls is None:
            controls = [self.tab] if mode == "f6" else [self.button, self.tab]
        self.save("control-queries.jsonl", controls)
        return verify_input(self.path, mode, self.status, self.packets, 5500)

    def test_input_failure_is_retained_alongside_display_failure(self):
        report = dict(sentFrames=60, sendOver100ms=0, inputError="Missing or repeated F6 evidence",
                      displayWhileReceiving=dict(intervals=55, elapsedNs=1_000_000_001, over100ms=0))
        with self.assertRaisesRegex(AssertionError, "F6"):
            check_pacing(report)
        self.assertCountEqual(report["failedChecks"], ["input", "displayRate"])

    def test_focus_and_live_feedback(self):
        result = self.read()
        self.assertEqual(result["observedAfterMs"], 120.)
        self.assertEqual(result["shortcut"], dict(initialToFocusedMs=0.1, sendAndReadMs=0.4,
                                                  feedbackAtFirstRead=True, isolated=True))
        for key in ("initial", "beforeKey", "afterKey"):
            self.key[key].update(isolated=False, foreground=True, hasForeground=True, inputDesktop=True)
        self.assertEqual(self.read()["feedback"], NOTICE)

    def test_block_stale_reordered_missing_and_wrong_window(self):
        before, request, reply, after = self.rows
        for obj, key, value in ((before["view"], "actionFeedbackLabel", NOTICE),
                                (before["view"], "videoPreviewStatus", "画面已过期"),
                                (after["view"], "actionFeedbackLabel", ""),
                                (before["labels"], "identityValue", "ID 103 · 步兵"),
                                (after["labels"]["labelQuery"], "totalQueries", 2),
                                (after["labels"]["labelQuery"], "hwnd", 111),
                                (self.status, "clientBusinessPublishes", 1), (request, "action", "startButton"),
                                (request, "at", 10.2), (before, "requestedAt", 8), (after, "at", 94),
                                (reply, "invoked", 1), (reply, "sent", 5000)):
            with self.subTest(key=key), patch.dict(obj, {key: value}), self.assertRaises(AssertionError):
                self.read()
        self.rows.pop()
        with self.assertRaises(AssertionError):
            self.read()

    def test_reject_lost_focus_incomplete_key_and_other_input(self):
        for part, key, value in ((self.key, "productPid", 4), (self.key, "keyUp", False),
                                 (self.key, "keyDown", False), (self.key, "error", "timeout"),
                                 (self.key["initial"], "feedback", NOTICE), (self.key["initial"], "isolated", False),
                                 (self.key["beforeKey"], "buttonFocus", False), (self.key["afterKey"], "ticks", 306),
                                 (self.key["beforeKey"], "active", False), (self.key["beforeKey"], "focus", False),
                                 (self.key["beforeKey"], "inputDesktop", True), (self.key["afterKey"], "target", False)):
            with self.subTest(key=key), patch.dict(part, {key: value}), self.assertRaises(AssertionError):
                self.read()
        for keys in ([], [self.key, self.key]):
            with self.assertRaises(AssertionError):
                self.read(keys=keys)
        with self.assertRaises(AssertionError):
            self.read(controls=[self.button, self.tab])

    def test_button_cannot_borrow_a_shortcut_or_an_invocation(self):
        self.rows[1]["action"] = "competitionActionButton"
        self.assertEqual(self.read("button")["mode"], "button")
        for controls in ([self.tab], [self.button, self.button, self.tab], [self.tab, self.button],
                         [dict(self.button, hwnd=33), self.tab], [dict(self.button, outcome="invoke-error"), self.tab],
                         [dict(self.button, attempts=[dict(state="missing")]), self.tab]):
            with self.assertRaises(AssertionError):
                self.read("button", controls=controls)
        with self.assertRaises(AssertionError):
            self.read("button", keys=[self.key])

    def test_wire_checks_cover_all_infantry_publications_and_surrounding_status(self):
        for at in (0., 10.11, 90., 95.):
            self.packets.append(dict(clientId="3", kind="client-publish", at=at, topic="CustomControl"))
            with self.assertRaises(AssertionError):
                self.read()
            self.packets.pop()
        self.packets.pop()
        with self.assertRaises(AssertionError):
            self.read()


class ExerciseTest(IsolatedAsyncioTestCase):
    async def test_stop_before_launch_without_continuous_mode(self):
        with patch("check_simulated_video_pacing.recording_frames") as recording:
            with self.assertRaises(AssertionError):
                await verify(Path("fixture"), "Debug", Path("missing"), {}, read_only_input="f6")
            recording.assert_not_called()

    async def test_no_activation_on_old_text_and_no_retry_on_missing_receipt(self):
        trace = SimpleNamespace(first_at=5, frames=[1])
        for old in (True, False):
            with TemporaryDirectory() as temp:
                calls = []

                async def action(name):
                    if name == "gameSnapshot":
                        return SEAT
                    if name == "snapshot":
                        return dict(**SEAT, videoPreviewStatus="正在播放", actionFeedbackLabel=NOTICE if old else "")
                    calls.append(name)
                    raise asyncio.TimeoutError()

                window = SimpleNamespace(evidence=Path(temp), action=action)
                with self.assertRaises(AssertionError if old else asyncio.TimeoutError):
                    await exercise(window, trace, "f6")
                self.assertEqual(calls, [] if old else ["actionShortcut"])
                saved = (window.evidence / "read-only-input.jsonl").read_text(encoding="utf8").splitlines()
                self.assertEqual([json.loads(line)["phase"] for line in saved],
                                 ["before"] if old else ["before", "request"])
