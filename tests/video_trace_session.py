"""Run finite, independently checked video streams on a single real infantry window."""
from contextlib import AsyncExitStack
import socket
import uuid

from amqtt.broker import Broker
from check_hevc_decode import check, json_file
from check_mqtt_receive import INFANTRY_TOPICS
from check_udp_receive import open_window
from live_udp import live_udp_port


async def run_sessions(directory, configuration, streams, send_clip, *,
                       trace_video=False, trace_replay=False, trace_timeline=False):
    broker = Broker({
        "listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
        "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                    "check_mqtt_receive.RecoveryPacketLog": {}},
    })
    sent = []
    title = "RM27 video latency " + uuid.uuid4().hex
    config = directory / "infantry.json"
    async with AsyncExitStack() as services:
        await broker.start()
        services.push_async_callback(broker.shutdown)
        mqtt_port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        packets = broker.plugins_manager.get_plugin("RecoveryPacketLog").packets
        target = ("127.0.0.1", services.enter_context(live_udp_port()))
        json_file(config, {"mode": "simulation", "seat": "infantry",
                           "window": {"width": 960, "height": 760, "title": title},
                           "mqtt": {"host": "127.0.0.1", "port": mqtt_port, "robotId": 3},
                           "video": {"bindAddress": target[0], "port": target[1]}})
        async with open_window(config, title, configuration, trace_video=trace_video, trace_replay=trace_replay,
                               trace_timeline=trace_timeline) as window:
            for name, units in streams.items():
                if sent:
                    await window.action("overviewTab")
                    await window.action("startButton")
                sent.append(await send_clip(window, target, name, units))
                json_file(directory / "sent-inputs.json", sent)
    json_file(directory / "broker-packets.json", packets)
    starts = [i for i, row in enumerate(packets) if row["kind"] == "connect"]
    check(len(starts) == len(streams), "Unexpected connection count")
    for start, end in zip(starts, starts[1:] + [len(packets)]):
        topics = [tuple(pair) for row in packets[start:end] if row["kind"] == "subscribe" for pair in row["topics"]]
        check(packets[start]["clientId"] == "3" and sorted(topics) == sorted((t, 1) for t in INFANTRY_TOPICS),
              "Expected a fresh infantry subscription")
    check(not any(r["kind"] == "client-publish" for r in packets), "Read-only seat published a message")
    with socket.socket() as probe:
        probe.settimeout(1)
        check(probe.connect_ex(("127.0.0.1", mqtt_port)) != 0, "Test broker still listening")
    return sent, target[1]
