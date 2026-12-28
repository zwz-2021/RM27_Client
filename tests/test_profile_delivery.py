"""AT-066. Profile broker callbacks around two stops, a close and a broker shutdown."""
import unittest

from check_mqtt_receive import INFANTRY_PERIODIC_TOPICS, INFANTRY_TOPICS
from check_receiver_profile import check_profile as check_sessions


# 专项样本保留同号重连、主动停止、关窗和 Broker 断开的边界，日常切换只需一次重选。
SESSIONS = (("3", 1, "stopButton"), ("3", 2, "disconnectAndReselect"),
            ("103", 1, "closeWindow"), ("103", 2, "stopBroker"))


def check_profile(packets, stops, result):
    return check_sessions(packets, stops, result, SESSIONS)


def example():
    packets, stops = [], []
    for index, (client, number, operation) in enumerate(SESSIONS):
        base = 100 * index
        seat = dict(clientId=client, connection=number)
        topics = sorted(INFANTRY_TOPICS)
        periodic = INFANTRY_PERIODIC_TOPICS
        packets.extend([dict(seat, kind="connect", at=base, connectedAt=base + 0.1, cleanSession=True),
                        dict(seat, kind="subscribe", at=base + 1, id=1, topics=[[t, 1] for t in topics]),
                        dict(seat, kind="suback", at=base + 2, id=1, codes=[1] * len(topics))])
        for ident, topic in enumerate(sorted(periodic), 1):
            start = base + 3 * ident
            packets.append(dict(seat, kind="broker-publish", id=ident, at=start, topic=topic,
                                qos=1, retain=False, hex="0800"))
            packets.append(dict(seat, kind="client-puback", id=ident, at=start + 1))
        stops.append(dict(operation=operation, requestedAt=base + 80, observedAt=base + 95))
        if operation != "stopBroker":
            packets.append(dict(seat, kind="disconnect", at=base + 90))
        packets.append(dict(seat, kind="closed", at=base + 92))
    return packets, stops


def extra(at, number=400):
    return dict(kind="broker-publish", at=at, clientId="3", connection=1, id=number,
                topic="GameStatus", hex="0800", qos=1, retain=False)


class ProfileReceiptTest(unittest.TestCase):
    def setUp(self):
        self.packets, self.stops = example()
        self.cut = next(i for i, r in enumerate(self.packets) if r["kind"] == "disconnect")

    def test_reused_identifiers_are_scoped_to_their_own_connections(self):
        result = {}
        counts = check_profile(self.packets, self.stops, result)
        pairs = result["acknowledgements"]["matched"]
        self.assertEqual(sum(c["clientPuback"] for c in counts), len(pairs))
        self.assertEqual([(p["clientId"], p["connection"]) for p in pairs if p["id"] == 1],
                         [("3", 1), ("3", 2), ("103", 1), ("103", 2)])

    def test_stop_tail_never_counts_as_confirmed(self):
        self.packets.insert(self.cut, extra(81))
        result = {}
        counts = check_profile(self.packets, self.stops, result)
        item, = result["acknowledgements"]["inFlight"]
        self.assertEqual((item["index"], item["topic"], item["id"]), (self.cut, "GameStatus", 400))
        self.assertEqual(counts[0]["delivered"], counts[0]["clientPuback"] + 1)

    def test_late_callback_needs_one_matching_injection_before_disconnect(self):
        source = dict(extra(81), kind="fixture")
        late = extra(91)
        cut = self.packets[self.cut]

        def replay(*events):
            result = {}
            check_profile(self.packets[:self.cut] + list(events) + self.packets[self.cut + 1:], self.stops, result)
            return result["acknowledgements"]

        report = replay(source, cut, late)
        record, = report["afterDisconnect"]
        self.assertEqual((record["sourceIndex"], record["index"]), (self.cut, self.cut + 2))
        for events in [(cut, late), (source, source, cut, late), (dict(source, hex=""), cut, late),
                       (dict(source, connection=2), cut, late), (cut, dict(source, at=91), late)]:
            with self.subTest(events=events), self.assertRaises(AssertionError):
                replay(*events)

    def test_missing_wrong_and_repeated_acknowledgements_fail(self):
        ack = self.packets[4]
        for events in [[], [ack, ack], [dict(ack, connection=2)], [dict(ack, clientId="103")],
                       [dict(ack, id=2)], [dict(ack, id=0)], [dict(ack, at=2.5)]]:
            with self.subTest(events=events), self.assertRaises(AssertionError):
                check_profile(self.packets[:4] + events + self.packets[5:], self.stops, {})

    def test_gaps_before_stop_or_before_a_later_confirmation_fail(self):
        ack = dict(self.packets[4], id=401, at=83)
        for tail in [[extra(79)], [extra(81), extra(82, 401), ack], [extra(81), extra(82)]]:
            with self.subTest(tail=tail), self.assertRaises(AssertionError):
                check_profile(self.packets[:self.cut] + tail + self.packets[self.cut:], self.stops, {})

    def test_invalid_boundaries_subscriptions_and_publishes_fail(self):
        for index, fields in [(0, {"cleanSession": False}), (1, {"topics": [["GameStatus", 1]]}),
                              (2, {"codes": [128]}), (3, {"qos": 0}), (3, {"retain": True}),
                              (3, {"kind": "client-publish"}), (self.cut, {"at": 79})]:
            with self.subTest(index=index, fields=fields), self.assertRaises(AssertionError):
                rows = self.packets.copy()
                rows[index] = dict(rows[index], **fields)
                check_profile(rows, self.stops, {})
        with self.assertRaises(AssertionError):
            check_profile(self.packets, self.stops[::-1], {})
        with self.assertRaises(AssertionError):
            check_profile(self.packets[:self.cut + 2] + [extra(93)] + self.packets[self.cut + 2:], self.stops, {})


if __name__ == "__main__":
    unittest.main()
