"""AT-024: a signed, ordered mechanism list from the simulator form to the infantry window."""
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
from check_mqtt_receive import ROOT, INFANTRY_TOPICS, require
from check_robot_injury import submit_form, until_packets
from check_robot_module_status import console_service
from check_udp_receive import exclusive_udp, open_window


TOPIC = "GlobalSpecialMechanism"
IDS = [4, 1, 6, 3, 2, 5]
SECONDS = [-2, 12, 0, 7, 9, -1]
# §2.2.6. Field 2 uses int32 varints, including ten-byte negatives.
WIRE = bytes.fromhex("0a 06 04 01 06 03 02 05 12 18 "
                     "fe ff ff ff ff ff ff ff ff 01 0c 00 07 09 ff ff ff ff ff ff ff ff ff 01").hex()
DISPLAY = (r"(?s)蓝方前哨阵地\s+-2 秒 · 对方推进.*己方堡垒被对方激活\s+\+?12 秒"
           r".*蓝方基地阵地\s+0 秒 · 激活状态无变化.*红方前哨阵地\s+\+7 秒 · 己方推进"
           r".*对方堡垒被己方激活\s+\+?9 秒.*红方基地阵地\s+-1 秒 · 对方推进")


async def verify(configuration, evidence, browser):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 "check_mqtt_receive.RecoveryPacketLog": {}}})
    async with AsyncExitStack() as services:
        await broker.start()
        services.push_async_callback(broker.shutdown)
        mqtt = broker._servers["default"].instance.sockets[0].getsockname()[1]
        packets = broker.plugins_manager.get_plugin("RecoveryPacketLog").packets
        services.callback(json_file, evidence / "broker.json", packets)
        url, command, _ = await services.enter_async_context(console_service(mqtt))
        with exclusive_udp(0) as reservation:
            udp = reservation.getsockname()[1]

        async def save(ids, seconds):
            await command("set_global_special_mechanism", mechanism_id=ids, mechanism_time_sec=seconds)

        async def publish(enabled):
            await command("set_global_special_mechanism_publishing", enabled=enabled)

        def window_for(robot_id):
            title = "RM27 mechanism " + uuid.uuid4().hex
            directory = evidence / str(robot_id)
            directory.mkdir()
            config = directory / "infantry.json"
            json_file(config, {"mode": "simulation", "seat": "infantry", "window": {"title": title},
                               "mqtt": {"host": "127.0.0.1", "port": mqtt, "robotId": robot_id},
                               "video": {"bindAddress": "127.0.0.1", "port": udp}})
            return open_window(config, title, configuration)

        await command("set_current_robot", robot_id=3)
        async with window_for(3) as window:
            await window.observe("matching red seat has no sample", identityValue="ID 3 ·", mechanismStatus="未收到")
            start = len(packets)
            if browser:
                await submit_form(url, evidence, {"ids": ",".join(map(str, IDS)), "times": ",".join(map(str, SECONDS))},
                                  form="mechanism")
            else:
                await save(IDS, SECONDS)
            await window.observe("six mechanisms preserve order, sides and signed values",
                                 mechanismStatus="已收到", mechanismSummary=DISPLAY)
            samples = await until_packets(packets, start, TOPIC, lambda value: value == WIRE, 4)
            periods = [round(b["at"] - a["at"], 3) for a, b in zip(samples, samples[1:])]
            require(all(.75 < dt < 1.25 for dt in periods), f"Unexpected 1 Hz intervals {periods}")
            await publish(False)
            # A parsed pair of arrays with unequal lengths is a semantic rejection.
            await broker.internal_message_broadcast(TOPIC, bytes.fromhex("0a 02 03 04 12 01 06"), qos=1)
            await window.observe("mismatched lengths keep last good data",
                                 diagnosticLabel="GlobalSpecialMechanism.*坏包", mechanismSummary=DISPLAY)
            await window.observe("only the paused list expires", mechanismStatus="过期", mechanismSummary="^$",
                                 connectionValue="^订阅就绪$", identityValue="ID 3 ·")
            await publish(True)
            await window.observe("receiving resumes", mechanismStatus="已收到", mechanismSummary=DISPLAY)

            start = len(packets)
            if browser:
                await submit_form(url, evidence, {"ids": "", "times": ""}, True, form="mechanism")
            else:
                await save([], [])
            await window.observe("empty publication clears the list", mechanismStatus="已收到", mechanismSummary="当前无生效机制")
            await until_packets(packets, start, TOPIC, lambda value: value == "")
            await save([5], [7])
            await window.observe("single replacement", mechanismSummary=r"红方基地阵地\s+\+7 秒 · 己方推进")
            await command("set_round_config", current_round=2, total_rounds=3)
            await window.observe("round change discards all previous timers", mechanismStatus="未收到", mechanismSummary="^$")
            await save([3], [-1])
            await window.observe("new round sample", mechanismSummary=r"红方前哨阵地\s+-1 秒 · 对方推进")
            await publish(False)
            await window.action("stopButton")
            await window.observe("stop clears the list", connectionValue="已停止", mechanismSummary="^$")
            await window.action("startButton")
            await window.observe("reopen waits for this session", connectionValue="^订阅就绪$", mechanismStatus="未收到")
            await publish(True)
            await window.observe("reopen accepts a fresh list", mechanismSummary=r"红方前哨阵地\s+-1 秒")
            await command("set_current_robot", robot_id=103)
            await save(IDS, SECONDS)
            await window.observe("red seat hides blue samples", mechanismStatus="等待本机器人身份", mechanismSummary="^$")

        async with window_for(103) as window:
            await window.observe("blue seat keeps both named entities and relative directions",
                                 identityValue="ID 103 ·", mechanismStatus="已收到", mechanismSummary=DISPLAY)

    for robot, sessions in [("3", 2), ("103", 1)]:
        client = [p for p in packets if p["clientId"] == robot]
        subscriptions = [tuple(pair) for p in client if p["kind"] == "subscribe" for pair in p["topics"]]
        require(sorted(subscriptions) == sorted([(t, 1) for t in INFANTRY_TOPICS] * sessions), f"Unexpected subscriptions for {robot}")
        require(not any(p["kind"] == "client-publish" for p in client), f"Infantry seat {robot} published")
    publications = [p for p in packets if p["kind"] == "client-publish" and p["topic"] == TOPIC]
    require(publications and all(p["qos"] == 1 for p in publications), "Wrong simulator QoS")
    with exclusive_udp(udp):
        pass
    return {"periodsSeconds": periods, "qtSessions": 3, "clientBusinessPublishes": 0}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    parser.add_argument("--browser", action="store_true", help="Edit the actual simulator form in Edge")
    args = parser.parse_args()
    evidence = ROOT / "logs" / datetime.now().strftime("check-mechanism-%Y%m%d-%H%M%S-%f")
    evidence.mkdir(parents=True)
    print(f"AT-024 evidence: {evidence}", flush=True)
    logging.basicConfig(level=logging.ERROR)
    result = {"passed": False, "browser": args.browser, "configuration": args.configuration}
    try:
        result.update(asyncio.run(verify(args.configuration, evidence, args.browser)))
        result["passed"] = True
        print("PASS: ordered mechanism timers, broker capture, red and blue production windows.")
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"], file=sys.stderr)
    json_file(evidence / "summary.json", result)
    raise SystemExit(0 if result["passed"] else 1)
