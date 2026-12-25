"""Per-connection MQTT evidence for the live checks."""
from collections import Counter, defaultdict
from math import isfinite
from time import monotonic

from amqtt.mqtt.packet import DISCONNECT

from check_mqtt_receive import RecoveryPacketLog, require


class DeliveryTrace(RecoveryPacketLog):
    """Bind each clean CONNECT to its accepted AMQTT session, including late callbacks."""

    def __init__(self, context):
        super().__init__(context)
        self._sessions = defaultdict(list)

    async def on_broker_client_connected(self, *, client_id, client_session):
        sessions = self._sessions[client_id]
        sessions.append(client_session)
        # CONNECT arrives before AMQTT has a session. Leave ambiguous requests unbound.
        requests = [r for r in self.packets if r["kind"] == "connect" and r["clientId"] == client_id
                    and "connection" not in r]
        if len(requests) == 1:
            requests[0].update(connection=len(sessions), connectedAt=monotonic())

    def _connection(self, session):
        # Session equality uses only the client ID. Keep these few sessions alive
        # for the duration of the check and compare by object identity.
        return next((i for i, known in enumerate(self._sessions[session.client_id], 1) if known is session), None)

    async def on_broker_client_disconnected(self, *, client_id, client_session):
        self.packets.append(dict(kind="closed", at=monotonic(), clientId=client_id,
                                 connection=self._connection(client_session)))

    async def on_mqtt_packet_received(self, *, packet, session=None):
        if packet.fixed_header.packet_type == DISCONNECT:
            self.packets.append(dict(kind="disconnect", at=monotonic(), clientId=session.client_id,
                                     connection=self._connection(session)))
            return
        await super().on_mqtt_packet_received(packet=packet, session=session)

    def _record(self, row, session, packet):
        if row["kind"] != "connect":
            row["connection"] = self._connection(session)
        if row["kind"] == "client-publish" and row["clientId"].startswith("rm27_simulator_"):
            row["hex"] = packet.payload.data.hex()
        if row["kind"] == "broker-publish":
            row.update(id=packet.variable_header.packet_id, qos=packet.qos, retain=bool(packet.retain_flag))
        super()._record(row, session, packet)


def _time(value):
    return type(value) in (int, float) and isfinite(value)


def _closing_source(rows, window, boundary, index, *, allow_fixture):
    # AMQTT can report an outgoing packet between DISCONNECT and the
    # broker's close callback. Only identify a unique pre-DISCONNECT input
    # since the preceding delivery on this seat; repeated bytes alone don't suffice.
    target = rows[index]
    source = None
    for i in range(index - 1, window["start"] - 1, -1):
        row = rows[i]
        if row.get("topic") != target["topic"]:
            continue
        if row["kind"] == "broker-publish" and row["clientId"] == target["clientId"]:
            break
        # The profile check uses direct, session-labelled broker injections.
        fixture = (allow_fixture and row["kind"] == "fixture" and row["clientId"] == target["clientId"]
                   and row.get("connection") == target["connection"] and row.get("qos") == 1)
        if row["kind"] != "client-publish" and not fixture:
            continue
        if (source is not None or i >= boundary or not (fixture or row["clientId"].startswith("rm27_simulator_"))
                or type(row.get("qos")) is not int or row["qos"] not in (0, 1)
                or row.get("retain") is not False or target.get("retain") is not False
                or not isinstance(row.get("hex"), str) or row["hex"] != target.get("hex")
                or not _time(row.get("at")) or not window["requestedAt"] <= row["at"] <= rows[boundary]["at"]):
            return None
        source = i
    return source


def _check_connection(rows, events, window, topic, report):
    client, number = window["clientId"], window["connection"]
    key = client, number
    opened, request = events[0]
    require(request["kind"] == "connect" and request.get("cleanSession") is True
            and sum(r["kind"] == "connect" for _, r in events) == 1
            and sum(r["kind"] == "closed" for _, r in events) == 1
            and sum(r["kind"] == "disconnect" for _, r in events) <= 1,
            f"{key}: missing or repeated connection boundary")
    boundary, last = next((i, r) for i, r in events if r["kind"] in ("disconnect", "closed"))
    closed = next(i for i, r in events if r["kind"] == "closed")
    start, end = window["start"], window["end"]
    require(opened < start <= boundary <= closed < end, f"{key}: unexpected {last['kind']} at {boundary}")
    begin = window.get("requestedAt", request["at"])
    finish = window.get("observedAt", last["at"])
    stopped = window.get("stoppedAt", finish)
    require(all(_time(t) for t in (begin, stopped, finish))
            and request["at"] <= begin <= last["at"] <= finish and begin <= stopped <= finish,
            f"{key}: invalid interruption times")

    counts = defaultdict(Counter)
    report["connections"].append(dict(window, connect=opened, boundary=boundary, kind=last["kind"],
                                      boundaryAt=last["at"], closed=closed, topics=counts))
    pending = {}
    last_confirmed = opened
    for index, row in events:
        kind = row["kind"]
        if kind not in ("broker-publish", "client-puback"):
            continue
        packet = row.get("id")
        if kind == "broker-publish":
            name, qos = row.get("topic"), row.get("qos")
            require(index < closed and row["at"] <= stopped,
                    f"{key}: delivery after shutdown at {index}")
            require(isinstance(name, str) and name and type(qos) is int and qos in (0, 1),
                    f"{key}: invalid topic or QoS at {index}")
            if qos == 0:
                # The isolated broker forwards the tested topic at subscription QoS 1.
                require(index < boundary and name != topic and packet is None, f"{key}: unexpected QoS 0 at {index}")
                counts[name]["qos0"] += 1
                continue
        require(type(packet) is int and 1 <= packet <= 65535, f"{key}: invalid packet ID at {index}")
        if kind == "broker-publish":
            require(packet not in pending, f"{key}: overlapping packet ID {packet} at {index}")
            pending[packet] = index, row
            counts[name]["qos1"] += 1
        else:
            require(packet in pending, f"{key}: unpaired PUBACK {packet} at {index}")
            sent, publication = pending.pop(packet)
            require(sent < boundary, f"{key}: paired delivery after disconnect at {sent}")
            last_confirmed = max(last_confirmed, sent)
            counts[publication["topic"]]["acked"] += 1
            if topic is None or publication["topic"] == topic:
                report["matched"].append(dict(clientId=client, connection=number, id=packet,
                                              index=sent, ackIndex=index))

    for packet, (index, publication) in pending.items():
        item = dict(window, id=packet, topic=publication["topic"], index=index, at=publication["at"],
                    boundary=boundary, deltaMs=round(1000 * (publication["at"] - last["at"]), 3))
        # An earlier hole in an otherwise acknowledged stream is not a shutdown tail.
        tail = (item["topic"] != topic and index > last_confirmed and index >= start and item["at"] >= begin)
        if tail and index < boundary:
            report["inFlight"].append(item)
        elif (tail and window["action"] == "stop" and "requestedAt" in window and "stoppedAt" in window
              and (source := _closing_source(rows, window, boundary, index, allow_fixture=topic is None)) is not None):
            report["afterDisconnect"].append(dict(item, sourceIndex=source, closed=closed))
        else:
            report["unexplained"].append(item)
    if topic is None:
        return sum(stats["acked"] for stats in counts.values())
    return counts.get(topic, {}).get("acked", 0)


def check_deliveries(rows, windows, topic, result):
    """Separate the target's receipts, unrelated stop traffic and unexplained gaps.

    Pass topic=None to record every QoS 1 receipt, with no privileged topic.
    Only a trailing gap within a recorded stop can then remain unconfirmed.
    Indices and half-open intervention windows refer to the original packet log.
    Callback timing cannot establish what the application displayed or processed.
    """
    report = dict(topic=topic, connections=[], matched=[], inFlight=[], afterDisconnect=[], unexplained=[])
    result["acknowledgements"] = report
    groups = defaultdict(list)
    clients = {w["clientId"] for w in windows}
    require(clients and all(isinstance(client, str) and client for client in clients), "missing seat identity")
    confirmed = dict.fromkeys(clients, 0)
    for index, row in enumerate(rows):
        client = row.get("clientId")
        if client not in clients:
            # The fixture only publishes and subscribes. All downlinks and
            # transport receipts in this read-only scenario belong to the seats.
            require(isinstance(client, str) and client.startswith("rm27_simulator_")
                    and row["kind"] not in ("broker-publish", "client-puback"),
                    f"unexpected client at {index}: {client}")
            continue
        number = row.get("connection")
        require(type(number) is int and number > 0 and _time(row.get("at")),
                f"unattributed or untimed {client} packet at {index}")
        events = groups[client, number]
        require(not events or events[-1][1]["at"] <= row["at"], f"{client}/{number}: time reversed at {index}")
        events.append((index, row))

    for window in windows:
        client, number = window["clientId"], window["connection"]
        key = client, number
        require(type(number) is int and key in groups and window["action"] in ("disconnect", "stop")
                and 0 <= window["start"] < window["end"] <= len(rows),
                f"missing connection or invalid interruption: {window}")
        confirmed[client] += _check_connection(rows, groups.pop(key), window, topic, report)
    require(not groups, f"unexpected connections: {list(groups)}")
    require(not report["unexplained"], f"unconfirmed deliveries: {report['unexplained']}")
    result["confirmed"] = confirmed
