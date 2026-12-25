"""AT-008/010/013/014/021/057/060/067/080. Commander reception under both aerial IDs."""
import asyncio

from check_commander_seat import IDENTITY
from check_mqtt_receive import COMMANDER_TOPICS
from check_robot_module_status import AERIAL, FIELDS
from seat_selfcheck import MODULE, SeatCheck, capture, renew_identity
from static_limits import STATIC


# Communication §2.2.12: fields 1, 8 and 10. Fabrication table 3-3: neither
# faults on other roles nor a granted heavy installation right count here.
ONLINE = "080140015001"
OTHER_ROLES = "08011002180220022802300238024001480250015801"
BAD = "080040035001"  # Invalid video value must also discard the new power status.
MIXED = "08004002"  # Power offline, video incorrectly installed, main controller omitted.
INAPPLICABLE = {"selfcheck_module_" + field: "：不适用" for field in FIELDS if field not in AERIAL}
WAIT = dict(selfcheck_identity="：未收到", selfcheck_modules="：未收到", selfcheck_module_video_transmission="：未收到")
READY = dict(selfcheck_identity="：就绪", selfcheck_modules="：就绪.*3 个适用字段", **INAPPLICABLE,
             **{"selfcheck_module_" + field: "：就绪.*在线（1）" for field in AERIAL})
SUMMARY = "就绪 6 项 · 待处理 0 项 · 不适用 8 项 · 未验证 5 项。"
COMMANDER = SeatCheck(seat="commander", name="指挥", identities=IDENTITY, topics=COMMANDER_TOPICS,
                      controller_hint="指挥席只读", waiting=WAIT, recovery_packet=ONLINE,
                      recovered=dict(summary=SUMMARY, **READY))
check = COMMANDER.check


async def exercise(window, robot, send):
    identity = IDENTITY[robot]
    await check(window, "subscriptions alone", **WAIT)
    await send(MODULE, ONLINE)
    await send(STATIC, identity[:-2] + "07")
    await check(window, "aerial ID overrides sentry type without restoring unbound data",
                selfcheck_identity=f"：就绪.*ID {robot}；", selfcheck_modules="：未收到.*3 个",
                selfcheck_module_video_transmission="：未收到", **INAPPLICABLE)
    await send(MODULE, OTHER_ROLES)
    await check(window, "other roles do not affect coverage", summary=SUMMARY, **READY)
    await capture(window, "online")
    await send(STATIC, identity)
    await send(MODULE, BAD)
    await check(window, "reject invalid video status atomically", summary=SUMMARY, **READY,
                recentDiagnostic="RobotModuleStatus.*坏包.*模块状态必须为 0、1 或 2")
    await send(MODULE, MIXED)
    await check(window, "independent failures and missing main controller",
                summary="就绪 2 项 · 待处理 4 项 · 不适用 8 项 · 未验证 5 项。",
                selfcheck_modules="：异常.*2 个", selfcheck_module_power_manager="：异常.*离线（0）",
                selfcheck_module_video_transmission="：异常.*安装不规范", selfcheck_module_main_controller="：未收到",
                **INAPPLICABLE)
    await capture(window, "mixed")
    await send(STATIC, identity)
    await send(MODULE, "08014001")
    await check(window, "missing main controller", selfcheck_modules="：未收到.*1 个",
                selfcheck_module_main_controller="：未收到", selfcheck_module_video_transmission="：就绪",
                selfcheck_module_power_manager="：就绪", **INAPPLICABLE)
    await send(MODULE, "")
    await check(window, "empty report replaces the entire sample", selfcheck_modules="：未收到.*3 个",
                **{"selfcheck_module_" + field: "：未收到" for field in AERIAL}, **INAPPLICABLE)
    await send(MODULE, ONLINE)
    await check(window, "three fields suffice", summary=SUMMARY, **READY)
    async with asyncio.TaskGroup() as group:
        heartbeat = group.create_task(renew_identity(send, identity))
        await check(window, "only modules expire", selfcheck_identity="：就绪", selfcheck_modules="：过期",
                    **{"selfcheck_module_" + field: "：过期" for field in AERIAL}, **INAPPLICABLE)
        heartbeat.cancel()
    await send(STATIC, identity)
    await send(MODULE, ONLINE)
    await check(window, "new module report", summary=SUMMARY, **READY)
    await check(window, "identity expires", selfcheck_identity="：过期", selfcheck_modules="：过期",
                selfcheck_module_video_transmission="：过期")

    # P-007: a peer aerial ID, a sentry ID or a legacy player ID must not
    # identify the local robot, even when the reported type remains aerial.
    for wrong in (112 - robot, robot + 1, 46 if robot == 6 else 56, None):
        await send(STATIC, "2806" if wrong is None else f"20{wrong:02x}2806")
        await check(window, f"reject ID {wrong}", selfcheck_identity=f"：异常.*静态报文 ID {wrong or '未提供'}",
                    selfcheck_modules="：异常", selfcheck_module_video_transmission="：异常")
        await send(MODULE, ONLINE)
        await send(STATIC, identity)
        await check(window, f"wait after ID {wrong}", selfcheck_identity="：就绪", selfcheck_modules="：未收到")
        await send(MODULE, ONLINE)
        await check(window, f"new report after ID {wrong}", summary=SUMMARY, **READY)


if __name__ == "__main__":
    COMMANDER.run(__doc__, exercise)
