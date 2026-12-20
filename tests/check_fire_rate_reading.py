"""AT-020. Independent MQTT fixtures and the actual Qt dynamic summary on red 3 and blue 103."""
import argparse
import asyncio
from contextlib import AsyncExitStack
from datetime import datetime
import json
import struct
import traceback

from check_mqtt_receive import ROOT, QtProbe, require
from check_performance_panel import feed
from check_rune_receive import dump, executable_for


TOPIC = "RobotDynamicStatus"
STATIC = "RobotStaticStatus"
MISSING = "尚未收到本会话的数据。缺失值显示为 —。"
EXPIRED = "数据已过期，等待新的报文。"

# Communication §2.2.11, PDF page 62. Only optional field 3 varies.
# HP 137, heat 12.5, buffer 27 and remaining ammo 17 are independent readings.
PREFIX = "0889011500004841"
SUFFIX = "281b4811"
CASES = (
    ("1dcdcccc3d", "0.1"),
    ("1d00000000", "0"),
    ("", "—"),
    ("1d00000080", "0"),
    ("1d000000bf", "-0.5"),
    ("1d01000000", "1e-45"),
    ("1dffff7f7f", "3.4028235e+38"),
    ("1dffff7fff", "-3.4028235e+38"),
    ("1d746ef260", "1.3975222e+20"),
    ("1d000000001d00005641", "13.375"),
)


def check_clear(row):
    require(row["dynamicAt"] is None and row["fireRate"] is None and TOPIC not in row["topics"]
            and row["qmlHealth"] == "—" and row["qmlDynamic"] == MISSING, "old dynamic reading survived")


def check_reading(row, field, text, *, stale=False):
    summary = ("当前热量 12.5  ·  剩余允许发弹量 17\n"
               f"上次弹丸射速 {text}  ·  当前缓冲能量 27 J\n"
               "当前经验 —  ·  距下级仍需 —  ·  累计发弹 —\n"
               "脱战 —  ·  脱战倒计时 —\n"
               "可远程回血 —  ·  可远程补弹 —")
    raw = struct.unpack("<f", bytes.fromhex(field)[-4:])[0] if field else None
    # Qt can serialize a double as integer digits, including values above 2**53.
    # Decode those digits as a double before comparing with the received binary32.
    observed = row["fireRate"]
    require(observed is None or type(observed) in (int, float), "expected a numeric or absent fire rate")
    observed = float(observed) if observed is not None else None
    require(observed == raw and row["dynamicAt"] is not None and TOPIC in row["topics"]
            and (TOPIC in row["staleTopics"]) == stale and row["health"] == "137" and row["heat"] == "12.5",
            f"wrong dynamic sample for {field!r} at {row['elapsedMs']} ms")
    expected = EXPIRED if stale else summary
    require(row["qmlHealth"] == ("—" if stale else "137") and row["qmlDynamic"] == expected,
            f"expected {expected!r}, got {row['qmlDynamic']!r}")


async def exercise(qt, robot, send, sent):
    identity = f"20{robot:02x}2803"

    async def dynamic(wire):
        sent.append(wire)
        await send(TOPIC, wire)

    async def clock(token, round_id=1):
        # Each distinct countdown confirms Qt has processed the preceding packets.
        await send("GameStatus", f"08{round_id:02x}280430{token:02x}")
        return await asyncio.to_thread(qt.wait, lambda r: r["gameCountdown"] == str(token), f"clock {token}")

    check_clear(await asyncio.to_thread(qt.wait, lambda r: r["subscriptionsReady"], "ready"))
    await dynamic("08bc031d00004841")
    check_clear(await clock(1))
    await send(STATIC, identity)
    before = await clock(2)
    require(before["receivedRobotId"] == robot, "missing matching identity")
    check_clear(before)
    for token, (field, text) in enumerate(CASES, 3):
        await dynamic(PREFIX + field + SUFFIX)
        row = await clock(token)
        check_reading(row, field, text)
        require(row["ui"]["static"] == before["ui"]["static"], "dynamic update changed static data")

    previous = row["dynamicAt"]
    await send(STATIC, identity)
    for token, wire in enumerate(("08bc031d0000807f1d00000000", "08bc031d00"), 20):
        await dynamic(wire)
        row = await clock(token)
        check_reading(row, *CASES[-1])
        require(row["dynamicAt"] == previous and TOPIC + " 坏包" in row["error"],
                "malformed report changed receipt time or lacked a diagnostic")
    expired = await asyncio.to_thread(qt.wait, lambda r: TOPIC in r["staleTopics"], "one-second expiry", 4)
    check_reading(expired, *CASES[-1], stale=True)
    require(expired["dynamicAt"] == previous and STATIC not in expired["staleTopics"],
            "expiry changed arrival time or identity")
    await dynamic("18001d00004841")
    rejected = await clock(22)
    check_reading(rejected, *CASES[-1], stale=True)
    require(rejected["dynamicAt"] == previous, "wrong wire type renewed a stale sample")

    await dynamic(PREFIX + "1d00004841" + SUFFIX)
    corrected = await clock(23)
    check_reading(corrected, "1d00004841", "12.5")
    require(corrected["dynamicAt"] - previous >= 1000, "correction arrived before the original expiry")
    # Dynamic status carries no round number. A new game report must not refresh it.
    changed = await clock(24, 2)
    check_reading(changed, "1d00004841", "12.5")
    require(changed["dynamicAt"] == corrected["dynamicAt"], "round change refreshed dynamic data")
    await send(STATIC, "20672803" if robot == 3 else "20032803")
    await dynamic("08bc031d00004841")
    mismatch = await clock(25, 2)
    require(mismatch["receivedRobotId"] is None and "静态身份" in mismatch["error"], "mismatch undiagnosed")
    check_clear(mismatch)
    await send(STATIC, identity)
    check_clear(await clock(26, 2))
    await dynamic(PREFIX + CASES[0][0] + SUFFIX)
    check_reading(await clock(27, 2), *CASES[0])
    return {"cases": len(CASES), "receivedAt": previous, "expiredAt": expired["elapsedMs"],
            "correctedAt": corrected["dynamicAt"]}


async def check_seat(exe, folder, robot):
    folder.mkdir()
    sent = []
    async with AsyncExitStack() as initial:
        port, send = await initial.enter_async_context(feed(folder, robot, "reading"))
        with QtProbe(exe, folder, "qt", port, robot, seat="infantry", timeout_ms=4000) as qt:
            result = await exercise(qt, robot, send, sent)
            await initial.aclose()
            check_clear(await asyncio.to_thread(qt.wait, lambda r: r["retryWaiting"], "lost connection"))
            async with feed(folder, robot, "recovery", port) as (_, resumed):
                check_clear(await asyncio.to_thread(qt.wait, lambda r: r["subscriptionsReady"], "reconnected"))
                await resumed(STATIC, f"20{robot:02x}2803")
                check_clear(await asyncio.to_thread(qt.wait, lambda r: r["receivedRobotId"] == robot, "new identity"))
                await resumed(TOPIC, PREFIX + CASES[1][0] + SUFFIX)
                zero = await asyncio.to_thread(qt.wait, lambda r: r["fireRate"] == 0, "fresh zero after recovery")
                check_reading(zero, *CASES[1])
                check_clear(await asyncio.to_thread(qt.stop))
            require(all(r["health"] != "444" and r["qmlHealth"] != "444" for r in qt.samples),
                    "rejected sample briefly appeared")
    for phase, expected in (("reading", sent), ("recovery", [PREFIX + CASES[1][0] + SUFFIX])):
        rows = json.loads((folder / f"{phase}-packets.json").read_text(encoding="utf-8"))
        delivered = [r for r in rows if r["kind"] == "broker-publish" and r["topic"] == TOPIC]
        require([r["hex"] for r in delivered] == expected and all(not r["retain"] for r in delivered),
                f"{phase} deliveries differed from fixed fixtures")
    return {**result, "delivered": len(sent) + 1, "reconnected": True, "stopped": True}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Release")
    configuration = parser.parse_args().configuration
    exe = executable_for(configuration)
    folder = ROOT / "logs" / datetime.now().strftime("check-fire-rate-reading-%Y%m%d-%H%M%S-%f")
    folder.mkdir(parents=True)
    print(f"Fire rate reading evidence: {folder}", flush=True)
    result = {"configuration": configuration, "passed": False}
    try:
        for robot in (3, 103):
            result[str(robot)] = asyncio.run(check_seat(exe, folder / str(robot), robot))
        result["passed"] = True
    except Exception:
        (folder / "failure.txt").write_text(traceback.format_exc(), encoding="utf-8")
        raise
    finally:
        dump(folder / "summary.json", result)
    print("PASS: fire rate in both Qt workbenches, identity, malformed reports, expiry, reconnect and stop.")


if __name__ == "__main__":
    main()
