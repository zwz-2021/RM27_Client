"""Independent 5 Hz GameStatus stream crossing all three pre-battle transitions."""
from copy import deepcopy
import unittest

from check_mqtt_receive import INFANTRY_LABEL
from check_simulated_video_pacing import check_pacing
from test_video_status_replay import scenario
from video_match_clock import check_clock, wire_position
from video_status_replay import check_status


def sample(second):
    if second < 180:
        stage, elapsed, left, label = 1, second, 180 - second, "准备阶段"
    elif second < 195:
        stage, elapsed, left, label = 2, second - 180, 195 - second, "十五秒自检"
    elif second < 200:
        stage, elapsed, left, label = 3, second - 195, 200 - second, "五秒倒计时"
    else:
        stage, elapsed, left, label = 4, second - 200, 620 - second, "比赛阶段"

    def field(value):
        return bytes([value]) if value < 128 else bytes([128 + value % 128, value // 128])

    # Independent wire fields 1..10, including explicit zero and both 255 values.
    raw = (b"\x08\x01\x10\x03\x18\x00\x20\x00\x28" + field(stage) + b"\x30" + field(left)
           + b"\x38" + field(elapsed) + bytes.fromhex("400048ff0150ff01"))
    game = dict(current_round=1, total_rounds=3, red_score=0, blue_score=0, current_stage=stage,
                stage_countdown_sec=left, stage_elapsed_sec=elapsed, is_paused=False, game_result=255, end_reason=255)
    return raw.hex(), game, label


def make_fixture(steps, position, rounds=1, unit_packets=()):
    last_second = steps[-1][0]
    base = scenario()
    packets = [packet for packet in base["packets"] if packet["kind"] in ("connect", "subscribe", "suback")]
    for at, wire in unit_packets:
        for client_id, kind, delay in [("sim", "client-publish", -.01), ("3", "broker-publish", 0)]:
            packets.append(dict(at=at + delay, clientId=client_id, kind=kind, topic="GlobalUnitStatus",
                                id=None, hex=wire, qos=0, dup=False, retain=False))
    for i in range((last_second + 1) * 5):
        wire = position(i // 5)[0]
        at = 1.05 + i / 5
        packets += [dict(at=at - .01, clientId="sim", kind="client-publish", topic="GameStatus",
                         id=6, hex=wire, qos=1, dup=False, retain=False),
                    dict(at=at - .005, clientId="sim", kind="broker-puback", id=6),
                    dict(at=at, clientId="3", kind="broker-publish", topic="GameStatus",
                         id=12, hex=wire, qos=1, dup=False, retain=False),
                    dict(at=at + .01, clientId="3", kind="client-puback", id=12)]
    packets.extend(p for p in base["packets"] if p.get("topic") in ("RobotStaticStatus", "RobotDynamicStatus"))
    observations = []
    for i, (second, phase) in enumerate(steps):
        wire, game, label, outcome, totals = position(second)
        summary = (f"局号 {game['current_round']} / 3  ·  比分 红 {game['red_score']} : 蓝 {game['blue_score']}\n"
                   f"剩余 {game['stage_countdown_sec']} 秒  ·  已过 {game['stage_elapsed_sec']} 秒  ·  暂停 否"
                   + outcome)
        view = dict(connectionValue="订阅就绪", seatLabel=INFANTRY_LABEL, identityValue="ID 3 · 步兵",
                    gameValue=label, gameSummary=summary, labelQuery=dict(productPid=42, hwnd=8, totalQueries=i + 1))
        observations.append(dict(phase=phase, requestedAt=1.1 + second, at=1.2 + second, expectedHex=wire,
                                 game=game, view=view, sent=60 * min(second, last_second - 1), settlementTotals=totals,
                                 video=dict(is_streaming=0 < second < last_second, error="", paused=False)))
    return dict(base, packets=sorted(packets, key=lambda p: p["at"]), samples=observations, start=1.3,
                end=last_second + .3, sent=60 * (last_second - 1), transitions=True, rounds=rounds)


def fixture():
    steps = [(0, "before"), (56, "quarter"), (113, "middle"), (169, "three quarters")]
    steps.extend((t, f"second {t}") for t in (179, 180, 194, 195, 199, 200))
    steps.append((227, "after"))
    return make_fixture(steps, lambda t: (*sample(t), "", None))


def clock():
    return [p for p in fixture()["packets"] if p["kind"] == "broker-publish" and p["topic"] == "GameStatus"]


class MatchClockTest(unittest.TestCase):
    def test_fixed_bytes_at_each_boundary(self):
        for second, fields in [(179, "2801300138b301"), (180, "2802300f3800"), (194, "28023001380e"),
                               (195, "280330053800"), (199, "280330013804"), (200, "280430a4033800")]:
            wire = "0801100318002000" + fields + "400048ff0150ff01"
            self.assertEqual(wire_position({"hex": wire}), (1, second))
            self.assertEqual(wire, sample(second)[0])

    def test_live_boundaries_and_full_coverage(self):
        report = check_status(**fixture())
        self.assertEqual(report["stageSeconds"], {1: 180, 2: 15, 3: 5})
        self.assertEqual(report["observations"], 11)
        self.assertEqual([t["stage"] for t in report["transitions"]], [1, 2, 2, 3, 3, 4])
        self.assertEqual(report["confirmedByTopic"]["GameStatus"], 1130)
        self.assertTrue(report["clockWithinLimit"])
        self.assertEqual(report["clientBusinessPublishes"], 0)
        self.assertEqual((report["firstSecond"], report["lastSecond"]), (0, 226))

    def test_stage_and_overall_error_are_checked_before_rounding(self):
        for shifted, peak in [({180: -.2000001, 195: .20}, 195), ({200: .4000001}, 200)]:
            rows = clock()
            for index, row in enumerate(rows):
                # Ramp the displacement in and out. All 5 Hz gaps stay below one second.
                row["at"] += sum(error * max(0, 1 - abs(index - 5 * tick) / 5) for tick, error in shifted.items())
            report = check_clock(rows, transitions=True)
            self.assertFalse(report["clockWithinLimit"])
            self.assertEqual(report["maxClockErrorMs"], 400)
            self.assertEqual(report["maxClockErrorSecond"], peak)
            with self.assertRaisesRegex(AssertionError, "drifted"):
                check_pacing(dict(sentFrames=60, sendOver100ms=0, statusTraffic=dict(report, clientDiagnostics=0),
                                  displayWhileReceiving=dict(intervals=56, elapsedNs=1_000_000_000, over100ms=0)))

    def test_missing_stage_seconds_and_stale_or_invalid_wire(self):
        rows = clock()
        for sequence in (rows[5:], rows[:1005], rows[:975] + rows[980:], rows[:995] + rows[1000:],
                         rows[:904] + rows[909:], rows[:903] + rows[899:]):
            with self.assertRaises(AssertionError):
                check_clock(sequence, transitions=True)
        with self.assertRaises(AssertionError):
            check_clock(rows)
        for field, replacement in (("2000", "2001"), ("2802", "2803"), ("300f", "3010"), ("3800", "3801"),
                                   ("4000", "4001"), ("48ff01", "4801"), ("50ff01", ""), ("1800", "")):
            with self.subTest(field=field), self.assertRaises(AssertionError):
                wire_position({"hex": sample(180)[0].replace(field, replacement)})

    def test_wrong_stage_robot_and_reused_or_missing_window(self):
        for case in ("phase", "tick", "stale", "score", "identity", "query", "inactive", "missing", "game"):
            data = fixture()
            rows = data["samples"]
            target = rows[7]  # 195 s, first second of the countdown.
            if case == "phase":
                target["view"]["gameValue"] = "十五秒自检"
            if case == "tick":
                target.update(game=deepcopy(rows[6]["game"]), view=deepcopy(rows[6]["view"]),
                              expectedHex=rows[6]["expectedHex"])
            if case == "stale":
                target["view"]["gameSummary"] = rows[6]["view"]["gameSummary"]
            if case == "score":
                target["game"]["blue_score"] = 1
            if case == "identity":
                target["view"]["identityValue"] = "ID 103 · 步兵"
            if case == "query":
                target["view"]["labelQuery"]["totalQueries"] -= 1
            if case == "inactive":
                target["video"]["is_streaming"] = False
            if case == "missing":
                del rows[5]
            if case == "game":
                target["expectedHex"] = sample(196)[0]
            with self.subTest(case=case), self.assertRaises(AssertionError):
                check_status(**data)


if __name__ == "__main__":
    unittest.main()
