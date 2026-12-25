"""AT-066: independent clock and attribution examples for the heavy-seat trace."""
from copy import deepcopy
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

from tech_core_timing import CORE, TOPICS, CoreTiming, report


SENDER = "rm27_simulator_test"
SEATS = (1, 101)


def opening(client, at=0.0, connection=1):
    return dict(kind="connect", clientId=client, connection=connection, cleanSession=True, at=at,
                connectedAt=at + .01)


def sample(topic=CORE):
    calls, packets = [], [opening(client) for client in (SENDER, "1", "101")]
    for i in range(1, 4):
        # All bytes deliberately repeat. Only QoS 1 has a packet id on ingress.
        qos = int(topic != CORE)
        fields = dict(topic=topic, clientId=SENDER, hex="0801", qos=qos)
        calls.append(dict(fields, at=float(i), returned=i + .02, worker="periodic", mid=i, rc=0))
        packets.append(dict(fields, at=i + .04, kind="client-publish", connection=1,
                            id=i if qos else None, retain=False))
        for client in ("1", "101"):
            packets.append(dict(fields, at=i + .05, kind="broker-publish", connection=1, clientId=client,
                                qos=1, id=i + 10, retain=False))
    return calls, packets


class CoreTimingTest(unittest.TestCase):
    def test_repeating_bytes_use_order_and_each_clock_is_independent(self):
        calls, packets = sample()
        calls[1]["returned"] += .31
        for i in (6, 7, 8):
            packets[i]["at"] += .31
        packets[8]["at"] += .2
        original = deepcopy((calls, packets))
        series = report(calls, packets, SEATS)[CORE]
        self.assertEqual(original, (calls, packets))
        self.assertEqual([x["call"] for x in series["broker"]], [0, 1, 2])
        self.assertEqual([x["ingress"] for x in series["101"]], [3, 6, 9])
        self.assertEqual(series["publish"][1]["brokerRow"], 6)
        self.assertEqual(series["broker"][1]["deliveries"], {"1": 7, "101": 8})
        self.assertAlmostEqual(series["publish"][1]["returnGap"], 1.31)
        for stage, gap in (("publish", 1), ("broker", 1.31), ("1", 1.31), ("101", 1.51)):
            self.assertAlmostEqual(series[stage][1]["gap"], gap)
            self.assertAlmostEqual(series[stage][2]["gap"], 2 - gap)

    def test_new_connection_or_worker_never_inherits_previous_time(self):
        calls, packets = sample()
        calls[1]["worker"] = "edit"
        packets[8]["connection"] = packets[11]["connection"] = 2
        packets.insert(6, opening("101", at=1.5, connection=2))
        series = report(calls, packets, SEATS)[CORE]
        self.assertNotIn("gap", series["publish"][1])
        self.assertEqual(series["publish"][2]["gap"], 2)
        self.assertNotIn("gap", series["101"][1])
        self.assertAlmostEqual(series["101"][2]["gap"], 1)
        packets[9]["connection"] = 1  # late callback on the replaced session
        late = report(calls, packets, SEATS)[CORE]["101"][1]
        self.assertEqual(late["issue"], "outside-connection")
        self.assertNotIn("gap", late)

    def test_no_guess_between_equal_messages(self):
        calls, packets = sample()
        self.assertEqual(report(calls[1:], packets, SEATS)[CORE]["broker"][0]["issue"], "missing-input")
        calls.insert(1, dict(calls[0], at=1.01))
        series = report(calls, packets, SEATS)[CORE]
        self.assertEqual(series["broker"][0]["issue"], "ambiguous-order")
        self.assertEqual(series["1"][0]["issue"], "unconfirmed-source")
        self.assertIsNone(series["publish"][0]["brokerRow"])
        self.assertIsNone(series["broker"][0]["deliveries"]["1"])
        calls, packets = sample()
        packets.insert(6, dict(packets[4], at=1.08))
        deliveries = report(calls, packets, SEATS)[CORE]["1"]
        self.assertTrue(all("ingress" not in item for item in deliveries[:2]))
        self.assertEqual(deliveries[2]["ingress"], 7)

    def test_mismatched_receipt_packet_or_publisher_stays_unpaired(self):
        for index, key, bad in ((0, "rc", 4), (1, "id", 22), (1, "clientId", "other"),
                                (1, "retain", True), (1, "hex", ""), (1, "dup", True),
                                (2, "hex", "ff"), (2, "connection", None), (2, "dup", True)):
            with self.subTest(index=index, key=key):
                calls, packets = sample("RobotStaticStatus")
                (calls[0], packets[3], packets[4])[index][key] = bad
                stream = report(calls, packets, SEATS)["RobotStaticStatus"]
                self.assertIn("issue", stream["1"][0])
                self.assertNotIn("ingress", stream["1"][0])
                self.assertIsNone(stream["broker"][0]["deliveries"]["1"])

    def test_silent_seat_keeps_the_other_clocks_and_fails_complete_check(self):
        trace = CoreTiming(SimpleNamespace(config={}))
        trace.series = {topic: report(*sample(topic), SEATS)[topic] for topic in TOPICS}
        self.assertEqual(trace.check()[CORE]["101"], 3)
        calls, packets = sample()
        del packets[-1]
        trace.series[CORE] = report(calls, packets, SEATS)[CORE]
        self.assertIsNone(trace.series[CORE]["broker"][-1]["deliveries"]["101"])
        self.assertEqual(trace.series[CORE]["broker"][-1]["deliveries"]["1"], 10)
        with self.assertRaisesRegex(AssertionError, "Incomplete core timing"):
            trace.check()

    def test_observer_preserves_return_exception_and_other_topics(self):
        receipt = SimpleNamespace(mid=71, rc=0)
        publish = Mock(side_effect=[receipt, receipt, RuntimeError("offline")])
        sender = SimpleNamespace(client=SimpleNamespace(publish=publish), client_id=SENDER)
        trace = CoreTiming(SimpleNamespace(config={}))
        with self.assertRaisesRegex(RuntimeError, "offline"), trace.watch(sender):
            self.assertIs(sender.client.publish("GameStatus", b"ignored", qos=1), receipt)
            self.assertIs(sender.client.publish(CORE, b"", qos=0), receipt)
            publish.assert_called_with(CORE, b"", qos=0)
            sender.client.publish(CORE, b"bad", 0)
        self.assertIs(sender.client.publish, publish)
        self.assertEqual(len(trace.calls), 2)
        self.assertEqual(trace.calls[0]["mid"], 71)
        self.assertNotIn("rc", trace.calls[-1])
        self.assertGreaterEqual(trace.calls[-1]["returned"], trace.calls[-1]["at"])


if __name__ == "__main__":
    unittest.main()
