"""AT-012/038/062/063. Exercise the real CustomControl receiver on a private loopback broker."""
import asyncio
from contextlib import AsyncExitStack
import sys
from urllib.parse import urlsplit

from amqtt.broker import Broker
import paho.mqtt.client as mqtt

from check_hevc_decode import json_file
from check_mqtt_receive import RecoveryPacketLog, require
from check_robot_module_status import console_service
from simulator_publications import run_publication_check, wait_for
from static_limits import check_closed


TOPIC = "CustomControl"
SENDER = "isolated_control_fixture"
FULL = "0a3c" + "00ff807f01" * 12
OVER = "0a3d" + "00ff807f01" * 12 + "00"
# No wire content in the diagnostic. Only presence, size or why a frame was rejected.
SAMPLES = (
    ("", "格式通过，未提供 data"), ("0a00", "格式通过，data 为 0 字节"),
    (FULL, "格式通过，data 为 60 字节"), (OVER, "拒绝 CustomControl"),
    ("08000a00", "拒绝 CustomControl"), (OVER + "0a00", "拒绝 CustomControl"),
    ("0a00" + OVER, "拒绝 CustomControl"), ("0a0200", "拒绝 CustomControl"),
    ("0a0013", "拒绝 CustomControl"), (FULL + "0a00", "格式通过，data 为 0 字节"),
    ("1202080118010a0300ff80", "格式通过，data 为 3 字节"),
)


class Trace(RecoveryPacketLog):
    def _record(self, row, session, packet):
        if row["kind"] in ("client-publish", "broker-publish"):
            if row["topic"] != TOPIC:
                return
            row["hex"] = packet.payload.data.hex()
        super()._record(row, session, packet)


async def exercise(directory):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{__name__}.Trace": {}}})
    rows = broker.plugins_manager.get_plugin("Trace").packets
    callbacks = []
    async with AsyncExitStack() as services:
        services.callback(json_file, directory / "broker.json", rows)
        services.callback(json_file, directory / "callbacks.json", callbacks)
        await broker.start()
        services.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        url, _, state, app = await services.enter_async_context(console_service(port, include_app=True))
        receiver = app.fastapi_app.state.simulator.mqtt_publisher
        source = receiver.client_id
        def subscriptions():
            return [r for r in rows if r["kind"] == "subscribe" and r["clientId"] == source
                    and any(t == TOPIC and q == 0 for t, q in r["topics"])]

        await wait_for(subscriptions)
        subscription = subscriptions()[-1]
        await wait_for(lambda: any(r["kind"] == "suback" and r["clientId"] == source
                                   and r["id"] == subscription["id"] and r["at"] >= subscription["at"]
                                   and r["codes"] == [0] for r in rows))
        before = await state()
        forward = receiver.client.on_message

        def capture(client, userdata, msg):
            forward(client, userdata, msg)
            if msg.topic == TOPIC:
                callbacks.append(dict(hex=msg.payload.hex(), qos=msg.qos, retain=msg.retain))

        services.callback(setattr, receiver.client, "on_message", forward)
        receiver.client.on_message = capture
        sender = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=SENDER, reconnect_on_failure=False)
        await asyncio.to_thread(sender.connect, "127.0.0.1", port)
        services.push_async_callback(asyncio.to_thread, sender.loop_stop)
        services.push_async_callback(asyncio.to_thread, sender.disconnect)
        sender.loop_start()
        await wait_for(sender.is_connected)
        for i, (wire, _) in enumerate(SAMPLES):
            result = sender.publish(TOPIC, bytes.fromhex(wire), qos=i % 2, retain=False)
            await asyncio.to_thread(result.wait_for_publish, timeout=4)
            require(result.is_published(), "fixture failed to submit")
            await wait_for(lambda: len(callbacks) > i)
            await asyncio.sleep(.03)  # Keep this fixture below the 75 Hz ceiling.
        after = await state()
        for key in ("currentRobotId", "robotStaticStatus", "robotDynamicStatus"):
            require(before[key] == after[key], f"wire check changed {key}")

    for target in (port, urlsplit(url).port):
        check_closed(target)
    require(not sender.is_connected(), "fixture still connected")
    sent = [r for r in rows if r["kind"] == "client-publish"]
    delivered = [r for r in rows if r["kind"] == "broker-publish"]
    sys.stdout.flush()
    messages = [s for s in (directory / "service.log").read_text(encoding="utf-8").splitlines()
                if s.startswith(("MQTTPublisher: CustomControl ", "MQTTPublisher: 拒绝 CustomControl"))]
    for i, ((wire, expected), tx, rx, seen, text) in enumerate(
            zip(SAMPLES, sent, delivered, callbacks, messages, strict=True)):
        require(tx["clientId"] == SENDER and tx["qos"] == i % 2 and not tx["retain"], f"wrong sender: {tx}")
        require(rx["clientId"] == source and seen["qos"] == 0 and not seen["retain"], f"wrong receiver: {rx}")
        require(tx["hex"] == rx["hex"] == seen["hex"] == wire, f"sample {i} changed in transit")
        require(expected in text, f"sample {i} expected {expected}, got {text}")
    return dict(passed=True, samples=len(sent), rejected=sum("拒绝" in s for s in messages),
                closedPorts=[port, urlsplit(url).port])


if __name__ == "__main__":
    run_publication_check("AT-012/038/062/063", "custom-control-receive", exercise)
