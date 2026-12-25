"""AT-008/010/013/014/021/057/060/067/080. Heavy local reception in both real Qt windows."""
import asyncio

from check_heavy_seat import IDENTITY
from check_mqtt_receive import HEAVY_TOPICS
from check_robot_module_status import GROUND
from seat_selfcheck import MODULE, SeatCheck, capture, renew_identity
from static_limits import STATIC


# Communication §2.2.12 and fabrication table 3-3. An invalid installation
# on 17 mm is out of scope. Only field 11 describes installation permission.
ONLINE = "0801100118012002280130013801400148015001"
DENIED, GRANTED = ONLINE + "5800", ONLINE + "5801"
MIXED = "0800100118012002280230014001480150015801"  # Power offline, 42 mm invalid, armor absent.
BAD = "28005802"  # Bad permission must also discard the new 42 mm status.
WAIT = dict(selfcheck_identity="：未收到", selfcheck_modules="：未收到", selfcheck_module_modular_42mm="：未收到")
READY = dict(selfcheck_identity="：就绪", selfcheck_modules="：就绪.*10 个适用字段",
             selfcheck_module_small_shooter="：不适用",
             **{"selfcheck_module_" + field: "：就绪.*在线（1）" for field in GROUND})
SUMMARY = "就绪 12 项 · 待处理 0 项 · 不适用 1 项 · 未验证 5 项 · 已收到权限值 1 项"
HEAVY = SeatCheck(seat="heavy", name="重装", identities=IDENTITY, topics=HEAVY_TOPICS, controller_hint="外部控制器",
                  waiting=WAIT, recovery_packet=DENIED,
                  recovered=dict(summary=SUMMARY, **READY, selfcheck_module_modular_42mm="：已收到.*未拥有安装权限（0）"))
check = HEAVY.check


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

    async with asyncio.TaskGroup() as group:
        heartbeat = group.create_task(renew_identity(send, identity))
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


if __name__ == "__main__":
    HEAVY.run(__doc__, exercise)
