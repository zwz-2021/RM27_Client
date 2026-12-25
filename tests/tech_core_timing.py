"""Test-only monotonic clocks for the simulator, AMQTT and the two heavy seats."""
from contextlib import contextmanager
from threading import current_thread
from time import monotonic
from unittest.mock import patch

from check_hevc_decode import json_file
from check_mqtt_receive import require
from live_delivery import DeliveryTrace


CORE = "TechCoreMotionStateSync"
TOPICS = (CORE, "RobotStaticStatus", "GlobalLogisticsStatus", "GlobalUnitStatus")


def intervals(events, key):
    """Measure each worker or MQTT connection independently, including unpaired events."""
    previous = {}
    for event in events:
        if event.get(key) is None or (key == "connection" and event["connectedAt"] is None):
            continue
        stream = event["clientId"], event[key]
        old = previous.get(stream)
        if old is not None:
            event["gap"] = event["at"] - old["at"]
            if "returned" in event and "returned" in old:
                event["returnGap"] = event["returned"] - old["returned"]
        previous[stream] = event


def link(inputs, outputs, packets, *, publishing=False):
    """Require one input between outputs AND one output before the next input.

    Equal bytes are common. Do not guess when operations overlap or a packet is
    absent. Keep indices into the topic's calls or the original broker.json.
    """
    order = sorted([(e["at"], True, e) for e in inputs] + [(e["at"], False, e) for e in outputs],
                   key=lambda item: item[0])
    for i, (at, incoming, event) in enumerate(order):
        if incoming:
            continue
        if not i or not order[i - 1][1]:
            event["issue"] = "missing-input"
            continue
        before, _, source = order[i - 1]
        if (before >= at or (i >= 2 and order[i - 2][1])
                or (i + 1 < len(order) and (not order[i + 1][1] or order[i + 1][0] == at))):
            event["issue"] = "ambiguous-order"
            continue
        packet = packets[event["row"]]
        original = source if publishing else packets[source["row"]]
        if packet.get("dup"):
            event["issue"] = "duplicate"
        elif event["connectedAt"] is None or before < event["connectedAt"]:
            event["issue"] = "outside-connection"
        elif not publishing and "issue" in source:
            event["issue"] = "unconfirmed-source"
        elif publishing and (source.get("rc") != 0 or source["clientId"] != packet["clientId"]
                             or source["qos"] != packet["qos"]
                             or (packet["qos"] == 1 and source["mid"] != packet.get("id"))):
            event["issue"] = "publish-mismatch"
        elif original.get("hex") != packet.get("hex") or original.get("hex") is None or packet.get("retain"):
            event["issue"] = "payload-mismatch"
        elif publishing:
            event["call"] = source["index"]
            source["brokerRow"] = event["row"]
        else:
            event["ingress"] = source["row"]
            source["deliveries"][event["clientId"]] = event["row"]


def report(calls, packets, robots):
    seats = tuple(map(str, robots))
    series = {topic: {stage: [] for stage in ("publish", "broker", *seats)} for topic in TOPICS}
    for call in sorted(calls, key=lambda item: item["at"]):
        entries = series[call["topic"]]["publish"]
        entries.append(dict(call, index=len(entries), brokerRow=None))

    connected = {}
    for index, row in enumerate(packets):
        client = row["clientId"]
        connection = row.get("connection")
        if row["kind"] == "connect":
            connected.pop(client, None)
            if connection and row.get("cleanSession") and row.get("connectedAt") is not None:
                connected[client] = (connection, row["connectedAt"])
        if row["kind"] in ("disconnect", "closed") and connected.get(client, (None,))[0] == connection:
            connected.pop(client, None)
        if row.get("topic") not in series:
            continue
        if row["kind"] == "client-publish":
            stage = "broker"
        elif row["kind"] == "broker-publish" and client in seats:
            stage = client
        else:
            continue
        active, started = connected.get(client, (None, None))
        event = dict(row=index, at=row["at"], clientId=client, connection=connection,
                     connectedAt=started if connection == active else None)
        if stage == "broker":
            event["deliveries"] = dict.fromkeys(seats)
        series[row["topic"]][stage].append(event)

    for streams in series.values():
        for name, events in streams.items():
            intervals(events, "worker" if name == "publish" else "connection")
        link(streams["publish"], streams["broker"], packets, publishing=True)
        for seat in seats:
            link(streams["broker"], streams[seat], packets)
    return series


class CoreTiming(DeliveryTrace):
    """Observe only this simulator instance. A publish return is not a receipt."""

    def __init__(self, context):
        super().__init__(context)
        self.calls = []

    def _record(self, row, session, packet):
        if row["kind"] == "client-publish":
            row["id"] = packet.variable_header.packet_id
        if row["kind"] in ("client-publish", "broker-publish") and packet.dup_flag:
            row["dup"] = True
        super()._record(row, session, packet)

    @contextmanager
    def watch(self, publisher):
        client = publisher.client
        publish = client.publish

        def observed(topic, payload=None, *args, **kwargs):
            if topic not in TOPICS:
                return publish(topic, payload, *args, **kwargs)
            qos = args[0] if args else kwargs.get("qos", 0)
            call = dict(topic=topic, worker=current_thread().name, clientId=publisher.client_id,
                        hex=payload.hex(), qos=qos)
            self.calls.append(call)
            call["at"] = monotonic()
            try:
                receipt = publish(topic, payload, *args, **kwargs)
            finally:
                call["returned"] = monotonic()
            call.update(mid=receipt.mid, rc=int(receipt.rc))
            return receipt

        with patch.object(client, "publish", observed):
            yield

    def save(self, folder, robots):
        # The exit stack also runs on a failed cadence assertion.
        self.series = report(self.calls, self.packets, robots)
        json_file(folder / "timing.json", self.series)

    def check(self):
        core = self.series[CORE]
        count = len(core["publish"])
        for name, entries in core.items():
            require(count and len(entries) == count and all("issue" not in row for row in entries),
                    f"Incomplete core timing at {name}, see timing.json")
        for topic, streams in self.series.items():
            for name, events in streams.items():
                require(any("gap" in row and "issue" not in row for row in events),
                        f"No measured interval for {topic} at {name}, see timing.json")
        return {topic: {name: len(events) for name, events in streams.items()}
                for topic, streams in self.series.items()}
