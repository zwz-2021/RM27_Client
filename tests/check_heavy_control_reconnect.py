"""AT-012/037/038/062/063. Cut real Qt uplinks at distinct delivery boundaries."""
import argparse
import asyncio
from contextlib import contextmanager
from functools import partial
import sys
from unittest.mock import patch

from amqtt.mqtt.protocol.broker_handler import BrokerProtocolHandler
from amqtt.mqtt.suback import SubackPacket

from check_custom_control_receive import FULL, TOPIC
from check_heavy_control_mqtt import FixtureBroker, control_service, probe
from check_heavy_control_state import GAME, PLAYING
from check_heavy_seat import IDENTITY, check_connection
from check_hevc_decode import json_file
from check_mqtt_receive import HEAVY_TOPICS, require
from check_robot_injury import until_packets
from simulator_publications import run_publication_check, wait_for
from static_limits import STATIC


# Communication §2.2.2. Marker bytes distinguish test samples only.
FIRST, ZERO, IN_FLIGHT = "0a01a1", "0a0100", "0a01b1"
PER_CONNECTION = ([FIRST], [IN_FLIGHT], [ZERO, FULL])
DELIVERED = [FIRST, ZERO, FULL]
LOST = "当前 MQTT 连接已失效。"


class LossBroker(FixtureBroker):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.withheld = []

    async def _broadcast_message(self, session, topic, data, force_qos=None):
        if session is not None and topic == TOPIC and data.hex() == IN_FLIGHT:
            # The publisher has already sent this QoS 0 packet. Deliberately
            # stop it here, before the simulator can receive it.
            self.withheld.append(session.client_id)
            await self._sessions[session.client_id][1].writer.close()
            return
        await super()._broadcast_message(session, topic, data, force_qos)


@contextmanager
def hold_suback(client, number):
    blocked, release = asyncio.Event(), asyncio.Event()
    send = BrokerProtocolHandler._send_packet
    confirmed = 0

    async def intercept(handler, packet):
        nonlocal confirmed
        if isinstance(packet, SubackPacket) and handler.session.client_id == client:
            confirmed += len(packet.payload.return_codes)
            if confirmed == number:
                blocked.set()
                await release.wait()
        await send(handler, packet)

    with patch.object(BrokerProtocolHandler, "_send_packet", intercept):
        try:
            yield blocked
        finally:
            release.set()


def check_wire(rows, client):
    own = [r for r in rows if r["clientId"] == client]
    starts = [i for i, row in enumerate(own) if row["kind"] == "connect"]
    require(len(starts) == 3 and starts[0] == 0, f"{client}: expected exactly two reconnects")
    connections = set()
    for start, stop, expected in zip(starts, starts[1:] + [len(own)], PER_CONNECTION, strict=True):
        packets = own[start:stop]
        check_connection(packets, client)
        ids = {r["connection"] for r in packets[1:]}
        require(len(ids) == 1 and not ids & connections, f"{client}: mixed connections")
        connections.update(ids)
        sent = [r for r in packets if r["kind"] == "client-publish"]
        require([r.get("hex") for r in sent] == expected, f"{client}: unexpected uplink {sent}")
        require(all(r["topic"] == TOPIC and r["qos"] == 0 and not r["retain"] for r in sent),
                f"{client}: wrong topic or delivery flags")
        last_ack = max(r["at"] for r in packets if r["kind"] == "suback")
        for topic, wire in ((STATIC, IDENTITY[int(client)]), (GAME, PLAYING)):
            require(any(r["kind"] == "broker-publish" and r["topic"] == topic and r["hex"] == wire
                        and last_ack <= r["at"] <= sent[0]["at"] for r in packets),
                    f"{client}: no fresh {topic} before sending on {ids}")


async def exercise_seat(directory, configuration, link, robot, observations):
    client = str(robot)
    offset = len(link.callbacks)

    async def inject(topic, wire):
        start = len(link.rows)
        await link.broker.internal_message_broadcast(topic, bytes.fromhex(wire), qos=0)
        await until_packets(link.rows, start, topic, lambda raw: raw == wire, client_id=client)

    async def received(count):
        await wait_for(lambda: len(link.callbacks) >= offset + count)
        require([r["hex"] for r in link.callbacks[offset:]] == DELIVERED[:count],
                f"{client}: unexpected simulator receipt")

    async with probe(directory, configuration, link.port, robot, "heavy", observations) as command:
        async def observe(state, *, connected=True, retrying=False):
            async with asyncio.timeout(5):
                while True:
                    row = await command("status")
                    if (row["state"], row["connected"], row["retrying"]) == (state, connected, retrying):
                        return row
                    await asyncio.sleep(.02)

        async def denied(name, state, *, connected=True, retrying=False):
            row = await command(name, "denied")
            require((row["state"], row["connected"], row["retrying"]) == (state, connected, retrying),
                    f"{client}: refusal at the wrong boundary: {row}")

        await command("start")
        await observe("MissingIdentity")
        await inject(GAME, PLAYING)
        await inject(STATIC, IDENTITY[robot])
        await observe("MatchInProgress")
        with hold_suback(client, 1) as blocked:
            await command("queue-loss", "queued")
            async with asyncio.timeout(3):
                await received(1)
                await link.broker._sessions[client][1].writer.close()
            pending = await observe("WaitingForConnection", connected=False, retrying=True)
            require((pending["pendingAttempts"], pending["pendingError"]) in ((0, ""), (1, LOST)),
                    f"{client}: queued sample was neither cancelled nor refused on loss: {pending}")
            await wait_for(blocked.is_set)
            await observe("WaitingForConnection", connected=False)

        # Do not start another capture: doing so could invalidate the old
        # ticket and hide a failure to clear it on disconnect.
        await observe("MissingIdentity")
        await inject(STATIC, IDENTITY[robot])
        await observe("MissingGame")
        await inject(GAME, PLAYING)
        await observe("MatchInProgress")
        await denied("late", "MatchInProgress")

        # The first write after the retry has no previous sample in the
        # rate limit window. Submit it and hold Qt in the same poll callback.
        with hold_suback(client, len(HEAVY_TOPICS)) as blocked:
            cut = await command("inflight", "submitted")
            require(cut["connected"] and cut["state"] == "MatchInProgress" and cut.get("afterLossError") == LOST,
                    f"{client}: stale Qt state did not fail at the transport: {cut}")
            await observe("WaitingForConnection", connected=False, retrying=True)
            await denied("empty", "WaitingForConnection", connected=False, retrying=True)
            await wait_for(blocked.is_set)
            await denied("empty", "WaitingForConnection", connected=False)

        await observe("MissingIdentity")
        await denied("empty", "MissingIdentity")
        await inject(STATIC, IDENTITY[robot])
        await observe("MissingGame")
        await denied("empty", "MissingGame")
        await inject(STATIC, IDENTITY[102 - robot])
        await observe("MissingIdentity")
        await inject(GAME, PLAYING)
        await denied("empty", "MissingIdentity")
        await inject(STATIC, IDENTITY[robot])
        await observe("MatchInProgress")
        await command("zero", "submitted")
        await received(2)
        await command("full", "submitted")
        await received(3)
        await link.broker._sessions[client][1].writer.close()
        await observe("WaitingForConnection", connected=False, retrying=True)
        await command("stop")
        await asyncio.sleep(.8)  # Longer than the first 500 ms retry.
        await denied("empty", "Stopped", connected=False)
        stopped = await command("status")
        require(stopped["pendingAttempts"] == pending["pendingAttempts"],
                f"{client}: queued sample resurfaced after recovery")
        return pending["pendingAttempts"]


async def exercise(directory, *, configuration):
    observations, pending = [], []
    try:
        async with control_service(directory, LossBroker) as link:
            before = await link.state()
            for robot in IDENTITY:
                pending.append(await exercise_seat(directory, configuration, link, robot, observations))
            after = await link.state()
            for key in ("currentRobotId", "robotStaticStatus", "robotDynamicStatus"):
                require(before[key] == after[key], f"uplink changed {key}")
    finally:
        json_file(directory / "observations.json", observations)

    clients = list(map(str, IDENTITY))
    connects = [r["clientId"] for r in link.rows if r["kind"] == "connect"]
    require(connects == [link.source, *(c for c in clients for _ in range(3))], f"unexpected connections {connects}")
    sent = [r for r in link.rows if r["kind"] == "client-publish"
            and (r["clientId"] != link.source or r["topic"] == TOPIC)]
    require([r["clientId"] for r in sent] == [c for c in clients for batch in PER_CONNECTION for _ in batch],
            "unexpected publisher or sample count")
    for client in clients:
        check_wire(link.rows, client)
    require(link.broker.withheld == clients, f"unexpected in-flight loss: {link.broker.withheld}")
    forwarded = [r for r in link.rows if r["kind"] == "broker-publish" and r["topic"] == TOPIC]
    require(all(r["clientId"] == link.source for r in forwarded), "wrong receiver")
    sys.stdout.flush()
    messages = [s for s in (directory / "service.log").read_text(encoding="utf-8").splitlines()
                if s.startswith(("MQTTPublisher: CustomControl ", "MQTTPublisher: 拒绝 CustomControl"))]
    for wire, rx, seen, text in zip(DELIVERED * len(clients), forwarded, link.callbacks, messages, strict=True):
        require(all(r["hex"] == wire and r["qos"] == 0 and not r["retain"] for r in (rx, seen)),
                f"unexpected delivery: {rx} {seen}")
        require(f"格式通过，data 为 {len(bytes.fromhex(wire)) - 2} 字节" in text, f"unexpected receiver: {text}")
    return dict(passed=True, configuration=configuration, qtConnections=len(connects) - 1, brokerReceived=len(sent),
                withheld=link.broker.withheld, simulatorReceived=len(link.callbacks), afterLossRejected=len(clients),
                pendingRejected=sum(pending),
                pendingCancelled=len(clients) - sum(pending), closedPorts=link.ports)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    run_publication_check("AT-012/037/038/062/063", "heavy-control-reconnect",
                          partial(exercise, **vars(parser.parse_args())))
