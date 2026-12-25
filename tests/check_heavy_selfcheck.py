"""AT-008/010/013/014/021/057/060/067/080. Heavy local reception in both real Qt windows."""
import argparse
import asyncio
from contextlib import AsyncExitStack
from functools import partial
import json
import shutil
import uuid

from check_heavy_seat import IDENTITY
from check_mqtt_receive import HEAVY_TOPICS, require
from check_robot_module_status import FIELDS, GROUND
from check_rune_receive import dump
from check_sentry_status_panel import feed
from check_udp_receive import exclusive_udp, open_window
from live_udp import live_udp_port
from simulator_publications import run_publication_check
from static_limits import STATIC, check_closed


MODULE = "RobotModuleStatus"
# Communication §2.2.12 and fabrication table 3-3. An invalid installation
# on 17 mm is out of scope. Only field 11 describes installation permission.
ONLINE = "0801100118012002280130013801400148015001"
DENIED, GRANTED = ONLINE + "5800", ONLINE + "5801"
MIXED = "0800100118012002280230014001480150015801"  # Power offline, 42 mm invalid, armor absent.
BAD = "28005802"  # Bad permission must also discard the new 42 mm status.
UNVERIFIED = ("controller", "authorization", "physical_installation", "official_video", "field_conditions")
WAIT = dict(selfcheck_identity="：未收到", selfcheck_modules="：未收到", selfcheck_module_modular_42mm="：未收到")
READY = dict(selfcheck_identity="：就绪", selfcheck_modules="：就绪.*10 个适用字段",
             selfcheck_module_small_shooter="：不适用",
             **{"selfcheck_module_" + field: "：就绪.*在线（1）" for field in GROUND})
SUMMARY = "就绪 12 项 · 待处理 0 项 · 不适用 1 项 · 未验证 5 项 · 已收到权限值 1 项"


async def check(window, label, *, mqtt="就绪", summary="", **expected):
    view = await window.observe(label, selfcheck_heading="^重装本机接收自检$",
                                selfcheck_mqtt="：" + mqtt, selfCheckSummary="^" + summary + ".*不代表比赛合格",
                                **{"selfcheck_" + name: "：未验证" for name in UNVERIFIED}, **expected)
    keys = {key for key in view if key.startswith("selfcheck_")}
    wanted = {"selfcheck_" + field for field in ("heading", "mqtt", "identity", "modules", *UNVERIFIED)}
    wanted.update("selfcheck_module_" + field for field in FIELDS)
    require(keys == wanted, f"{label}: wrong self-check rows {keys ^ wanted}")
    require("外部控制器" in view["selfcheck_controller"] and "尚未接入视频" in view["selfcheck_official_video"],
            f"{label}: missing hardware limitations")


async def capture(window, name):
    await window.action("captureDiagnostics")
    picture = window.evidence / "udp-silence.png"
    require(picture.stat().st_size > 0, f"{name}: no capture")
    shutil.copyfile(picture, window.evidence / (name + ".png"))


async def exercise(window, robot, send):
    identity = IDENTITY[robot]
    await check(window, "subscriptions alone", **WAIT)
    await send(MODULE, GRANTED)
    await send(STATIC, identity[:-2] + "03")
    await check(window, "matching ID overrides type without reviving unbound data",
                selfcheck_identity=f"：就绪.*ID {robot}；", selfcheck_modules="：未收到.*10 个",
                selfcheck_module_small_shooter="：不适用", selfcheck_module_big_shooter="：未收到",
                selfcheck_module_modular_42mm="：未收到")
    await send(MODULE, DENIED)
    await check(window, "permission zero with online speed sensor", summary=SUMMARY, **READY,
                selfcheck_module_modular_42mm="：已收到.*未拥有安装权限（0）")
    await capture(window, "permission-zero")
    await send(STATIC, identity)
    await send(MODULE, GRANTED)
    await check(window, "grant is not installation", summary=SUMMARY, **READY,
                selfcheck_module_modular_42mm="：已收到.*拥有安装权限（1）.*实际安装结果需另行确认")
    await send(MODULE, BAD)
    await check(window, "reject invalid permission atomically", summary=SUMMARY, **READY,
                recentDiagnostic="RobotModuleStatus.*坏包.*42mm 安装权限", selfcheck_module_modular_42mm="：已收到.*拥有安装权限（1）")
    await send(MODULE, MIXED)
    await check(window, "independent module failures and omitted armor",
                summary="就绪 8 项 · 待处理 4 项 · 不适用 1 项 · 未验证 5 项 · 已收到权限值 1 项",
                selfcheck_modules="：异常.*2 个", selfcheck_module_small_shooter="：不适用",
                selfcheck_module_big_shooter="：异常.*安装不规范", selfcheck_module_power_manager="：异常.*离线（0）",
                selfcheck_module_armor="：未收到", selfcheck_module_modular_42mm="：已收到.*拥有安装权限（1）")
    await capture(window, "mixed")
    await send(STATIC, identity)
    await send(MODULE, ONLINE)
    await check(window, "missing permission is not a denial", selfcheck_modules="：未收到.*1 个",
                selfcheck_module_big_shooter="：就绪", selfcheck_module_modular_42mm="：未收到.*无法判断是否有安装权限")
    await send(MODULE, "")
    await check(window, "empty report replaces all fields", selfcheck_modules="：未收到.*10 个",
                selfcheck_module_big_shooter="：未收到")
    await send(MODULE, DENIED)
    await check(window, "before silence", summary=SUMMARY, **READY)

    async def renew_identity():
        while True:
            await send(STATIC, identity)
            await asyncio.sleep(1)

    async with asyncio.TaskGroup() as group:
        heartbeat = group.create_task(renew_identity())
        await check(window, "only module reports expire", selfcheck_identity="：就绪", selfcheck_modules="：过期",
                    selfcheck_module_modular_42mm="：过期.*上次权限值", selfcheck_module_small_shooter="：不适用")
        heartbeat.cancel()
    await send(STATIC, identity)
    await send(MODULE, GRANTED)
    await check(window, "module recovery", summary=SUMMARY, **READY)
    await check(window, "identity expires", selfcheck_identity="：过期", selfcheck_modules="：过期",
                selfcheck_module_big_shooter="：过期")
    other = 102 - robot
    await send(STATIC, IDENTITY[other])
    await check(window, "wrong team", selfcheck_identity=f"：异常.*静态报文 ID {other}；", selfcheck_modules="：异常")
    await send(STATIC, "2801")
    await check(window, "missing ID", selfcheck_identity="：异常.*静态报文 ID 未提供", selfcheck_modules="：异常")
    await send(STATIC, identity)
    await check(window, "fresh identity requires new data", selfcheck_modules="：未收到")
    await send(MODULE, GRANTED)
    await check(window, "fresh before disconnect", summary=SUMMARY, **READY)


async def check_seat(folder, configuration, robot, width):
    folder.mkdir()
    title = "RM27 heavy self-check " + uuid.uuid4().hex
    config = folder / "heavy.json"
    stream = partial(feed, folder, robot, topic=MODULE, topics=HEAVY_TOPICS)
    async with AsyncExitStack() as resources, AsyncExitStack() as initial:
        udp = resources.enter_context(live_udp_port())
        port, send = await initial.enter_async_context(stream("initial"))
        dump(config, {"mode": "simulation", "seat": "heavy", "window": {"title": title, "width": width, "height": 900},
                      "mqtt": {"host": "127.0.0.1", "port": port, "robotId": robot},
                      "video": {"bindAddress": "127.0.0.1", "port": udp}})
        original = config.read_bytes()
        async with open_window(config, title, configuration) as window:
            await window.observe("connected heavy seat", connectionValue="^订阅就绪$", seatLabel="重装（只读）")
            with exclusive_udp(udp):
                pass
            await window.action("diagnosticsTab")
            await exercise(window, robot, send)
            await initial.aclose()
            await check(window, "link failure clears reports", mqtt="异常", **WAIT)
            async with stream("recovery", port) as (_, resumed):
                await check(window, "resubscription requires new data", **WAIT)
                await resumed(STATIC, IDENTITY[robot])
                await check(window, "identity only", selfcheck_identity="：就绪", selfcheck_modules="：未收到")
                await resumed(MODULE, DENIED)
                await check(window, "new report on second connection", summary=SUMMARY, **READY,
                            selfcheck_module_modular_42mm="：已收到.*未拥有安装权限（0）")
                await window.action("overviewTab")
                await window.action("competitionActionButton")
                await window.observe("still read-only", actionFeedbackLabel="重装席.*尚未开放")
                await window.action("stopButton")
                await window.observe("stop button", connectionValue="^已停止$")
                await window.action("diagnosticsTab")
                await check(window, "stop clears self-check", mqtt="已停止", selfcheck_identity="：已停止",
                            selfcheck_modules="：已停止", selfcheck_module_modular_42mm="：已停止")
    check_closed(port)
    require(original == config.read_bytes(), "heavy configuration changed")
    checks = [json.loads((folder / f"{name}-checks.json").read_bytes()) for name in ("initial", "recovery")]
    return dict(delivered=sum(c["delivered"] for c in checks),
                observations=len((folder / "window.jsonl").read_bytes().splitlines()),
                connections=len(checks), releasedMqttPort=port, releasedUdpPort=udp)


async def verify(folder, *, configuration, window_width):
    seats = {}
    for robot in IDENTITY:
        seats[str(robot)] = await check_seat(folder / str(robot), configuration, robot, window_width)
    return dict(passed=True, seats=seats, configuration=configuration, windowWidth=window_width, clientBusinessPublishes=0)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    parser.add_argument("--window-width", type=int, default=1160)
    run_publication_check("AT-008/010/013/014/021/057/060/067/080", "heavy-selfcheck",
                          partial(verify, **vars(parser.parse_args())))
