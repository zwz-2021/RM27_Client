"""Three-round timing, score and traffic fixtures independent of the simulator."""
from collections import deque
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from test_video_match_clock import make_fixture, sample
from test_video_round_transition import UNIT, position
from video_match_clock import check_clock, wire_position
from video_status_replay import PacketHistory, ReplayConsole, align_publications, check_status


SECOND_RESULT = "0802100318012001280530003800400048015002"
SECOND_UNIT = "0801300168007000780a800106"
RED_LEADS = dict(total_CP_red=10, total_CP_blue=6, total_damage_red=0, total_damage_blue=50)


def series_position(t):
    if t <= 621:
        return position(t)
    if t < 1241:
        wire, game, label, result, _ = position(t)
        return wire, game, label, result, RED_LEADS.copy()
    if t == 1241:
        game = dict(current_round=2, total_rounds=3, red_score=1, blue_score=1, current_stage=5,
                    stage_countdown_sec=0, stage_elapsed_sec=0, is_paused=False, game_result=1, end_reason=2)
        return SECOND_RESULT, game, "结算阶段", "\n结果 红方胜  ·  结束原因 控制度", RED_LEADS.copy()
    wire, game, label = sample(t - 1242)
    game.update(current_round=3, red_score=1, blue_score=1)
    return wire.replace("0801100318002000", "0803100318012001"), game, label, "", dict.fromkeys(RED_LEADS, 0)


def series():
    steps = [(0, "before"), (450, "quarter"), (900, "middle"), (1350, "three quarters"), (1802, "after")]
    for n, origin in enumerate((0, 621, 1242), 1):
        ticks = [179, 180, 194, 195, 199, 200]
        if n > 1:
            ticks += [0, 3]
        if n < 3:
            ticks += [619, 620]
        for t in ticks:
            steps.append((origin + t, f"round {n} second {t}" if n > 1 else f"second {t}"))
    return make_fixture(sorted(steps), series_position, rounds=3,
                        unit_packets=[(620.55, UNIT), (1240.55, SECOND_UNIT), (1241.55, SECOND_UNIT)])


class SeriesTest(unittest.TestCase):
    def test_thirty_minutes_crossing_two_settlements(self):
        report = check_status(**series())
        self.assertEqual(report["observations"], 31)
        complete = {1: 180, 2: 15, 3: 5, 4: 420}
        self.assertEqual(report["stageSecondsByRound"], {1: complete, 2: complete, 3: {1: 180, 2: 15, 3: 5}})
        self.assertEqual(report["judgementsByRound"], {1: dict(red=6, blue=10, samples=1),
                                                       2: dict(red=10, blue=6, samples=2)})
        self.assertEqual(report["confirmedByTopic"], {"GameStatus": 9005})
        self.assertEqual(report["matchedPublications"], sum(report["deliveries"].values()))
        self.assertEqual((report["lastRound"], report["lastSecond"]), (3, 559))
        self.assertTrue(report["clockWithinLimit"])

    def test_second_and_third_round_boundaries(self):
        fresh = "0803100318012001280130b4013800400048ff0150ff01"
        self.assertEqual(series_position(1242)[0], fresh)
        self.assertEqual(wire_position(dict(hex=SECOND_RESULT)), (2, 620))
        self.assertEqual(wire_position(dict(hex=fresh)), (3, 0))
        for bad in (fresh.replace("1801", "1800"), fresh.replace("2001", "2000"),
                    fresh.replace("48ff0150ff01", "48015002"), SECOND_RESULT.replace("4801", "4802"),
                    SECOND_RESULT.replace("0802", "0803")):
            with self.subTest(wire=bad), self.assertRaises(AssertionError):
                wire_position(dict(hex=bad))

    def test_stale_totals_wrong_winner_and_early_restart(self):
        data = series()
        rows = {s["phase"]: s for s in data["samples"]}
        wrong = rows["round 2 second 620"]["view"]["gameSummary"].replace("红方胜", "蓝方胜")
        for key, override in [("round 2 second 0", dict(settlementTotals=RED_LEADS)),
                              ("round 2 second 3", dict(settlementTotals=dict.fromkeys(RED_LEADS, 0))),
                              ("round 3 second 3", dict(settlementTotals=RED_LEADS)),
                              ("round 2 second 620", dict(view=dict(rows["round 2 second 620"]["view"],
                                                                     gameSummary=wrong)))]:
            with self.subTest(key=key), patch.dict(rows[key], override), self.assertRaises(AssertionError):
                check_status(**data)
        for row in data["packets"]:
            if row.get("hex") == SECOND_UNIT:
                row["hex"] = UNIT
        with self.assertRaisesRegex(AssertionError, "settlement control"):
            check_status(**data)
        clocks = [r for r in data["packets"] if r["kind"] == "broker-publish" and r["topic"] == "GameStatus"]
        for i in range(5):
            clocks[1241 * 5 + i]["hex"] = clocks[1242 * 5]["hex"]
        with self.assertRaisesRegex(AssertionError, "round switch"):
            check_clock(clocks, transitions=True, rounds=3)

    def test_late_clock_drift_and_missing_third_battle(self):
        clocks = [r for r in series()["packets"] if r["kind"] == "broker-publish" and r["topic"] == "GameStatus"]
        with self.assertRaises(AssertionError):
            check_clock(clocks[:1443 * 5], transitions=True, rounds=3)
        for i, row in enumerate(clocks[1442 * 5:]):
            row["at"] += min(i / 15, 1) * .401
        report = check_clock(clocks, transitions=True, rounds=3)
        self.assertEqual(report["maxClockErrorRound"], 3)
        self.assertFalse(report["clockWithinLimit"])


class HistoryTest(unittest.TestCase):
    def test_record_limit_fails_even_if_no_missing_clock_is_visible(self):
        rows = PacketHistory()
        self.assertEqual(rows.limit, 196608)
        with patch.object(rows, "limit", 1):
            rows.append({"id": 1})
            self.assertFalse(rows.overflow)
            rows.append({"id": 2})
            self.assertTrue(rows.overflow)
            self.assertEqual(rows, [{"id": 1}])
        with self.assertRaisesRegex(AssertionError, "recording budget"):
            check_status(rows, [], 1, 3, 5, {}, records=[])

    def test_topic_order_including_publications_around_both_edges(self):
        def row(t, value="aa"):
            return dict(at=t, hex=value)
        src = [row(.7), row(.999), row(1.3), row(1.6, "bb"), row(2.1), row(3), row(3.999)]
        down = [row(1.01), row(1.31), row(1.61, "bb"), row(2.11), row(3.01)]
        self.assertEqual(align_publications("test", src, down, 1, 4), src[1:-1])
        for bad in ([], down[2:], down[:-1], [*down, down[-1]], [*down[:2], *down[3:]],
                    [down[0], down[2], down[1], *down[3:]]):
            with self.subTest(length=len(bad)), self.assertRaises(AssertionError):
                align_publications("test", src, bad, 1, 4)
        with self.assertRaises(AssertionError):
            align_publications("test", [row(1), row(1.2), row(1.4)], [row(1.01), row(1.41)], 1, 4)


class SeriesCommandTest(unittest.IsolatedAsyncioTestCase):
    async def test_second_fixture_requires_a_cleared_opening(self):
        opening = next(s for s in series()["samples"] if s["phase"] == "round 2 second 0")
        for stale in (True, False):
            with self.subTest(stale=stale), TemporaryDirectory() as tmp:
                state = dict(gameStatus=opening["game"], videoStatus=dict(current_video="fixture.mp4"),
                             globalUnitStatus=RED_LEADS if stale else opening["settlementTotals"])
                window = SimpleNamespace(action=AsyncMock(return_value=opening["view"]))
                command = AsyncMock()
                console = ReplayConsole("localhost:80", command, AsyncMock(return_value=state),
                                        SimpleNamespace(sock=SimpleNamespace(frames=[1])),
                                        Path("fixture.mp4"), Path(tmp))
                console.number, console.rounds, console.transitions = 2, 3, True
                console.started_at = time.monotonic() - .2
                console.pending = deque([(2, 0), (2, 3)])
                if stale:
                    with self.assertRaisesRegex(AssertionError, "stale totals"):
                        await console.sample_boundary(window, [])
                    command.assert_not_awaited()
                else:
                    await console.sample_boundary(window, [])
                    command.assert_awaited_once_with("set_settlement_totals", expected_round=2, **RED_LEADS)
                    self.assertEqual(console.number, 2)


if __name__ == "__main__":
    unittest.main()
