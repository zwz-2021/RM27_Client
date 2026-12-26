"""Independent preparation bytes and counterexamples for concurrent infantry playback."""
from copy import deepcopy
import unittest

from check_mqtt_receive import INFANTRY_LABEL, INFANTRY_TOPICS
from check_simulated_video_pacing import check_pacing
from video_status_replay import check_status


def wire(tick):
    # GameStatus fields 1..10. Remaining seconds still require a two-byte varint here.
    return f"0801100318002000280130{180 - tick:02x}0138{tick:02x}400048ff0150ff01"


def scenario():
    packets = [
        dict(at=0, clientId="sim", kind="connect", cleanSession=True),
        dict(at=0, clientId="3", kind="connect", cleanSession=True),
        dict(at=.01, clientId="3", kind="subscribe", id=4, topics=[(t, 1) for t in INFANTRY_TOPICS]),
        dict(at=.02, clientId="3", kind="suback", id=4, codes=[1] * len(INFANTRY_TOPICS))]
    for n in range(33):
        tick, at = n // 5, .05 + n / 5
        packets.append(dict(at=at - .01, clientId="sim", kind="client-publish", topic="GameStatus",
                            hex=wire(tick), id=99, qos=1, retain=False, dup=False))
        packets.append(dict(at=at - .005, clientId="sim", kind="broker-puback", id=99))
        packets.append(dict(at=at, clientId="3", kind="broker-publish", topic="GameStatus",
                            hex=wire(tick), qos=1, retain=False, dup=False, id=n % 3 + 1))
        packets.append(dict(at=at + .01, clientId="3", kind="client-puback", id=n % 3 + 1))
    for topic, data in (("RobotStaticStatus", "20032803"), ("RobotDynamicStatus", "08c801")):
        packets.append(dict(at=2.51, clientId="sim", kind="client-publish", topic=topic, qos=0,
                            hex=data, retain=False, dup=False, id=None))
        packets.append(dict(at=2.52, clientId="3", kind="broker-publish", topic=topic, qos=0,
                            hex=data, retain=False, dup=False, id=None))
    samples = []
    for i, (label, tick) in enumerate(zip(("before", "quarter", "middle", "three quarters", "after"),
                                         (0, 2, 3, 4, 6))):
        game = dict(current_round=1, total_rounds=3, red_score=0, blue_score=0, current_stage=1,
                    stage_countdown_sec=180 - tick, stage_elapsed_sec=tick, is_paused=False,
                    game_result=255, end_reason=255)
        view = dict(connectionValue="订阅就绪", seatLabel=INFANTRY_LABEL, identityValue="ID 3 · 步兵",
                    gameValue="准备阶段", labelQuery=dict(productPid=42, hwnd=8, totalQueries=i + 1),
                    gameSummary=f"局号 1 / 3  ·  比分 红 0 : 蓝 0\n剩余 {180-tick} 秒  ·  已过 {tick} 秒  ·  暂停 否")
        video = dict(is_streaming=i in (1, 2, 3), paused=False, error="")
        samples.append(dict(phase=label, requestedAt=tick + .1, at=tick + .2, sent=60 * i,
                            expectedHex=wire(tick), game=game, view=view, video=video))
    return dict(packets=sorted(packets, key=lambda p: p["at"]), samples=samples, start=1, end=5,
                sent=240, records=[], receipt=dict(observation="closed", productPid=42, exitMs=100))


class StatusReplayTest(unittest.TestCase):
    def test_overlap_only_and_legal_identifier_reuse(self):
        data = scenario()
        data["packets"].pop()  # A final PUBACK after the playback window is outstanding.
        report = check_status(**data)
        self.assertEqual(report["observations"], 5)
        self.assertEqual(report["confirmedByTopic"], {"GameStatus": 20})
        self.assertEqual(report["unconfirmedOutsidePlayback"], 1)
        self.assertEqual(report["deliveries"]["GameStatus"], 20)
        self.assertEqual((report["firstSecond"], report["lastSecond"]), (1, 4))
        self.assertEqual(report["maxIntervalMs"], 200)
        self.assertEqual(report["clientBusinessPublishes"], 0)

    def test_match_both_hops_independently(self):
        data = scenario()
        rows = data["packets"]
        target = next(p for p in rows if p["kind"] == "broker-publish" and p["topic"] == "RobotStaticStatus")
        target.update(qos=1, id=17)
        rows.insert(rows.index(target) + 1, dict(at=2.52, clientId="3", kind="client-puback", id=17))
        report = check_status(**data)
        self.assertEqual(report["changedQosByTopic"], {"RobotStaticStatus": 1})
        self.assertEqual(report["simulatorPublish"]["qos0ByTopic"], {"RobotStaticStatus": 1, "RobotDynamicStatus": 1})
        self.assertEqual(report["simulatorPublish"]["confirmedByTopic"], {"GameStatus": 20})
        self.assertEqual(report["confirmedByTopic"]["RobotStaticStatus"], 1)
        for invalid in ("wrong bytes", "wrong robot", "missing source", "unknown topic", "second publisher",
                        "missing simulator ack", "retain", "dup", "id", "qos"):
            broken = deepcopy(data)
            packets = broken["packets"]
            static = [p for p in packets if p.get("topic") == "RobotStaticStatus"]
            if invalid == "wrong bytes":
                static[0]["hex"] = "2004"
            elif invalid == "wrong robot":
                for row in static:
                    row["hex"] = "20672803"
            elif invalid == "missing source":
                packets.remove(static[0])
            elif invalid == "unknown topic":
                for row in static:
                    row["topic"] = "NotSubscribed"
            elif invalid == "second publisher":
                static[0]["clientId"] = "sim2"
            elif invalid == "missing simulator ack":
                packets.remove(next(p for p in packets if p["kind"] == "broker-puback" and p["at"] >= 2))
            else:
                static[0][invalid] = 2
            with self.subTest(invalid=invalid), self.assertRaises(AssertionError):
                check_status(**broken)

    def test_wrong_client_stale_read_clock_and_video_state(self):
        for path, value in (
            (("packets", 0, "cleanSession"), False),
            (("packets", 1, "cleanSession"), False),
            (("receipt", "productPid"), 43),
            (("samples", 1, "view", "labelQuery", "hwnd"), 6),
            (("samples", 1, "view", "labelQuery", "totalQueries"), 1),
            (("samples", 2, "view", "identityValue"), "ID 103 · 步兵"),
            (("samples", 2, "view", "gameValue"), "五秒倒计时"),
            (("samples", 3, "view", "gameSummary"), "局号 1 / 3  ·  比分 红 0 : 蓝 0\n剩余 178 秒  ·  已过 2 秒  ·  暂停 否"),
            (("samples", 3, "game", "red_score"), 2),
            (("samples", 2, "expectedHex"), wire(1)),
            (("samples", 2, "video", "paused"), True),
            (("samples", 1, "video", "is_streaming"), False),
            (("samples", 0, "sent"), 1),
            (("samples", 2, "sent"), 60),
            (("samples", 2, "sent"), 179),
            (("samples", 3, "at"), 5.01),
            (("samples", 4, "requestedAt"), 4.94),
            (("sent",), 241)):
            with self.subTest(path=path), self.assertRaises(AssertionError):
                data = scenario()
                ref = data
                for key in path[:-1]:
                    ref = ref[key]
                ref[path[-1]] = value
                check_status(**data)

    def test_status_failure_preserves_video_results_and_still_fails(self):
        report = dict(sentFrames=60, sendOver100ms=0, statusError="Wrong window",
                      displayWhileReceiving=dict(intervals=56, elapsedNs=1_000_000_000, over100ms=0))
        with self.assertRaisesRegex(AssertionError, "Wrong window"):
            check_pacing(report)
        self.assertEqual(report["failedChecks"], ["status"])
        self.assertEqual(report["displayAverageFps"], 56)
        report["displayWhileReceiving"]["intervals"] = 54
        with self.assertRaisesRegex(AssertionError, "below 55"):
            check_pacing(report)
        self.assertEqual(report["failedChecks"], ["status", "displayRate"])

    def test_acknowledgement_does_not_mask_a_client_rejection(self):
        data = scenario()
        data["records"] = [dict(event="session.diagnostic", detail="Rejected message"),
                           dict(event="session.diagnostic", detail="")]
        status = check_status(**data)
        self.assertEqual(status["clientDiagnostics"], 1)
        self.assertEqual(status["confirmedByTopic"], {"GameStatus": 20})
        report = dict(sentFrames=60, sendOver100ms=0, statusTraffic=status,
                      displayWhileReceiving=dict(intervals=56, elapsedNs=1_000_000_000, over100ms=0))
        with self.assertRaisesRegex(AssertionError, "Rejected message"):
            check_pacing(report)
        self.assertEqual(report["failedChecks"], ["clientDiagnostic"])

    def test_clock_drift_keeps_measurements_and_compares_before_rounding(self):
        data = scenario()
        # Move both hops and the receipt for the final tick in the interval.
        # Keep every gap under one second and preserve the observed bytes.
        for row in data["packets"]:
            if row["at"] >= 4:
                row["at"] += .4000001
        for row in data["samples"]:
            if row["requestedAt"] >= 4:
                row["at"] += .4000001
                row["requestedAt"] += .4000001
        data["end"] += .4000001
        status = check_status(**data)
        self.assertFalse(status["clockWithinLimit"])
        self.assertEqual(status["maxClockErrorMs"], 400)
        self.assertEqual(status["maxClockErrorSecond"], 4)
        report = dict(sentFrames=60, sendOver100ms=0, statusTraffic=status,
                      displayWhileReceiving=dict(intervals=56, elapsedNs=1_000_000_000, over100ms=0))
        with self.assertRaisesRegex(AssertionError, "drifted"):
            check_pacing(report)
        self.assertEqual(report["failedChecks"], ["status"])
        self.assertEqual(report["statusTraffic"]["confirmedByTopic"], {"GameStatus": 20})

    def test_gaps_matching_and_zero_business_publish(self):
        data = scenario()
        for missing in ("client-puback", "client-publish", "broker-publish"):
            broken = deepcopy(data)
            rows = broken["packets"]
            rows[:] = [r for r in rows if not (r["kind"] == missing and 2 <= r["at"] < 3)]
            with self.subTest(missing=missing), self.assertRaises(AssertionError):
                check_status(**broken)
        for extra in (dict(at=2, clientId="3", kind="client-publish", topic="CustomControl"),
                      dict(at=2, clientId="3", kind="connect"),
                      dict(at=2, clientId="3", kind="client-puback", id=90)):
            with self.subTest(extra=extra), self.assertRaises(AssertionError):
                check_status(**dict(data, packets=data["packets"] + [extra]))
        for change in (dict(qos=0), dict(retain=True), dict(dup=True), dict(id=0), dict(hex=wire(5))):
            broken = deepcopy(data)
            delivery = next(r for r in broken["packets"] if r["kind"] == "broker-publish" and r["at"] >= 2)
            delivery.update(change)
            with self.subTest(change=change), self.assertRaises(AssertionError):
                check_status(**broken)

    def test_both_endpoints_agree_on_wrong_or_missing_clock_fields(self):
        for invalid in (wire(2).replace("1800", ""), wire(2).replace("2801", "2802"),
                        wire(2).replace("4000", "4001"), wire(2).replace("48ff01", "4800"), wire(4)):
            broken = scenario()
            for pkt in broken["packets"]:
                if pkt.get("hex") == wire(2):
                    pkt["hex"] = invalid
            with self.subTest(invalid=invalid), self.assertRaises(AssertionError):
                check_status(**broken)


if __name__ == "__main__":
    unittest.main()
