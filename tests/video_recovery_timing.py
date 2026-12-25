"""Monotonic observations for the finite blue recovery clip in AT-056."""
from math import isfinite
from struct import unpack_from
from time import monotonic

from google.protobuf.message import DecodeError

from check_hevc_decode import json_file
from check_udp_receive import Window
from simulator.protocol.rm27_base_pb2 import RobotDynamicStatus


class RecoverySender:
    """Observe successful sendto returns. A dependent prefix is not the blue keyframe."""

    def __init__(self, sender, first_blue, timing):
        self.sender = sender
        self.first_blue = first_blue % 65536
        self.timing = timing
        timing.update(firstBlueId=self.first_blue, firstBlueAt=None, lastBlueAt=None)

    def sendto(self, packet, target):
        size = self.sender.sendto(packet, target)
        at = monotonic()
        if size == len(packet):
            frame, fragment = unpack_from("!HH", packet)
            if (frame, fragment) == (self.first_blue, 0):
                self.timing["firstBlueAt"] = at
            if self.timing["firstBlueAt"] is not None:
                self.timing.update(lastBlueId=frame, lastBlueAt=at)
        return size


class RecoveryWindow(Window):
    """Keep every attempt, including misses, using the normal Window.observe deadline."""

    def __init__(self, window, timing):
        super().__init__(window.process, window.evidence)
        self.actions = timing["actions"] = []

    async def action(self, name):
        row = dict(action=name, requestedAt=monotonic(), returnedAt=None)
        self.actions.append(row)
        reply = await super().action(name)
        row["returnedAt"] = monotonic()
        for key in ("healthValue", "videoPreviewStatus", "connectionValue", "udpFrameRateLabel",
                    "videoDecodeRateLabel", "videoPresentationRateLabel"):
            if key in reply:
                row[key] = reply[key]
        return reply


def _time(t):
    return type(t) in (int, float) and isfinite(t)


def health_delivery(rows, requested):
    """First HP 323 after the command started. Never substitute a later periodic sample."""
    if not _time(requested):
        return None
    for index, row in enumerate(rows):
        if (row["kind"] != "broker-publish" or row["clientId"] != "3" or row.get("topic") != "RobotDynamicStatus"
                or not _time(row.get("at")) or row["at"] < requested):
            continue
        try:
            health = RobotDynamicStatus.FromString(bytes.fromhex(row["hex"])).current_health
        except (KeyError, TypeError, ValueError, DecodeError):
            continue
        if health != 323:
            continue
        connection, packet = row.get("connection"), row.get("id")
        result = dict(index=index, at=row["at"], connection=connection, id=packet, ackIndex=None, ackAt=None)
        if (type(connection) is not int or connection < 1 or type(packet) is not int or not 1 <= packet <= 65535
                or type(row.get("qos")) is not int or row["qos"] != 1 or row.get("retain") is not False):
            return result
        # This short single-session check never needs to reuse a packet ID.
        # Leave ambiguous, unbound and post-disconnect callbacks unconfirmed.
        session = [(i, r) for i, r in enumerate(rows) if r["clientId"] == "3"
                   and type(r.get("connection")) is int and r["connection"] == connection]
        opened = [(i, r.get("connectedAt")) for i, r in session if r["kind"] == "connect"]
        end = next((i for i, r in session if r["kind"] in ("disconnect", "closed")), len(rows))
        pair = [(i, r) for i, r in session if r["kind"] in ("broker-publish", "client-puback")
                and r.get("id") == packet]
        if len(opened) == 1 and len(pair) == 2 and pair[0][0] == index:
            start, connected = opened[0]
            i, ack = pair[1]
            if (start < index < i < end and ack["kind"] == "client-puback" and type(ack["id"]) is int
                    and _time(connected) and _time(ack.get("at")) and connected <= row["at"] <= ack["at"]):
                result.update(ackIndex=i, ackAt=ack["at"])
        return result
    return None


def save_recovery(evidence, timing, packets):
    # Registered before shutdown so even a UI timeout retains the broker evidence.
    rows = [row for row in packets if row["clientId"] == "3"]
    json_file(evidence / "broker-client-packets.json", rows)
    timing["delivery"] = health_delivery(rows, timing.get("commandAt"))
    json_file(evidence / "recovery-timing.json", timing)
