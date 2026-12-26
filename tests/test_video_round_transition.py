"""Fixed timeout, next-round bytes and negative controls for a running video window."""
from collections import deque
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock

from test_video_match_clock import make_fixture, sample
from video_match_clock import check_clock, check_judgement, wire_position
from video_status_replay import ReplayConsole, check_status


# Explicit 1/3, red 0 blue 1, stage 5, both times zero, unpaused, blue wins on control.
SETTLEMENT = "0801100318002001280530003800400048025002"
UNIT = "0801300168007000780680010a"  # Both bases alive. Team damage 0/0 is separate from attack totals.


def position(second):
    totals = dict(total_CP_red=6, total_CP_blue=10, total_damage_red=50, total_damage_blue=0)
    if second < 620:
        return *sample(second), "", totals
    if second == 620:
        game = dict(current_round=1, total_rounds=3, red_score=0, blue_score=1, current_stage=5,
                    stage_countdown_sec=0, stage_elapsed_sec=0, is_paused=False, game_result=2, end_reason=2)
        return SETTLEMENT, game, "结算阶段", "\n结果 蓝方胜  ·  结束原因 控制度", totals
    wire, game, label = sample(second - 621)
    game.update(current_round=2, blue_score=1)
    return wire.replace("0801100318002000", "0802100318002001"), game, label, "", dict.fromkeys(totals, 0)


def fixture():
    steps = [(0, "before"), (160, "quarter")]
    steps.extend((t, f"second {t}") for t in (179, 180, 194, 195, 199, 200))
    steps.extend([(320, "middle"), (480, "three quarters"), (619, "second 619"), (620, "second 620"),
                  (621, "round 2 second 0"), (624, "round 2 second 3"), (642, "after")])
    return make_fixture(steps, position, rounds=2, unit_packets=[(619.55, UNIT), (620.55, UNIT)])


class MatchRestartTest(unittest.TestCase):
    def test_score_and_settlement_observed_before_restart(self):
        result = check_status(**fixture())
        self.assertEqual(result["observations"], 15)
        self.assertEqual(result["stageSeconds"], {1: 180, 2: 15, 3: 5, 4: 420})
        self.assertEqual([(p["round"], p["second"], p["stage"]) for p in result["transitions"][-4:]],
                         [(1, 619, 4), (1, 620, 5), (2, 0, 1), (2, 3, 1)])
        self.assertEqual(result["judgement"], dict(red=6, blue=10, samples=2))
        self.assertEqual(result["confirmedByTopic"], {"GameStatus": 3205})
        self.assertTrue(result["clockWithinLimit"])
        self.assertEqual((result["lastRound"], result["lastSecond"]), (2, 20))  # The later "after" observation falls outside the stream.
        self.assertEqual(result["clientBusinessPublishes"], 0)

    def test_known_wire_and_rejections(self):
        next_round = "0802100318002001280130b4013800400048ff0150ff01"
        self.assertEqual(position(621)[0], next_round)
        self.assertEqual(wire_position(dict(hex=SETTLEMENT)), (1, 620))
        self.assertEqual(wire_position(dict(hex=next_round)), (2, 0))
        for data, field, value in [(SETTLEMENT, "4802", "4801"), (SETTLEMENT, "5002", "5003"),
                                   (SETTLEMENT, "3800", "3801"), (SETTLEMENT, "2001", "2000"),
                                   (next_round, "2001", "2000"), (next_round, "48ff01", "4802"),
                                   (next_round, "50ff01", ""), (next_round, "0802", "0803")]:
            with self.subTest(field=field, value=value), self.assertRaises(AssertionError):
                wire_position(dict(hex=data.replace(field, value, 1)))

    def test_control_on_the_correct_side_and_intact_bases(self):
        def observed(at, wire):
            return dict(kind="broker-publish", topic="GlobalUnitStatus", at=at, hex=wire)

        for rows in ([], [observed(17.99, UNIT)], [observed(20, UNIT)],
                     [observed(18, UNIT), observed(19, UNIT.replace("7806", "780a"))],
                     [observed(18, UNIT.replace("80010a", ""))], [observed(18, UNIT.replace("3001", "3000"))]):
            with self.subTest(rows=rows), self.assertRaises(AssertionError):
                check_judgement(rows, 20)

    def test_no_shortcuts_or_reversal_and_drift_in_the_new_round(self):
        rows = [r for r in fixture()["packets"] if r["kind"] == "broker-publish" and r["topic"] == "GameStatus"]
        for index, replacement in [(3100, 3105), (3105, 3110), (3115, 3100), (3115, 3110)]:
            sequence = [dict(row) for row in rows]
            for i in range(5):
                sequence[index + i]["hex"] = rows[replacement]["hex"]
            with self.subTest(index=index, replacement=replacement), self.assertRaises(AssertionError):
                check_clock(sequence, transitions=True, rounds=2)
        for i, row in enumerate(rows[3105:]):
            row["at"] += min(i / 10, 1) * .4000001
        result = check_clock(rows, transitions=True, rounds=2)
        self.assertFalse(result["clockWithinLimit"])
        self.assertEqual(result["maxClockErrorRound"], 2)
        self.assertEqual(result["maxClockErrorMs"], 400)

    def test_incomplete_window_evidence_or_stale_result(self):
        for case in ("no-result", "wrong-result", "stale", "totals", "score", "window", "wire", "order"):
            data = fixture()
            rows = data["samples"]
            settled, opening = rows[-4:-2]
            if case == "no-result":
                del rows[-4]
            if case == "wrong-result":
                view = settled["view"]
                view["gameSummary"] = view["gameSummary"].replace("蓝方胜", "红方胜")
            if case == "stale":
                opening["view"]["gameSummary"] += "\n结果 蓝方胜  ·  结束原因 控制度"
            if case == "totals":
                opening["settlementTotals"]["total_damage_red"] = 50
            if case == "score":
                opening["game"]["blue_score"] = 0
            if case == "window":
                opening["view"]["labelQuery"]["hwnd"] += 1
            if case == "wire":
                opening["expectedHex"] = SETTLEMENT
            if case == "order":
                rows[-4], rows[-3] = rows[-3], rows[-4]
            with self.subTest(case=case), self.assertRaises(AssertionError):
                check_status(**data)


class RestartGuardTest(unittest.IsolatedAsyncioTestCase):
    async def test_only_restart_after_a_live_settlement(self):
        settled = fixture()["samples"][-4]
        for case in ("valid", "early", "missing", "old", "wrong-recipient", "wrong-payload"):
            with self.subTest(case=case), TemporaryDirectory() as temp:
                state = dict(gameStatus=settled["game"], videoStatus=dict(current_video="test.mp4"),
                             globalUnitStatus=settled["settlementTotals"])
                window = SimpleNamespace(action=AsyncMock(return_value=settled["view"]))
                command = AsyncMock()
                console = ReplayConsole("localhost:80", command, AsyncMock(return_value=state),
                                        SimpleNamespace(sock=SimpleNamespace(frames=[1])),
                                        Path("test.mp4"), Path(temp))
                console.pending = deque([(1, 620), (2, 0)])
                console.rounds, console.transitions = 2, True
                now = time.monotonic()
                console.started_at = now - (619 if case == "early" else 621)
                packet = dict(clientId="103" if case == "wrong-recipient" else "3", topic="GameStatus",
                              at=now - (2 if case == "old" else .02), kind="broker-publish",
                              hex=sample(619)[0] if case == "wrong-payload" else SETTLEMENT)
                if case == "valid":
                    await console.sample_boundary(window, [packet])
                    command.assert_awaited_once_with("start")
                    self.assertEqual(console.number, 2)
                else:
                    if case == "early":
                        await console.sample_boundary(window, [packet])
                        window.action.assert_not_awaited()
                    else:
                        with self.assertRaisesRegex(AssertionError, "No settlement receipt"):
                            await console.sample_boundary(window, [] if case == "missing" else [packet])
                    command.assert_not_awaited()
                    self.assertEqual(console.number, 1)


if __name__ == "__main__":
    unittest.main()
