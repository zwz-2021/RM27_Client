"""AT-048/062/063/065/066. Subscription boundaries for the live rune fixture."""
import unittest

from check_rune_live import check_rune_deliveries


TOPIC = "RuneStatusSync"
# §2.2.27. Inactive with explicit zeros, then four arms and 7.25 rings.
IDLE = "080110001d00000000"
PROGRESS = "080210041d0000e840"


def source(wire):
    return dict(kind="client-publish", clientId="rm27_simulator_fixture", connection=1,
                topic=TOPIC, hex=wire, qos=0, retain=False)


def seat(kind, client="3", connection=1, **fields):
    return dict(kind=kind, clientId=client, connection=connection, **fields)


def subscribe(client="3", connection=1):
    return [seat("connect", client, connection, cleanSession=True),
            seat("subscribe", client, connection, id=7, topics=[(TOPIC, 1)]),
            seat("suback", client, connection, id=7, codes=[1])]


def delivery(wire, client="3", connection=1, number=1):
    return [seat("broker-publish", client, connection, id=number, topic=TOPIC, qos=1, retain=False, hex=wire),
            seat("client-puback", client, connection, id=number)]


def check(rows):
    # Each interruption starts at its explicit disconnect or close callback.
    timed = [dict(row, at=float(i)) for i, row in enumerate(rows)]
    windows = []
    disconnected = {}
    for i, row in enumerate(rows):
        key = row["clientId"], row["connection"]
        if row["kind"] == "disconnect":
            disconnected[key] = i
        if row["kind"] == "closed":
            start = disconnected.get(key, i)
            windows.append(dict(clientId=row["clientId"], connection=row["connection"],
                                action="stop" if start < i else "disconnect", start=start, end=i + 1))
    result = {"interruptions": windows}
    check_rune_deliveries(timed, result)
    return result


class RuneDeliveryTest(unittest.TestCase):
    def test_reconnect_reuses_numbers_without_replaying_offline_samples(self):
        rows = [source(IDLE), *subscribe(), source(IDLE), *delivery(IDLE), seat("closed"),
                source(PROGRESS), *subscribe(connection=2),
                source(IDLE), *delivery(IDLE, connection=2),
                source(IDLE), *delivery(IDLE, connection=2, number=2),
                seat("disconnect", connection=2), source(PROGRESS), seat("closed", connection=2),
                source(PROGRESS)]
        result = check(rows)
        self.assertEqual(result["confirmed"], {"3": 3})
        self.assertEqual(result["delivered"], {"3": 3})
        self.assertEqual(len(result["runeConnections"]), 2)
        matched = result["acknowledgements"]["matched"]
        self.assertEqual({m["index"]: m["sourceIndex"] for m in matched}, {5: 4, 13: 12, 16: 15})
        for i in (10, 11, 12):
            with self.subTest(index=i), self.assertRaises(AssertionError):
                check(rows[:i] + delivery(PROGRESS, connection=2, number=6) + rows[i:])
        for i in (5, 6):
            with self.subTest(index=i), self.assertRaises(AssertionError):
                check(rows[:i] + [dict(rows[i], connection=2)] + rows[i + 1:])

    def test_two_seats_join_at_different_times(self):
        rows = [*subscribe(), source(IDLE), *delivery(IDLE), *subscribe("103"),
                source(PROGRESS), *delivery(PROGRESS, "103"), *delivery(PROGRESS, number=2),
                seat("closed"), seat("closed", "103")]
        result = check(rows)
        self.assertEqual(result["delivered"], {"3": 2, "103": 1})
        self.assertEqual(result["confirmed"], result["delivered"])
        matched = result["acknowledgements"]["matched"]
        self.assertEqual({m["index"]: m["sourceIndex"] for m in matched}, {4: 3, 10: 9, 12: 9})
        with self.assertRaises(AssertionError):
            check(rows[:9] + delivery(IDLE, "103", number=9) + rows[9:])
        with self.assertRaises(AssertionError):
            check(rows[:10] + rows[12:])  # Blue loses a report and its ACK together.

    def test_only_a_successful_matching_rune_subscription_opens_the_interval(self):
        connect, request, accepted = subscribe()
        result = check([connect, request, source(IDLE), accepted, source(PROGRESS),
                        *delivery(PROGRESS), seat("closed")])
        self.assertEqual(result["confirmed"], {"3": 1})
        cases = {
            "missing SUBACK": [request],
            "missing SUBSCRIBE": [accepted],
            "reversed": [accepted, request],
            "repeated SUBSCRIBE": [request, request, accepted],
            "repeated SUBACK": [request, accepted, accepted],
            "unmatched id": [request, dict(accepted, id=8)],
            "missing ids": [seat("subscribe", topics=[(TOPIC, 1)]), seat("suback", codes=[1])],
            "zero id": [dict(request, id=0), dict(accepted, id=0)],
            "overflow id": [dict(request, id=65536), dict(accepted, id=65536)],
            "rejected": [request, dict(accepted, codes=[128])],
            "downgraded": [request, dict(accepted, codes=[0])],
            "boolean grant": [request, dict(accepted, codes=[True])],
            "boolean request": [dict(request, topics=[(TOPIC, True)]), accepted],
            "boolean ack id": [dict(request, id=1), dict(accepted, id=True)],
            "wrong topic": [dict(request, topics=[("GameStatus", 1)]), accepted],
            "wrong QoS": [dict(request, topics=[(TOPIC, 0)]), accepted],
        }
        for case, events in cases.items():
            with self.subTest(subscription=case), self.assertRaises(AssertionError):
                check([connect, *events, source(IDLE), *delivery(IDLE), seat("closed")])
        with self.assertRaises(AssertionError):
            check([connect, request, source(IDLE), *delivery(IDLE), accepted,
                   source(PROGRESS), *delivery(PROGRESS, number=2), seat("closed")])

    def test_exact_order_bytes_and_receipts(self):
        sent = source(IDLE)
        down, ack = delivery(IDLE)
        cases = {
            "empty connection": [],
            "missing delivery": [sent],
            "no source": [down, ack],
            "missing PUBACK": [sent, down],
            "delivery before source": [down, sent, ack],
            "extra delivery": [sent, down, ack, *delivery(IDLE, number=2)],
            "both after second source": [sent, sent, down, ack, *delivery(IDLE, number=2)],
            "reverse order": [sent, source(PROGRESS), *delivery(PROGRESS), *delivery(IDLE, number=2)],
            "wrong bytes": [sent, dict(down, hex=PROGRESS), ack],
            "retained delivery": [sent, dict(down, retain=True), ack],
            "retained source": [dict(sent, retain=True), down, ack],
            "source QoS": [dict(sent, qos=1), down, ack],
            "boolean QoS": [dict(sent, qos=False), down, ack],
            "boolean source connection": [dict(sent, connection=True), down, ack],
            "missing retention flag": [dict(sent, retain=None), down, ack],
            "source connection": [dict(sent, connection=2), down, ack],
        }
        for case, events in cases.items():
            with self.subTest(case=case), self.assertRaises(AssertionError):
                check([*subscribe(), *events, seat("closed")])


if __name__ == "__main__":
    unittest.main()
