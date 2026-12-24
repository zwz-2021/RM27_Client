"""AT-002/008/009/010/011/012/013/014/047/060. Read-only heavy windows and core diagnostics."""
import argparse
import asyncio
from contextlib import AsyncExitStack
from functools import partial

from amqtt.broker import Broker

from check_hevc_decode import json_file
from check_link_snapshot import save_snapshot
from check_mqtt_receive import HEAVY_TOPICS, RecoveryPacketLog, require
from check_robot_injury import until_packets
from check_udp_receive import exclusive_udp, open_window
from simulator_publications import run_publication_check
from static_limits import DYNAMIC, STATIC, check_closed


# Communication §2.2.10 fields 4 and 5. Both identities have the same type.
IDENTITY = {1: "20012801", 101: "20652801"}
EMPTY = {"identityValue": "^—$", "healthValue": "^—$", "dynamicSummary": "尚未收到本会话的数据"}
CORE = "TechCoreMotionStateSync"
# §2.2.22. Distinct uint32 values from 4294967295 down to 4294967288 make leaks identifiable.
CORE_WIRE = ("08ffffffff0f10feffffff0f18fdffffff0f20fcffffff0f"
             "28fbffffff0f30faffffff0f38f9ffffff0f40f8ffffff0f")
CORE_FIELDS = ("maximum_difficulty_level", "basic_state", "putin_state", "move_state",
               "rotate_state", "enemy_core_status", "remain_time_all", "remain_time_step")


def check_connection(rows, client_id, topics=HEAVY_TOPICS):
    require(rows and rows[0]["kind"] == "connect" and rows[0]["cleanSession"],
            f"{client_id}: expected a clean CONNECT")
    require(all(r["clientId"] == client_id for r in rows), f"{client_id}: unexpected MQTT identity")
    requests = [r for r in rows if r["kind"] == "subscribe"]
    actual = [tuple(pair) for r in requests for pair in r["topics"]]
    require(sorted(actual) == sorted((topic, 1) for topic in topics), f"{client_id}: subscriptions {actual}")
    acks = [r for r in rows if r["kind"] == "suback"]
    require(len(acks) == len(requests), f"{client_id}: unexpected SUBACK count")
    for request in requests:
        matches = [r for r in acks if r["id"] == request["id"] and r["at"] >= request["at"]]
        require(len(matches) == 1 and matches[0]["codes"] == [1] * len(request["topics"]),
                f"{client_id}: failed acknowledgement for {request}")


async def check_core_snapshots(window, directory, title, robot, inject):
    sending = False

    async def feed():
        # Only core data should expire while the matching identity keeps arriving.
        while True:
            await inject(STATIC, IDENTITY[robot])
            if sending:
                await inject(CORE, CORE_WIRE)
            await asyncio.sleep(1)

    def validate(snapshot, raw, window_title):
        topics = snapshot["mqtt"]["topics"]
        require(set(topics) == HEAVY_TOPICS, "unexpected heavy diagnostic topics")
        require(snapshot["session"]["seat"] == "heavy" and len(raw) <= 32 * 1024,
                "unexpected snapshot seat or size")
        require(topics[STATIC] == {"received": True, "stale": False}, "lost current heavy identity")
        for key in (*CORE_FIELDS, *(str(2**32 - i) for i in range(1, 9)), CORE_WIRE, "127.0.0.1", window_title):
            require(key.encode() not in raw, f"private field {key} in heavy diagnostics")

    async def save(name, label, received, stale):
        await window.action("overviewTab")
        await window.observe(name, identityValue=f"^ID {robot} · 重装$", TechCoreMotionStateSyncStatus=f"^{label}$")
        await window.action("diagnosticsTab")
        saved = await save_snapshot(window, directory, title, name, validate=validate)
        flags = saved["mqtt"]["topics"][CORE]
        require(set(flags) == {"received", "stale"} and flags["received"] is received and flags["stale"] is stale,
                f"{name}: core diagnostics disagree with the window or include private fields")

    async with asyncio.TaskGroup() as group:
        task = group.create_task(feed())
        await save("core-missing", "未收到", False, None)
        sending = True
        await save("core-received", "已收到", True, False)
        sending = False
        await save("core-stale", "已过期", True, True)
        task.cancel()
    await window.action("overviewTab")


async def check_seat(directory, configuration, robot, broker, port, packets):
    client_id = str(robot)
    directory.mkdir()
    title = f"RM27 {directory.parent.name} {robot}"
    config = directory / "heavy.json"
    with exclusive_udp(0) as reservation:
        udp = reservation.getsockname()[1]
    json_file(config, {"mode": "simulation", "seat": "heavy", "window": {"title": title},
                       "mqtt": {"host": "127.0.0.1", "port": port, "robotId": robot},
                       "video": {"bindAddress": "127.0.0.1", "port": udp}})
    original = config.read_bytes()
    start = len(packets)
    async with open_window(config, title, configuration) as window:
        async def observe(label, *, connection="订阅就绪", **patterns):
            view = await window.observe(label, connectionValue=f"^{connection}$",
                                        seatLabel="^本地席位 · 重装（只读）$", **patterns)
            require("receiverRobotBox" not in view and "saveReceiverButton" not in view,
                    f"{label}: infantry editor exposed on heavy seat")
            return view

        async def inject(topic, wire):
            offset = len(packets)
            await broker.internal_message_broadcast(topic, bytes.fromhex(wire), qos=0)
            await until_packets(packets, offset, topic, lambda raw: raw == wire, client_id=client_id)

        async def bind(label, wire, hp):
            # The unbound HP 444 must not be held for the next matching identity.
            await inject(DYNAMIC, "08bc03")
            await inject(STATIC, IDENTITY[robot])
            await observe(label + " waits for fresh HP", identityValue=f"^ID {robot} · 重装$",
                          staticSummary=r"类型原值 1\b", healthValue="^—$", dynamicSummary=EMPTY["dynamicSummary"],
                          TechCoreMotionStateSyncStatus="^未收到$")
            await inject(DYNAMIC, wire)
            await observe(label, identityValue=f"^ID {robot} · 重装$", healthValue=f"^{hp}$")

        await observe("initial subscription", TechCoreMotionStateSyncStatus="^未收到$", **EMPTY)
        await bind("matching static report", "08c102", 321)
        await window.action("competitionActionButton")
        await observe("read-only operation", actionFeedbackLabel="重装席.*尚未开放")
        await window.action("captureHeavy")
        require((directory / "heavy.png").stat().st_size > 0, "missing heavy workbench capture")

        await check_core_snapshots(window, directory, title, robot, inject)
        await inject(STATIC, IDENTITY[robot][:-2] + "03")
        await inject(CORE, "3800")
        await observe("ID takes precedence over mismatched type", identityValue=f"^ID {robot} · 重装$",
                      staticSummary=r"类型原值 3[\s\S]*ID 与类型不一致", TechCoreMotionStateSyncStatus="^已收到$")
        await inject(STATIC, "2801")
        await observe("type alone cannot bind the seat", **EMPTY, diagnosticLabel="收到 未提供",
                      TechCoreMotionStateSyncStatus="^未收到$")

        other = 102 - robot
        await inject(STATIC, IDENTITY[other])
        await observe("opposite team clears identity and HP", **EMPTY,
                      diagnosticLabel=f"配置机器人 {robot}，收到 {other}；")
        await inject(CORE, CORE_WIRE)
        await bind("matching identity restored", "08c202", 322)

        await inject(CORE, "4000")
        await observe("core report before reconnect", TechCoreMotionStateSyncStatus="^已收到$")
        await broker._sessions[client_id][1].writer.close()
        fresh = await observe("reconnected without stale samples", TechCoreMotionStateSyncStatus="^未收到$", **EMPTY)
        require(not fresh.get("actionFeedbackLabel"), "old action feedback survived reconnect")
        await bind("new session", "08c302", 323)
        await window.action("actionShortcut")
        await observe("read-only F6 after reconnect", actionFeedbackLabel="重装席.*尚未开放")
        await inject(STATIC, IDENTITY[robot])
        await inject(CORE, "")
        await observe("empty core report before stop", TechCoreMotionStateSyncStatus="^已收到$")
        await window.action("stopButton")
        await observe("stop clears samples", connection="已停止", TechCoreMotionStateSyncStatus="^未收到$", **EMPTY)

    require(config.read_bytes() == original, "heavy configuration changed")
    with exclusive_udp(udp):
        pass
    rows = packets[start:]
    starts = [i for i, r in enumerate(rows) if r["kind"] == "connect"]
    require(len(starts) == 2 and starts[0] == 0, f"{client_id}: expected one reconnect")
    check_connection(rows[:starts[1]], client_id)
    check_connection(rows[starts[1]:], client_id)


async def verify(directory, *, configuration, exercise=check_seat, seats=IDENTITY, topics=HEAVY_TOPICS):
    broker = Broker({"listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                     "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                                 f"{RecoveryPacketLog.__module__}.RecoveryPacketLog": {}}})
    async with AsyncExitStack() as services:
        await broker.start()
        packets = broker.plugins_manager.get_plugin("RecoveryPacketLog").packets
        services.callback(json_file, directory / "broker.json", packets)
        services.push_async_callback(broker.shutdown)
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        for robot in seats:
            await exercise(directory / str(robot), configuration, robot, broker, port, packets)
    check_closed(port)
    require(not any(r["kind"] == "client-publish" for r in packets), "read-only client published business data")
    return dict(passed=True, configuration=configuration, seats=list(seats), qtConnections=2 * len(seats),
                subscriptionsPerConnection=len(topics), clientBusinessPublishes=0, closedPorts=[port])


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    run_publication_check("AT-002/008/009/010/011/012/013/014/047/060", "heavy-seat",
                          partial(verify, **vars(parser.parse_args())))
