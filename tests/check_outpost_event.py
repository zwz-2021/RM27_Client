"""AT-025: verify outpost destruction, rune and control notifications in a production Qt window."""
import argparse
import asyncio
from contextlib import AsyncExitStack
from datetime import datetime
import logging
import re
import sys
import traceback
import uuid

from amqtt.broker import Broker

from check_hevc_decode import json_file
from check_mqtt_receive import ROOT, INFANTRY_TOPICS, require
from check_robot_injury import submit_form, until_packets
from check_robot_module_status import console_service
from check_udp_receive import exclusive_udp, open_window


# Independent literal samples from communication §2.2.7 (fields 1 and 2).
RED_OUTPOST = (2, "11", "080212023131", "红方前哨站被摧毁")
BLUE_OUTPOST = (2, "111", "08021203313131", "蓝方前哨站被摧毁")
SMALL_RUNE = (4, "1", "0804120131", "小能量机关已激活")
LARGE_RUNE = (4, "2", "0804120132", "大能量机关已激活")
RUNE_RESULT = (3, "7,8.25", "08031206372c382e3235", "激活灯臂数 7 · 平均环数 8.25")
ROUND_TWO_RESULT = (3, "10,9.6", "0803120631302c392e36", "激活灯臂数 10 · 平均环数 9.6")
EVENT_ROW = {2: "destroyedOutpost", 3: "runeResult", 4: "rune", 5: "outpost", 6: "outpost", 7: "base", 8: "base"}
RED_CONTROLS = (
    (5, "1", "0805120131", "红方前哨阵地 · 红方临时控制"),
    (5, "2", "0805120132", "红方前哨阵地 · 红方完全控制"),
    (5, "3", "0805120133", "红方前哨阵地 · 蓝方临时控制"),
    (5, "4", "0805120134", "红方前哨阵地 · 蓝方完全控制"),
)
BLUE_CONTROLS = (
    (6, "1", "0806120131", "蓝方前哨阵地 · 红方临时控制"),
    (6, "2", "0806120132", "蓝方前哨阵地 · 红方完全控制"),
    (6, "3", "0806120133", "蓝方前哨阵地 · 蓝方临时控制"),
    (6, "4", "0806120134", "蓝方前哨阵地 · 蓝方完全控制"),
)
RED_BASE_CONTROLS = (
    (7, "1", "0807120131", "红方基地阵地 · 红方完全控制"),
    (7, "2", "0807120132", "红方基地阵地 · 蓝方临时控制"),
)
BLUE_BASE_CONTROLS = (
    (8, "1", "0808120131", "蓝方基地阵地 · 蓝方完全控制"),
    (8, "2", "0808120132", "蓝方基地阵地 · 红方临时控制"),
)
CASES = [
    RED_CONTROLS[0],
    RED_BASE_CONTROLS[0],
    RED_OUTPOST,
    SMALL_RUNE,
    BLUE_CONTROLS[1],
    BLUE_BASE_CONTROLS[0],
    RED_CONTROLS[2],
    BLUE_OUTPOST,
    LARGE_RUNE,
    RED_BASE_CONTROLS[1],
    BLUE_CONTROLS[3],
    BLUE_BASE_CONTROLS[1],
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
        url, command, state = await stack.enter_async_context(console_service(mqtt))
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
            for row in ("destroyedOutpost", "runeResult", "rune", "outpost", "base"):
                rows[row + "EventStatus"] = "已收到" if row in latest else "未收到"
                rows[row + "EventSummary"] = re.escape(latest[row]) + "$" if row in latest else "^$"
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

        def event_publications(first):
            return [p for p in packets[first:] if p["kind"] == "client-publish" and p["topic"] == "Event"]

        hp_checks = []

        async def outpost_hp(team, hp, expected):
            first = len(packets)
            if browser:
                await submit_form(url, evidence, {"team": team, "hp": hp, "event": expected is not None},
                                  form="outpost-hp")
            else:
                await command("set_outpost_hp", team=team, hp=hp, expected_round=1)
            require((await state())["globalUnitStatus"][team + "_outpost_health"] == hp,
                    f"Simulator did not apply {team} outpost HP {hp}")
            if expected:
                _, _, wire, label = expected
                await until_packets(packets, first, "Event", lambda payload: payload == wire)
                latest["destroyedOutpost"] = label
            await window.observe(f"{team} outpost HP {hp}", **event_rows())
            sent = event_publications(first)
            require(len(sent) == int(expected is not None), f"Unexpected publications for {team} HP {hp}: {sent}")
            hp_checks.append({"team": team, "hp": hp, "events": len(sent)})

        async def rune_panel(action, size, expected, *, rings=8.25):
            first = len(packets)
            metrics = {"activated_arms": 7, "average_rings": rings}
            args = {"team": "red", "rune_type": size, "expected_round": 1}
            if browser:
                await submit_form(url, evidence, {"action": action, "size": size, "arms": 7, "rings": rings},
                                  form="rune")
            else:
                if action in ("edit", "invalid") or size == 1:
                    await command("activate_rune", **args)
                if action == "edit":
                    await command("set_rune_metrics", **args, **metrics)
                else:
                    await command("finish_activate_rune", ok=action not in ("repeat", "invalid"), **args,
                                  **(metrics if size == 2 else {}))
            for event_id, _, wire, label in expected:
                await until_packets(packets, first, "Event", lambda data: data == wire)
                latest[EVENT_ROW[event_id]] = label
            await window.observe(f"rune panel {size}: {action}", **event_rows())
            sent = event_publications(first)
            require(len(sent) == len(expected),
                    f"Unexpected Event notifications for {size}/{action}: {sent}")

        await observe_empty("connected with no event")
        for case in CASES:
            await trigger(case, use_form=browser)
        await outpost_hp("red", 0, RED_OUTPOST)
        await outpost_hp("red", 0, None)
        await outpost_hp("red", 1000, None)
        await outpost_hp("blue", 0, BLUE_OUTPOST)
        await outpost_hp("red", 0, RED_OUTPOST)
        await rune_panel("edit", 2, [])
        await rune_panel("finish", 2, [RUNE_RESULT, LARGE_RUNE])
        await rune_panel("repeat", 2, [])
        await rune_panel("finish", 1, [SMALL_RUNE])
        await rune_panel("invalid", 2, [], rings="10.00000000000000001")
        await asyncio.sleep(3.5)
        await window.observe("all five notifications stay visible without periodic refresh", **event_rows())
        publications = event_publications(0)
        expected_count = len(CASES) + sum(check["events"] for check in hp_checks) + 3
        require(len(publications) == expected_count and all(p["qos"] == 0 and not p["retain"] for p in publications),
                f"Unexpected publish count, QoS or retain: {publications}")
        # Verify each diagnosis while preserving the latest valid result in every row.
        for wire, diagnostic in (("0802", "Event.*坏包.*前哨站被摧毁事件缺少 param"),
                                 ("08021200", 'Event.*坏包.*""'),
                                 ("080212023130", 'Event.*坏包.*"10"'),
                                 ("08021203303131", 'Event.*坏包.*"011"'),
                                 ("0802120231", "Event.*坏包.*Protobuf"),
                                 ("0803", "Event.*坏包.*大能量机关成功激活结果.*param"),
                                 ("08031202372c", 'Event.*坏包.*"7,"'),
                                 ("08031205372c4e614e", 'Event.*坏包.*"7,NaN"'),
                                 ("08031208372c31302e303031", 'Event.*坏包.*"7,10\\.001"'),
                                 ("0804", "Event.*坏包.*能量机关激活事件缺少 param"),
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
        if browser:
            # An already destroyed outpost produces a receipt but no notification.
            # Keeping this tab open also verifies the old receipt clears on the round change.
            first = len(packets)
            await submit_form(url, evidence, {"team": "red", "hp": 0, "event": False, "nextRound": 2},
                              form="outpost-hp")
            require(not event_publications(first), "Repeating zero HP or changing round published an Event")
        else:
            await command("set_round_config", current_round=2, total_rounds=3)
        await observe_empty("new round clears all five notifications")
        await trigger(BLUE_OUTPOST, round_number=2)
        await trigger(CASES[0], round_number=2)
        await trigger(CASES[1], round_number=2)
        await trigger(SMALL_RUNE, round_number=2)
        await broker.internal_message_broadcast("Event", bytes.fromhex(ROUND_TWO_RESULT[2]), qos=1)
        latest["runeResult"] = ROUND_TWO_RESULT[3]
        await window.observe("new round accepts a result independently of activation type", **event_rows())
        # Drop only the test window's TCP connection. Keep the simulator and listener running.
        await broker._sessions["3"][1].writer.close()
        await observe_empty("automatic reconnect does not replay old notifications")
        await trigger(RED_OUTPOST, round_number=2)
        await trigger(LARGE_RUNE, round_number=2)
        await trigger(CASES[-1], round_number=2)
        await trigger(CASES[-2], round_number=2)
        await broker.internal_message_broadcast("Event", bytes.fromhex(RUNE_RESULT[2]), qos=1)
        latest["runeResult"] = RUNE_RESULT[3]
        await window.observe("result after reconnect", **event_rows())
        await window.action("stopButton")
        await window.observe("manual stop clears all notifications", connectionValue="已停止",
                             destroyedOutpostEventSummary="^$", outpostEventSummary="^$",
                             baseEventSummary="^$", runeEventSummary="^$",
                             runeResultEventSummary="^$")
        await window.action("startButton")
        await observe_empty("manual restart waits for a new event")

    client = [p for p in packets if p["clientId"] == "3"]
    subscriptions = [tuple(pair) for p in client if p["kind"] == "subscribe" for pair in p["topics"]]
    require(sorted(subscriptions) == sorted([(topic, 1) for topic in INFANTRY_TOPICS] * 3),
            "Expected exact QoS 1 subscriptions across three connections")
    require(not any(p["kind"] == "client-publish" for p in client), "Read-only client published")
    with exclusive_udp(udp):
        pass
    return {"eventFormActions": len(CASES), "outpostHpChecks": hp_checks,
            "runePanelActions": ["edit-large", "finish-large", "repeat-large",
                                                                "finish-small", "invalid-large-precision"],
            "publishedEventsBeforeSilence": len(publications),
            "observedNotifications": [{"eventId": c[0], "param": c[1], "wireHex": c[2], "shown": c[3]}
                                      for c in [*CASES, RUNE_RESULT, LARGE_RUNE, SMALL_RUNE]],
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
        print("PASS: outpost destruction, rune and control notifications, wire capture and production Qt session transitions.")
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"], file=sys.stderr)
    json_file(evidence / "summary.json", result)
    raise SystemExit(0 if result["passed"] else 1)
