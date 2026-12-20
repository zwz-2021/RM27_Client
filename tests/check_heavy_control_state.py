"""AT-012/035/037/038. Heavy match prerequisites in both normal Qt windows."""
import argparse
from functools import partial

from check_heavy_seat import IDENTITY, check_connection, verify
from check_hevc_decode import json_file
from check_mqtt_receive import require
from check_robot_injury import until_packets
from check_udp_receive import open_window
from simulator_publications import run_publication_check
from static_limits import STATIC


# Communication §2.2.3. Fields 1, 5 and 8 are round, stage and pause.
GAME = "GameStatus"
PLAYING = "080128044000"
ROUND_ONE = "第 1 局比赛中.*发送未开放"
ROUND_TWO = "第 2 局比赛中.*发送未开放"
COUNTDOWN = "五秒倒计时.*控制受限"
NO_ID = "等待.*身份"
NO_GAME = "尚未收到本会话的数据"
STAGES = (
    ("explicit stage zero", "080128004000", "未开始"),
    ("preparation", "080128014000", "准备阶段"),
    ("self-check", "080128024000", "十五秒自检"),
    ("countdown", "080128034000", COUNTDOWN),
    ("playing", PLAYING, ROUND_ONE),
    ("settlement", "080128054000", "结算"),
    ("missing stage", "08014000", "未提供比赛阶段"),
    ("unknown stage", "080128634000", "未知阶段 99"),
    ("missing round", "28044000", "等待有效局号"),
    ("missing pause", "08012804", "未提供暂停状态"),
    ("zero round", "080028044000", "等待有效局号"),
    ("paused", "080128044001", "比赛已暂停"),
    ("resumed", PLAYING, ROUND_ONE),
)


async def check_control(directory, configuration, robot, broker, port, packets):
    directory.mkdir()
    title = f"RM27 {directory.parent.name} {robot}"
    config = directory / "heavy.json"
    json_file(config, {"mode": "simulation", "seat": "heavy", "window": {"title": title},
                       "mqtt": {"host": "127.0.0.1", "port": port, "robotId": robot}})
    client_id = str(robot)
    identity = f"^ID {robot} · 重装$"
    start = len(packets)

    async def inject(topic, wire):
        offset = len(packets)
        await broker.internal_message_broadcast(topic, bytes.fromhex(wire), qos=0)
        await until_packets(packets, offset, topic, lambda raw: raw == wire, client_id=client_id)

    async with open_window(config, title, configuration) as window:
        async def observe(label, state, *, connection="订阅就绪", **patterns):
            await window.observe(label, connectionValue=f"^{connection}$", heavyControlLabel=state,
                                 seatLabel="^本地席位 · 重装（只读）$", **patterns)

        await observe("new connection", NO_ID, identityValue="^—$", gameSummary=NO_GAME)
        # Rules §6.5. The countdown restriction is visible without ID, round or pause.
        await inject(GAME, "2803")
        await observe("countdown before identity", COUNTDOWN, identityValue="^—$")
        await window.action("captureHeavy")
        require((directory / "heavy.png").stat().st_size > 0, "missing countdown capture")
        await inject(GAME, PLAYING)
        await observe("game alone cannot bind", NO_ID, gameSummary="局号 1 /")
        await inject(STATIC, IDENTITY[robot][:-2] + "03")
        await observe("P-003 keeps the matching ID", ROUND_ONE, identityValue=identity,
                      staticSummary=r"类型原值 3[\s\S]*ID 与类型不一致")

        for label, wire, state in STAGES:
            await inject(STATIC, IDENTITY[robot])
            await inject(GAME, wire)
            await observe(label, state, identityValue=identity)

        await inject(GAME, "0802280440")  # Truncated pause in a purported new round.
        await observe("bad game preserves previous round", ROUND_ONE, gameSummary="局号 1 /",
                      diagnosticLabel="GameStatus.*坏包")
        await observe("game expires first", "比赛状态已过期", identityValue=identity)
        await observe("identity expires", "身份已过期", identityValue="^—$")
        await inject(GAME, "080228044000")
        await observe("new round cannot refresh identity", "身份已过期", gameSummary="局号 2 /")
        await inject(STATIC, IDENTITY[robot])
        await observe("identity restored", ROUND_TWO, identityValue=identity)
        await inject(GAME, PLAYING)
        await observe("authoritative return to round one", ROUND_ONE, gameSummary="局号 1 /")
        await inject(STATIC, IDENTITY[102 - robot])
        await observe("opposite team revokes match", NO_ID, identityValue="^—$")
        await inject(STATIC, IDENTITY[robot])
        await inject(GAME, "080228044000")
        await observe("new round before disconnect", ROUND_TWO, identityValue=identity)

        await broker._sessions[client_id][1].writer.close()
        await observe("reconnect clears both samples", NO_ID, identityValue="^—$", gameSummary=NO_GAME)
        await inject(STATIC, IDENTITY[robot])
        await observe("identity alone after reconnect", "等待比赛状态", identityValue=identity)
        await inject(GAME, PLAYING)
        await observe("new samples after reconnect", ROUND_ONE, identityValue=identity)
        await window.action("competitionActionButton")
        await observe("match does not enable actions", ROUND_ONE, actionFeedbackLabel="重装席.*尚未开放")
        await window.action("stopButton")
        await observe("stopped", "已停止", connection="已停止", identityValue="^—$", gameSummary=NO_GAME)

    rows = packets[start:]
    starts = [i for i, row in enumerate(rows) if row["kind"] == "connect"]
    require(len(starts) == 2 and starts[0] == 0, f"{client_id}: expected one reconnect")
    check_connection(rows[:starts[1]], client_id)
    check_connection(rows[starts[1]:], client_id)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    run_publication_check("AT-012/035/037/038", "heavy-control-state",
                          partial(verify, exercise=check_control, **vars(parser.parse_args())))
