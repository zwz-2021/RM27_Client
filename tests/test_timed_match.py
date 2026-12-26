"""Independent positive int32 / uint32 samples for the real-time match check."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

import check_mqtt_receive as mqtt

from check_mqtt_receive import INFANTRY_TOPICS
from check_timed_match import check_clock, check_packets, check_wire


def varint(value):
    # Every sample below fits in at most two bytes.
    return bytes([value]) if value < 128 else bytes([128 | (value & 127), value >> 7])


def deliveries():
    # Protocol §2.2.3. The fixtures do not use the publisher, the stage model or its timers.
    samples = ["0801100318002000280030ac023800400048ff0150ff01"]
    for stage, length in ((1, 180), (2, 15), (3, 5), (4, 420)):
        for elapsed in range(length):
            samples.append(f"080110031800200028{stage:02x}30{varint(length - elapsed).hex()}"
                           f"38{varint(elapsed).hex()}400048ff0150ff01")
    samples += ["0801100318002001280530003800400048025002",
                "0802100318002001280130b4013800400048ff0150ff01",
                "0802100318002001280130b3013801400048ff0150ff01",
                "0802100318002001280130b2013802400048ff0150ff01"]
    return [{"at": second + offset / 5, "hex": wire}
            for second, wire in enumerate(samples) for offset in range(5)]


class TimedMatchTest(unittest.TestCase):
    def test_real_seconds_with_repeated_samples_and_publish_jitter(self):
        rows = deliveries()
        for i in range(0, len(rows), 10):
            rows[i]["at"] += .19
        result = check_clock(rows)
        self.assertEqual(result["timedSeconds"], 620)
        self.assertEqual(result["received"], 3125)
        self.assertEqual(result["stageSeconds"][4], 420)
        self.assertEqual(result["firstReceiptMaxErrorMs"], 190)
        self.assertEqual(result["nextPreparationSeconds"], 3)

    def test_missing_seconds_reversals_and_bad_clocks(self):
        rows = deliveries()
        cases = [rows[:-5], rows[:250] + rows[255:], rows[5:], rows[:1000] + rows[1005:],
                 rows[:1400] + [rows[1397]] + rows[1400:],
                 [dict(row, at=row["at"] / 2) for row in rows],
                 [dict(row, at=row["at"] + (.45 if i >= 1200 else 0)) for i, row in enumerate(rows)]]
        for i, altered in enumerate(cases):
            with self.subTest(case=i), self.assertRaises(AssertionError):
                check_clock(altered)
        for at in (float("nan"), float("inf")):
            with self.subTest(at=at), self.assertRaises(AssertionError):
                check_clock([dict(rows[0], at=at), *rows[1:]])

    def test_only_the_verified_connection_and_acknowledged_match_count(self):
        def event(kind, at, **fields):
            return dict(kind=kind, at=at, clientId="3", connection=1, **fields)

        rows = [event("connect", -1, connectedAt=-.9, cleanSession=True),
                event("subscribe", -.8, id=1, topics=[(name, 1) for name in INFANTRY_TOPICS]),
                event("suback", -.7, id=1, codes=[1] * len(INFANTRY_TOPICS))]
        for number, row in enumerate(deliveries(), 1):
            rows.append(dict(kind="client-publish", clientId="source", connection=1, topic="GameStatus",
                             retain=False, qos=1, at=row["at"] - .001))
            rows.append(event("broker-publish", id=number, qos=1, retain=False, dup=False, topic="GameStatus", **row))
            rows.append(event("client-puback", row["at"] + .01, id=number))
        rows.extend([event("disconnect", 625), event("closed", 625.1)])

        def verify(sample):
            # The matching live suite also checks the seat-specific SUBACKs and the full session report.
            if hasattr(mqtt, "check_connections"):
                with TemporaryDirectory() as directory:
                    return check_wire(sample, Path(directory))
            return check_packets(sample)

        self.assertEqual(verify(rows)["deliveryCounts"], {"acked": 3125})
        # Losing the final in-flight receipt after the last checked second
        # must be visible separately from a lost receipt during the match.
        tail = verify(rows[:-3] + rows[-2:])
        self.assertEqual(tail["deliveryCounts"], {"acked": 3124, "before-disconnect": 1})
        for index, replacement in (
            (4, [dict(rows[4], qos=0)]), (3, [dict(rows[3], retain=True)]),
            (8, []), (8, [dict(rows[8], connection=2)]),
            (8, [dict(rows[8], at=float("nan"))]), (8, [dict(rows[8], at=-1)]),
            (4, [dict(rows[4], dup=True)]), (8, [dict(rows[8], id=1)]),
            (0, [dict(rows[0], cleanSession=False)]),
            (len(rows) - 2, []), (len(rows) - 1, [rows[-1], rows[-1]]),
            (3, [dict(rows[3], clientId="3")]), (len(rows) - 1, []),
        ):
            with self.subTest(index=index, replacement=replacement), self.assertRaises(AssertionError):
                verify([*rows[:index], *replacement, *rows[index + 1:]])

    def test_malformed_sequence_in_an_otherwise_complete_second(self):
        rows = deliveries()
        for index, old, new in (
            (200, "4000", "4001"),        # unexpected pause
            (950, "2802", "2804"),        # skipped phase
            (1007, "30a403", "30a303"),   # early countdown
            (2380, "0801", "0802"),       # early round change
            (3106, "4802", "4801"),       # wrong winner
            (3108, "5002", "5003"),       # wrong tie breaker
            (3111, "2001", "2000"),       # lost series score
            (3116, "48ff0150ff01", "48025002"),  # leaked settlement
            (3121, "4000", ""),           # absent pause flag is not false
        ):
            with self.subTest(index=index):
                wire = rows[index]["hex"]
                self.assertIn(old, wire)
                bad = dict(rows[index], hex=wire.replace(old, new, 1))
                with self.assertRaises(AssertionError):
                    check_clock([*rows[:index], bad, *rows[index + 1:]])


if __name__ == "__main__":
    unittest.main()
