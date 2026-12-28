"""AT-002/008/009/010/011/012/013/014/050/051. Read-only commander windows use the red and blue aerial IDs."""
import argparse
import asyncio
from functools import partial

from check_heavy_seat import EMPTY, check_connection, verify
from check_hevc_decode import json_file
from check_link_snapshot import save_snapshot
from check_mqtt_receive import COMMANDER_TOPICS, require
from check_robot_injury import until_packets
from check_udp_receive import exclusive_udp, open_window
from simulator_publications import run_publication_check
from static_limits import DYNAMIC, STATIC


# RobotStaticStatus fields 4 and 5. The commander seat follows the aerial ID.
IDENTITY = {6: "20062806", 106: "206a2806"}
SENTRY = "SentryStatusSync"
RESULT = "SentryCtrlResult"
DART = "DartSelectTargetStatusSync"


async def check_commander_snapshots(window, directory, title, robot, inject):
    sending = True

    async def feed():
        # Keep the identity fresh while both the periodic and triggered topics fall silent.
        await inject(STATIC, IDENTITY[robot])
        await inject(RESULT, "080810ffffffff0f")
        while True:
            if sending:
                await inject(SENTRY, "08ffffffff0f10001801")
                await inject(DART, "08feffffff0f10fdffffff0f")
            await asyncio.sleep(1)
            await inject(STATIC, IDENTITY[robot])

    def validate(snapshot, raw, window_title):
        require(set(snapshot["mqtt"]["topics"]) == COMMANDER_TOPICS, "unexpected commander diagnostic topics")
        require(snapshot["session"]["seat"] == "commander" and len(raw) <= 32 * 1024,
                "unexpected snapshot seat or size")
        for key in ("posture_id", "is_weakened", "is_powered", "4294967295", "command_id", "result_code",
                    "target_id", '"open"', "4294967294", "4294967293", "127.0.0.1", window_title):
            require(key.encode() not in raw, f"private field {key} in commander diagnostics")

    async def save(label, received, stale):
        await window.action("overviewTab")
        await window.observe(label, SentryStatusSyncStatus=f"^{label}$",
                             DartSelectTargetStatusSyncStatus=f"^{label}$",
                             SentryCtrlResultStatus="^已收到$" if received else "^未收到$")
        await window.action("diagnosticsTab")
        name = "sentry-" + ("stale" if stale else "fresh" if received else "missing")
        saved = await save_snapshot(window, directory, title, name, validate=validate)
        require(saved["mqtt"]["topics"][SENTRY] == {"received": received, "stale": stale},
                f"{label}: sentry flags disagree with the window")
        require(saved["mqtt"]["topics"][DART] == {"received": received, "stale": stale},
                f"{label}: dart flags disagree with the window or include private fields")
        require(saved["mqtt"]["topics"][RESULT] == {"received": received, "stale": False if received else None},
                f"{label}: result was lost, marked stale or exported extra fields")

    await save("未收到", False, None)
    async with asyncio.TaskGroup() as group:
        task = group.create_task(feed())
        await save("已收到", True, False)
        sending = False
        await save("已过期", True, True)
        task.cancel()


async def check_seat(directory, configuration, robot, broker, port, packets):
    directory.mkdir()
    client_id = str(robot)
    title = f"RM27 {directory.parent.name} {robot}"
    config = directory / "commander.json"
    with exclusive_udp(0) as reservation:
        udp = reservation.getsockname()[1]
    json_file(config, {"mode": "simulation", "seat": "commander", "window": {"title": title},
                       "mqtt": {"host": "127.0.0.1", "port": port, "robotId": robot},
                       "video": {"bindAddress": "127.0.0.1", "port": udp}})
    original = config.read_bytes()
    start = len(packets)
    identity = f"^ID {robot} · 空中$"
    async with open_window(config, title, configuration) as window:
        async def observe(label, *, connection="订阅就绪", **patterns):
            view = await window.observe(label, connectionValue=f"^{connection}$",
                                        seatLabel="^本地席位 · 指挥（只读）$", **patterns)
            exposed = {"heavyControlLabel", "receiverRobotBox", "saveReceiverButton", "videoPreviewStatus"} & view.keys()
            require(not exposed, f"{label}: unexpected commander controls {exposed}")
            return view

        async def inject(topic, wire):
            offset = len(packets)
            await broker.internal_message_broadcast(topic, bytes.fromhex(wire), qos=0)
            await until_packets(packets, offset, topic, lambda raw: raw == wire, client_id=client_id)

        async def bind(label, wire, hp):
            # HP 444 without a bound identity must never populate the next binding.
            await inject(DYNAMIC, "08bc03")
            await inject(STATIC, IDENTITY[robot])
            await observe(label + " waits for own HP", identityValue=identity, staticSummary=r"类型原值 6\b",
                          healthValue=EMPTY["healthValue"], dynamicSummary=EMPTY["dynamicSummary"])
            await inject(DYNAMIC, wire)
            await observe(label, identityValue=identity, healthValue=f"^{hp}$")

        await observe("initial subscription", **EMPTY)
        with exclusive_udp(udp):
            await bind("matching aerial identity", "08c102", 321)
        await window.action("competitionActionButton")
        await observe("read-only button", actionFeedbackLabel="指挥席.*尚未开放")
        await window.action("captureCommander")
        require((directory / "commander.png").stat().st_size > 0, "missing commander capture")

        await check_commander_snapshots(window, directory, title, robot, inject)
        info = await window.observe(
            "commander source guidance",
            sourceDescription=r"指挥（只读）.*F6[\s\S]*红方编号 6，蓝方编号 106",
        )
        require("步兵" not in info["sourceDescription"], "diagnostics suggested an infantry profile")
        await window.action("overviewTab")

        await inject(STATIC, IDENTITY[robot][:-2] + "07")
        await observe("ID overrides sentry type", identityValue=identity,
                      staticSummary=r"类型原值 7[\s\S]*ID 与类型不一致")
        other = 112 - robot
        # Each mismatch must clear a populated seat, even when the type still matches.
        for wrong, received, wire, hp in (
            ("2806", "未提供", "08c202", 322),
            ("20072807", 7, "08c302", 323),
            ("206b2807", 107, "08c402", 324),
            (IDENTITY[other], other, "08c502", 325),
        ):
            await inject(STATIC, wrong)
            await observe(f"reject {received}", **EMPTY, diagnosticLabel=f"配置机器人 {robot}，收到 {received}；")
            await bind(f"recovery after {received}", wire, hp)

        await inject(STATIC, IDENTITY[robot])
        await inject(RESULT, "08071000")
        await inject(DART, "08051002")
        await observe("commander reports before reconnect", SentryCtrlResultStatus="^已收到$",
                      DartSelectTargetStatusSyncStatus="^已收到$")
        await broker._sessions[client_id][1].writer.close()
        fresh = await observe("reconnected without stale samples", SentryStatusSyncStatus="^未收到$",
                              SentryCtrlResultStatus="^未收到$", DartSelectTargetStatusSyncStatus="^未收到$", **EMPTY)
        require(not fresh.get("actionFeedbackLabel"), "old action feedback survived reconnect")
        with exclusive_udp(udp):
            await bind("new session", "08c602", 326)
        await window.action("actionShortcut")
        await observe("read-only F6 after reconnect", actionFeedbackLabel="指挥席.*尚未开放")
        # Driving F6 can take most of the 3 s identity lifetime on a busy desktop.
        await inject(STATIC, IDENTITY[robot])
        await inject(RESULT, "")
        await inject(DART, "")
        await observe("empty reports before stop", SentryCtrlResultStatus="^已收到$",
                      DartSelectTargetStatusSyncStatus="^已收到$")
        await window.action("stopButton")
        await observe("stop clears samples", connection="已停止", SentryCtrlResultStatus="^未收到$",
                      DartSelectTargetStatusSyncStatus="^未收到$", **EMPTY)

    require(config.read_bytes() == original, "commander configuration changed")
    with exclusive_udp(udp):
        pass
    rows = packets[start:]
    starts = [i for i, row in enumerate(rows) if row["kind"] == "connect"]
    require(len(starts) == 2 and starts[0] == 0, f"{client_id}: expected one reconnect")
    check_connection(rows[:starts[1]], client_id, COMMANDER_TOPICS)
    check_connection(rows[starts[1]:], client_id, COMMANDER_TOPICS)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    run_publication_check("AT-002/008/009/010/011/012/013/014/050/051", "commander-seat",
                          partial(verify, exercise=check_seat, seats=IDENTITY, topics=COMMANDER_TOPICS,
                                  **vars(parser.parse_args())))
