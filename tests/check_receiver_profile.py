"""由程序内选机页在红 4、蓝 103 间重选，核对两次真实连接及只读边界。"""
from __future__ import annotations

import argparse
import asyncio
from bisect import bisect_left, bisect_right
from contextlib import contextmanager
from datetime import datetime
import json
import os
from pathlib import Path
import socket
import subprocess
import sys
from time import monotonic
import traceback
import uuid

from amqtt.broker import Broker
from live_delivery import DeliveryTrace, check_deliveries
from mqtt_observation import INFANTRY_PERIODIC_TOPICS, INFANTRY_TOPICS, ROOT, check_subscriptions, require


class ProfileTrace(DeliveryTrace):
    """Log the test source separately from AMQTT's actual downlink callbacks."""

    def receiving(self, session, evidence):
        # AMQTT can keep subscriptions for a disconnected session. Stop feeding
        # the fixture on the driver's request, without waiting for cleanup.
        flag = evidence / f"stop-{session.client_id}-{self._connection(session)}.flag"
        return session.transitions.state == "connected" and not flag.exists()

    async def inject(self, broker, session, topic, data):
        self.packets.append(dict(kind="fixture", at=monotonic(), clientId=session.client_id,
                                 connection=self._connection(session), topic=topic, hex=data.hex(),
                                 qos=1, retain=False))
        await broker.internal_message_broadcast(topic, data, qos=1)


SWITCH_SESSIONS = (("4", 1, "disconnectAndReselect"), ("103", 1, "closeWindow"))


def check_profile(packets, stops, result, expected=SWITCH_SESSIONS):
    """核对预期的每段连接，只把对应 PUBACK 计入该次接收。"""
    require(len(stops) == len(expected), "Missing profile stop observations")
    times = [r["at"] for r in packets]
    require(times == sorted(times), "Out-of-order profile callbacks")
    sessions = []
    for row in packets:
        if row["kind"] == "connect":
            sessions.append([])
        require(sessions, "Packet before CONNECT")
        sessions[-1].append(row)
    require(len(sessions) == len(expected), "Unexpected number of CONNECTs")

    windows = []
    counts = []
    for (client, number, operation), rows, stop in zip(expected, sessions, stops, strict=True):
        key = client, number
        require(all((r["clientId"], r.get("connection")) == key for r in rows), f"{key}: wrong connection")
        begin, end = stop["requestedAt"], stop["observedAt"]
        require(stop["operation"] == operation and "connectedAt" in rows[0]
                and rows[0]["at"] <= rows[0]["connectedAt"] <= begin <= end
                and (not windows or windows[-1]["observedAt"] < rows[0]["at"]),
                f"{key}: invalid operation times or order")
        require(rows[-1]["kind"] == "closed", f"{key}: missing close or traffic after close")
        windows.append(dict(stop, clientId=client, connection=number,
                            action="disconnect" if operation == "stopBroker" else "stop",
                            start=bisect_left(times, begin), end=bisect_right(times, end), stoppedAt=end))
        subscriptions = check_subscriptions(rows, INFANTRY_TOPICS, key)
        starts = {r["id"]: r["at"] for r in rows if r["kind"] == "subscribe"}
        require(len(starts) == sum(r["kind"] == "subscribe" for r in rows), f"{key}: ambiguous subscription IDs")
        require(all(r["at"] >= starts[r["id"]] for r in rows if r["kind"] == "suback"),
                f"{key}: acknowledgement before subscription")
        deliveries = [r for r in rows if r["kind"] == "broker-publish"]
        require({r["topic"] for r in deliveries} == INFANTRY_PERIODIC_TOPICS, f"{key}: wrong periodic topics")
        require(all(r["qos"] == 1 and r["retain"] is False for r in deliveries), f"{key}: invalid QoS or retain")
        require(not any(r["kind"] == "client-publish" for r in rows), f"{key}: business PUBLISH")
        boundary = next(i for i, r in enumerate(rows) if r["kind"] in ("disconnect", "closed"))
        require(all(r["kind"] in ("disconnect", "broker-publish", "closed") for r in rows[boundary:]),
                f"{key}: unexpected activity after disconnect")
        counts.append(dict(clientId=client, connection=number, subscriptions=subscriptions,
                           delivered=len(deliveries), clientPublish=0))

    check_deliveries(packets, windows, None, result)
    for count, link in zip(counts, result["acknowledgements"]["connections"], strict=True):
        totals = link["topics"]
        require(all(v["acked"] > 0 for v in totals.values()), "No confirmed sample for a periodic topic")
        count["clientPuback"] = sum(v["acked"] for v in totals.values())
    return counts


async def exercise_window(configuration, config, title, broker):
    evidence = config.parent
    trace = broker.plugins_manager.get_plugin("ProfileTrace")
    command = [
        "powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
        str(ROOT / "tests" / "check_receiver_window.ps1"), "-ConfigFile", str(config),
        "-WindowTitle", title, "-Configuration", configuration,
    ]
    with (evidence / "window-driver.log").open("wb") as log:
        driver = await asyncio.create_subprocess_exec(
            *command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        next_selection = 0.0
        while driver.returncode is None:
            sessions = {id(s): s for slots in broker.subscriptions.values() for s, _ in slots}
            subscribers = [s for s in sessions.values() if trace.receiving(s, evidence)]
            if len(subscribers) > 1:
                await driver.wait()
                raise AssertionError("Overlapping profile sessions")
            if subscribers:
                session, = subscribers
                # 换机后先继续给红 4 的静态身份。只有界面已明确拒绝旧数据才切换样本。
                is_blue = session.client_id == "103" and (evidence / "allow-matching-data.flag").exists()
                for topic, payload in (
                    ("RobotStaticStatus", "20 67 28 03" if is_blue else "20 04 28 03"),
                    ("RuneStatusSync", "08 02 10 04 1d 00 00 e8 40"),
                    ("RobotPosition", "0d 00008040 28 67" if is_blue else "0d 00008040 28 04"),
                    ("RobotModuleStatus", "08 01"),
                    ("RobotInjuryStat", "08 07 50 00"),
                    ("RobotRespawnStatus", "20 00 28 2a"),
                    ("GlobalSpecialMechanism", "0a 01 03 12 01 02"),
                    ("RobotDynamicStatus", "08 c2 02" if is_blue else "08 c1 02"),
                    ("GameStatus", "30 0a"),
                    ("GlobalLogisticsStatus", "10 2a"),
                    ("GlobalUnitStatus", "5a 08 01 02 03 04 05 06 07 08 62 04 01 03 04 07"),
                ):
                    await trace.inject(broker, session, topic, bytes.fromhex(payload))
                now = asyncio.get_running_loop().time()
                if now >= next_selection:
                    await trace.inject(broker, session, "RobotPerformanceSelectionSync", bytes.fromhex("080110021800"))
                    next_selection = now + 1.0
            try:
                await asyncio.wait_for(driver.wait(), timeout=0.20)
            except TimeoutError:
                continue
        require(driver.returncode == 0, f"Product window check failed; see {log.name}")


@contextmanager
def temporary_receiver(config):
    """第二台只用本机设置。独占创建，退出只删除仍属于本次检查的原始字节。"""
    directory = Path(os.environ["LOCALAPPDATA"]) / "RM27" / "RM27_Client" / "connections" / "simulation"
    directory.mkdir(parents=True, exist_ok=True)
    profile = directory / "103.json"
    data = json.dumps(config, ensure_ascii=False).encode("utf-8")
    with profile.open("xb") as stream:
        stream.write(data)
    try:
        yield
    finally:
        if profile.is_file() and profile.read_bytes() == data:
            profile.unlink()


async def verify(configuration, evidence):
    broker = Broker({
        "listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
        "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                    f"{ProfileTrace.__module__}.ProfileTrace": {}},
    })
    await broker.start()
    packets = broker.plugins_manager.get_plugin("ProfileTrace").packets
    try:
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", 0))
            video_port = probe.getsockname()[1]
        title = "RM27 profile test " + uuid.uuid4().hex
        red = {
            "mode": "simulation", "seat": "infantry",
            "window": {"title": title, "width": 1000, "height": 700},
            "video": {"bindAddress": "127.0.0.1", "port": video_port},
            "mqtt": {"host": "127.0.0.1", "port": port, "robotId": 4, "connectTimeoutMs": 1800},
        }
        config = evidence / "infantry.json"
        config.write_text(json.dumps(red, indent=2), encoding="utf-8")
        blue = {**red, "mqtt": {**red["mqtt"], "robotId": 103}}
        with temporary_receiver(blue):
            await exercise_window(configuration, config, title, broker)
        require(json.loads(config.read_bytes()) == red, "Changing target modified the developer sample")
    finally:
        await broker.shutdown()
        (evidence / "broker-packets.json").write_text(json.dumps(packets, indent=2), encoding="utf-8")

    stops = [json.loads(line) for line in (evidence / "profile-stops.jsonl").read_text(encoding="utf-8").splitlines()]
    report = {}
    try:
        counts = check_profile(packets, stops, report)
    finally:
        (evidence / "acknowledgements.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    with socket.socket() as check:
        check.settimeout(2)
        require(check.connect_ex(("127.0.0.1", port)) != 0, "Test broker still accepts connections")
    records = (evidence / "window.jsonl").read_text(encoding="utf-8").splitlines()
    closed = json.loads(records[-1])
    require(closed["observation"] == "closed", "Missing normal window shutdown")
    return {"connections": counts, "closedProductPids": [closed["productPid"]], "releasedPort": port}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--configuration", choices=("Debug", "Release"), default="Debug")
    args = parser.parse_args()
    evidence = ROOT / "logs" / ("check-profile-" + datetime.now().strftime("%Y%m%d-%H%M%S-%f"))
    evidence.mkdir(parents=True)
    result = {"passed": False, "entry": "scripts/run.ps1 -SkipBuild -ConfigFile",
              "configuration": args.configuration}
    print(f"Profile evidence: {evidence}", flush=True)
    try:
        result.update(asyncio.run(verify(args.configuration, evidence)))
        result["passed"] = True
    except Exception:
        result["error"] = traceback.format_exc()
        print(result["error"], file=sys.stderr)
    (evidence / "summary.json").write_text(json.dumps(result, indent=2), encoding="utf-8")
    return 0 if result["passed"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
