"""AT-025: verify rune activation, outpost and base notifications in a production Qt window."""
import argparse
import asyncio
from contextlib import AsyncExitStack
from datetime import datetime
import logging
import sys
import traceback
import uuid

from amqtt.broker import Broker

from check_hevc_decode import json_file
from check_mqtt_receive import ROOT, TOPICS, require
from check_robot_injury import submit_form, until_packets
from check_robot_module_status import console_service
from check_udp_receive import exclusive_udp, open_window


# Independent literal samples from communication §2.2.7 (fields 1 and 2).
SMALL_RUNE = (4, "1", "0804120131", "小能量机关已激活")
LARGE_RUNE = (4, "2", "0804120132", "大能量机关已激活")
EVENT_ROW = {4: "rune", 5: "outpost", 6: "outpost", 7: "base", 8: "base"}
CASES = [
    (5, "1", "0805120131", "红方前哨阵地 · 红方临时控制"),
    (7, "1", "0807120131", "红方基地阵地 · 红方完全控制"),
    SMALL_RUNE,
    (6, "2", "0806120132", "蓝方前哨阵地 · 红方完全控制"),
    (8, "1", "0808120131", "蓝方基地阵地 · 蓝方完全控制"),
    (5, "3", "0805120133", "红方前哨阵地 · 蓝方临时控制"),
    LARGE_RUNE,
    (7, "2", "0807120132", "红方基地阵地 · 蓝方临时控制"),
    (6, "4", "0806120134", "蓝方前哨阵地 · 蓝方完全控制"),
    (8, "2", "0808120132", "蓝方基地阵地 · 红方临时控制"),
]


async def verify(configuration, evidence, browser):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 "check_mqtt_receive.RecoveryPacketLog": {}}})
    async with AsyncExitStack() as stack:
        await broker.start()
        stack.push_async_callback(broker.shutdown)
        mqtt = broker._servers["default"].instance.sockets[0].getsockname()[1]
        packets = broker.plugins_manager.get_plugin("RecoveryPacketLog").packets
        stack.callback(json_file, evidence / "broker.json", packets)
        url, command, _ = await stack.enter_async_context(console_service(mqtt))
        await command("set_current_robot", robot_id=3)
        with exclusive_udp(0) as reservation:
            udp = reservation.getsockname()[1]
        title = "RM27 outpost " + uuid.uuid4().hex
        config = evidence / "infantry.json"
        json_file(config, {"mode": "simulation", "seat": "infantry", "window": {"title": title},
                           "mqtt": {"host": "127.0.0.1", "port": mqtt, "robotId": 3},
                           "video": {"bindAddress": "127.0.0.1", "port": udp}})
        window = await stack.enter_async_context(open_window(config, title, configuration))

        latest = {}

        def event_rows():
            rows = {}
            for row in ("rune", "outpost", "base"):
                rows[row + "EventStatus"] = "已收到" if row in latest else "未收到"
                rows[row + "EventSummary"] = latest.get(row, "^$")
            return rows

        async def observe_empty(label):
            latest.clear()
            await window.observe(label, connectionValue="^订阅就绪$", identityValue="ID 3 ·", **event_rows())

        async def trigger(case, *, use_form=False, round_number=1):
            event_id, param, wire, label = case
            first = len(packets)
            if use_form:
                await submit_form(url, evidence, {"id": event_id, "param": param}, form="outpost-event")
            else:
                await command("send_event", event_id=event_id, param=param, expected_round=round_number)
            await until_packets(packets, first, "Event", lambda payload: payload == wire)
            latest[EVENT_ROW[event_id]] = label
            await window.observe(label, **event_rows())

        await observe_empty("connected with no event")
        for case in CASES:
            await trigger(case, use_form=browser)
        await asyncio.sleep(3.5)
        await window.observe("all three notifications stay visible without periodic refresh", **event_rows())
        publications = [p for p in packets if p["kind"] == "client-publish" and p["topic"] == "Event"]
        require(len(publications) == len(CASES) and all(p["qos"] == 0 and not p["retain"] for p in publications),
                f"Expected one non-retained QoS 0 publish per action: {publications}")
        # Each invalid input produces a distinct diagnosis and preserves all valid notifications.
        for wire, diagnostic in (("0804", "Event.*坏包.*能量机关激活事件缺少 param"),
                                 ("08041200", 'Event.*坏包.*能量机关激活事件.*""'),
                                 ("0804120133", 'Event.*坏包.*能量机关激活事件.*"3"'),
                                 ("080412023031", 'Event.*坏包.*能量机关激活事件.*"01"'),
                                 ("0804120231", "Event.*坏包.*Protobuf"),
                                 ("0805", "Event.*坏包.*前哨阵地事件缺少 param"),
                                 ("0806120130", 'Event.*坏包.*"0"'),
                                 ("080512023131", 'Event.*坏包.*"11"'),
                                 ("0805120531", "Event.*坏包.*Protobuf"),
                                 ("0807", "Event.*坏包.*基地阵地事件缺少 param"),
                                 ("08081200", 'Event.*坏包.*""'),
                                 ("0807120133", 'Event.*坏包.*"3"'),
                                 ("0808120134", 'Event.*坏包.*"4"'),
                                 ("0863120178", "Event 99.*未知.*x")):
            await broker.internal_message_broadcast("Event", bytes.fromhex(wire), qos=1)
            await window.observe("diagnostic for " + wire, diagnosticLabel=diagnostic, **event_rows())
        await command("set_round_config", current_round=2, total_rounds=3)
        await observe_empty("new round clears all three notifications")
        await trigger(CASES[0], round_number=2)
        await trigger(CASES[1], round_number=2)
        await trigger(SMALL_RUNE, round_number=2)
        # Drop only the test window's TCP connection. Keep the simulator and listener running.
        await broker._sessions["3"][1].writer.close()
        await observe_empty("automatic reconnect does not replay old notifications")
        await trigger(LARGE_RUNE, round_number=2)
        await trigger(CASES[-1], round_number=2)
        await trigger(CASES[-2], round_number=2)
        await window.action("stopButton")
        await window.observe("manual stop clears all notifications", connectionValue="已停止",
                             outpostEventSummary="^$", baseEventSummary="^$", runeEventSummary="^$")
        await window.action("startButton")
        await observe_empty("manual restart waits for a new event")

    client = [p for p in packets if p["clientId"] == "3"]
    subscriptions = [tuple(pair) for p in client if p["kind"] == "subscribe" for pair in p["topics"]]
    require(sorted(subscriptions) == sorted([(topic, 1) for topic in TOPICS] * 3),
            "Expected exact QoS 1 subscriptions across three connections")
    require(not any(p["kind"] == "client-publish" for p in client), "Read-only client published")
    with exclusive_udp(udp):
        pass
    return {"webOrConsoleActionsBeforeSilence": len(CASES), "singlePublications": len(publications),
            "observedNotifications": [{"eventId": c[0], "param": c[1], "wireHex": c[2], "shown": c[3]} for c in CASES],
            "connections": 3, "clientBusinessPublishes": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    parser.add_argument("--browser", action="store_true", help="Click the real simulator form in Edge")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-outpost-event-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"AT-025 evidence: {evidence}", flush=True)
    logging.basicConfig(level=logging.ERROR)
    result = {"passed": False, "configuration": args.configuration, "browser": args.browser}
    try:
        result.update(asyncio.run(verify(args.configuration, evidence, args.browser)))
        result["passed"] = True
        print("PASS: rune activation, outpost and base notifications, wire capture and production Qt session transitions.")
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"], file=sys.stderr)
    json_file(evidence / "summary.json", result)
    raise SystemExit(0 if result["passed"] else 1)
