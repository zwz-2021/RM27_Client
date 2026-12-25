"""AT-029/062/063/065/066. Independent MQTT callback orders for the infantry pair."""

import unittest
from types import SimpleNamespace

from amqtt.mqtt.connect import ConnectPacket, ConnectPayload, ConnectVariableHeader
from amqtt.mqtt.puback import PubackPacket
from amqtt.mqtt.publish import PublishPacket
from amqtt.session import Session

from live_delivery import DeliveryTrace, check_deliveries


TOPIC = "RobotPerformanceSelectionSync"
CLOCK = "GameStatus"


def publish(number, topic=TOPIC, qos=1):
    return dict(kind="broker-publish", topic=topic, qos=qos, id=number)


def ack(number):
    return dict(kind="client-puback", id=number)


def session(*packets, client="3", connection=1):
    events = [dict(kind="connect", cleanSession=True), *packets, dict(kind="closed")]
    return [dict(clientId=client, connection=connection, **event) for event in events]


def window(start, end, client="3", connection=1, action="stop"):
    return dict(clientId=client, connection=connection, action=action, start=start, end=end)


def check(rows, *windows):
    result = {}
    timed = [{"at": float(i), **row} for i, row in enumerate(rows)]
    check_deliveries(timed, list(windows), TOPIC, result)
    return result


class DeliveryTraceTest(unittest.IsolatedAsyncioTestCase):
    async def test_same_client_id_and_late_session_callbacks(self):
        trace = DeliveryTrace(SimpleNamespace(config={}))
        old, new = Session(), Session()
        for client in (old, new):
            client.client_id = "3"
            request = ConnectPacket(variable_header=ConnectVariableHeader(),
                                    payload=ConnectPayload(client_id="3"))
            request.clean_session_flag = True
            await trace.on_mqtt_packet_received(packet=request)
            await trace.on_broker_client_connected(client_id="3", client_session=client)
            packet = PublishPacket.build(TOPIC, b"", packet_id=7, dup_flag=False, qos=1, retain=False)
            await trace.on_mqtt_packet_sent(packet=packet, session=client)
        # Deliver callbacks from the old session after the replacement has closed.
        for client in (new, old):
            await trace.on_mqtt_packet_received(packet=PubackPacket.build(7), session=client)
            await trace.on_broker_client_disconnected(client_id="3", client_session=client)
        self.assertEqual([r["connection"] for r in trace.packets], [1, 1, 2, 2, 2, 2, 1, 1])
        self.assertEqual([r["id"] for r in trace.packets if r["kind"] == "broker-publish"], [7, 7])


class LiveDeliveryTest(unittest.TestCase):
    def test_concurrent_ids_equal_timestamps_and_reuse_after_ack(self):
        rows = session(publish(1), publish(65535, CLOCK), ack(65535), ack(1),
                       publish(1), dict(ack(1), at=5.0), publish(None, CLOCK, 0))
        result = check(rows, window(8, 9))
        self.assertEqual(result["confirmed"], {"3": 2})
        self.assertEqual(result["acknowledgements"]["inFlight"], [])
        self.assertEqual([(p["index"], p["ackIndex"]) for p in result["acknowledgements"]["matched"]],
                         [(1, 4), (5, 6)])

    def test_same_id_on_two_seats(self):
        red = session(publish(7), ack(7))
        blue = session(publish(7), ack(7), client="103")
        rows = [red[0], blue[0], red[1], blue[1], blue[2], red[2], red[3], blue[3]]
        windows = [window(6, 7), window(7, 8, "103")]
        result = check(rows, *windows)
        self.assertEqual(result["confirmed"], {"3": 1, "103": 1})
        self.assertEqual(len(result["acknowledgements"]["connections"]), 2)
        rows[4]["clientId"] = "3"
        with self.assertRaises(AssertionError):
            check(rows, *windows)

    def test_late_ack_cannot_confirm_a_reused_id_after_reconnect(self):
        first = session(publish(1), ack(1), publish(2, CLOCK))
        second = session(publish(2), ack(2), connection=2)
        windows = [window(3, 5, action="disconnect"), window(8, 9, connection=2)]
        result = check(first + second, *windows)
        self.assertEqual(result["confirmed"], {"3": 2})
        pending, = result["acknowledgements"]["inFlight"]
        self.assertEqual((pending["clientId"], pending["connection"], pending["topic"], pending["id"]),
                         ("3", 1, CLOCK, 2))
        # Same client, same packet number, different session object.
        second[2]["connection"] = 1
        with self.assertRaises(AssertionError):
            check(first + second, *windows)
        # Conversely, the replacement cannot acknowledge an old selection.
        first[3]["topic"] = TOPIC
        with self.assertRaises(AssertionError):
            check(first + session(ack(2), connection=2), windows[0], window(7, 8, connection=2))

    def test_only_unrelated_packets_in_the_shutdown_window_may_be_unconfirmed(self):
        rows = session(publish(1), ack(1), publish(2, CLOCK), dict(kind="disconnect"))
        result = check(rows, window(3, 6))
        self.assertEqual(len(result["acknowledgements"]["inFlight"]), 1)
        for start, end in [(4, 6), (2, 3)]:
            with self.subTest(start=start, end=end), self.assertRaises(AssertionError):
                check(rows, window(start, end))
        with self.assertRaises(AssertionError):
            check(rows[:-1], window(3, 5))
        with self.assertRaises(AssertionError):
            check(rows[:4] + [dict(rows[4], at=float("inf")), rows[5]], window(3, 6))
        rows[3], rows[4] = rows[4], rows[3]
        with self.assertRaises(AssertionError):
            check(rows, window(3, 6))

    def test_even_a_paired_delivery_cannot_start_after_close(self):
        rows = session(publish(1), ack(1), publish(2), ack(2))
        rows.insert(3, rows.pop())
        with self.assertRaises(AssertionError):
            check(rows, window(3, 6))

    def test_stop_indices_do_not_override_the_observed_times(self):
        rows = session(publish(1), ack(1), publish(2, CLOCK))
        stop = dict(window(3, 5), requestedAt=2.5, stoppedAt=3.5, observedAt=4.5)
        self.assertEqual(len(check(rows, stop)["acknowledgements"]["inFlight"]), 1)
        for field, value in [("requestedAt", 3.1), ("stoppedAt", 2.9)]:
            with self.subTest(field=field), self.assertRaises(AssertionError):
                check(rows, {**stop, field: value})

    def test_unrelated_gap_before_a_later_confirmed_publish_is_not_in_flight(self):
        rows = session(publish(1), ack(1), publish(2, CLOCK), publish(3, CLOCK), ack(3))
        with self.assertRaises(AssertionError):
            check(rows, window(3, 7))

    def test_stop_callback_after_disconnect_needs_one_unconsumed_source(self):
        source = dict(kind="client-publish", clientId="rm27_simulator_fixture", connection=1,
                      topic=CLOCK, qos=0, retain=False, hex="0801")
        clock = dict(publish(2, CLOCK), retain=False, hex="0801")
        rows = session(publish(1), ack(1), clock, ack(2), dict(kind="disconnect"), dict(clock, id=3))
        # The same clock was already forwarded and acknowledged during this stop.
        rows.insert(3, source)
        prefix, (cut, late, closed) = rows[:6], rows[6:]

        def replay(*tail, **overrides):
            events = prefix + list(tail)
            stop = dict(window(3, len(events)), requestedAt=2.5, stoppedAt=11.0, observedAt=12.0)
            return check(events, {**stop, **overrides})

        for qos in (0, 1):
            result = replay(dict(source, qos=qos), cut, late, closed)
            self.assertEqual(result["confirmed"], {"3": 1})
            evidence = result["acknowledgements"]
            self.assertEqual(evidence["inFlight"], [])
            item, = evidence["afterDisconnect"]
            fields = ("sourceIndex", "index", "id", "topic", "boundary", "closed")
            self.assertEqual(tuple(item[k] for k in fields), (6, 8, 3, CLOCK, 7, 9))

        for tail in [
            [cut, late, closed], [source, source, cut, late, closed],
            [dict(source, hex="0802"), cut, late, closed], [cut, source, late, closed],
            [dict(source, retain=True), cut, late, closed], [source, cut, dict(late, retain=True), closed],
            [dict(source, topic=TOPIC), cut, dict(late, topic=TOPIC), closed],
            [source, cut, closed, late], [source, cut, late, dict(ack(3), clientId="3", connection=1), closed],
        ]:
            with self.subTest(tail=tail), self.assertRaises(AssertionError):
                replay(*tail)
        for change in [dict(action="disconnect"), dict(requestedAt=6.5), dict(stoppedAt=7.5)]:
            with self.subTest(change=change), self.assertRaises(AssertionError):
                replay(source, cut, late, closed, **change)

    def test_target_always_needs_a_unique_subsequent_qos1_ack(self):
        for packets in [
            [publish(1)], [publish(None, qos=0)], [publish(1), ack(2)],
            [ack(1), publish(1)], [publish(1), ack(1), ack(1)],
            [publish(1), publish(1, CLOCK), ack(1), ack(1)],
            [publish(1), dict(ack(1), at=0.5)], [dict(publish(1), at=-1.0), ack(1)],
        ]:
            with self.subTest(packets=packets), self.assertRaises(AssertionError):
                check(session(*packets), window(1, len(packets) + 2))

    def test_stray_ack_from_simulator_is_not_a_seat_receipt(self):
        rows = session(publish(1), ack(1))
        rows.append(dict(ack(1), clientId="rm27_simulator_fixture", connection=1))
        with self.assertRaises(AssertionError):
            check(rows, window(3, 4))

    def test_invalid_or_missing_attribution_is_not_a_match(self):
        for field, values in [("id", (0, -1, 65536, None, True, 1.0)), ("connection", (0, None, True))]:
            for value in values:
                rows = session(publish(1), ack(1))
                rows[1][field] = rows[2][field] = value
                with self.subTest(field=field, value=value), self.assertRaises(AssertionError):
                    check(rows, window(3, 4))
        for index, field in [(1, "id"), (1, "connection"), (2, "connection"), (1, "clientId")]:
            rows = session(publish(1), ack(1))
            del rows[index][field]
            with self.subTest(index=index, field=field), self.assertRaises(AssertionError):
                check(rows, window(3, 4))


if __name__ == "__main__":
    unittest.main()
