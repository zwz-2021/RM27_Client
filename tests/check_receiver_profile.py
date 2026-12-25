"""Exercise a personal profile through the normal Windows launcher, its Qt window and an isolated broker."""
from __future__ import annotations

import argparse
import asyncio
from bisect import bisect_left, bisect_right
from contextlib import AsyncExitStack
from datetime import datetime
import json
import socket
import subprocess
import sys
from time import monotonic
import traceback
import uuid

from amqtt.broker import Broker
from check_heavy_seat import check_connection
from check_mqtt_receive import INFANTRY_PERIODIC_TOPICS, PERIODIC_TOPICS, ROOT, receive_topics, require
from live_delivery import DeliveryTrace, check_deliveries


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


def check_profile(packets, stops, result):
    """Four sequential clean sessions, each ending during a distinct window operation."""
    expected = [("3", 1, "stopButton"), ("3", 2, "stopButton"),
                ("103", 1, "closeWindow"), ("103", 2, "stopBroker")]
    require(len(stops) == len(expected), "Missing profile stop observations")
    times = [r["at"] for r in packets]
    require(times == sorted(times), "Out-of-order profile callbacks")
    sessions = []
    for row in packets:
        if row["kind"] == "connect":
            sessions.append([])
        require(sessions, "Packet before CONNECT")
        sessions[-1].append(row)
    require(len(sessions) == len(expected), "Expected legacy, failed-save restart, saved and reopened CONNECTs")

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
        robot = int(client)
        topics = receive_topics(robot, "infantry" if robot == 103 else None)
        check_connection(rows, client, topics)
        ids = [r["id"] for r in rows if r["kind"] == "subscribe"]
        require(len(ids) == len(set(ids)), f"{key}: ambiguous subscription IDs")
        periodic = INFANTRY_PERIODIC_TOPICS if robot == 103 else PERIODIC_TOPICS
        deliveries = [r for r in rows if r["kind"] == "broker-publish"]
        require({r["topic"] for r in deliveries} == periodic, f"{key}: wrong periodic topics")
        require(all(r["qos"] == 1 and r["retain"] is False for r in deliveries), f"{key}: invalid QoS or retain")
        require(not any(r["kind"] == "client-publish" for r in rows), f"{key}: business PUBLISH")
        boundary = next(i for i, r in enumerate(rows) if r["kind"] in ("disconnect", "closed"))
        require(all(r["kind"] in ("disconnect", "broker-publish", "closed") for r in rows[boundary:]),
                f"{key}: unexpected activity after disconnect")
        counts.append(dict(clientId=client, connection=number, subscriptions=len(topics),
                           delivered=len(deliveries), clientPublish=0))

    check_deliveries(packets, windows, None, result)
    for count, link in zip(counts, result["acknowledgements"]["connections"], strict=True):
        totals = link["topics"]
        require(all(v["acked"] > 0 for v in totals.values()), "No confirmed sample for a periodic topic")
        count["clientPuback"] = sum(v["acked"] for v in totals.values())
    return counts


async def exercise_window(phase, configuration, config, title, broker, services):
    evidence = config.parent
    trace = broker.plugins_manager.get_plugin("ProfileTrace")
    command = ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass", "-File",
               str(ROOT / "tests" / "check_receiver_window.ps1"), "-ConfigFile", str(config),
               "-WindowTitle", title, "-Phase", phase, "-Configuration", configuration]
    with (evidence / f"{phase}-driver.log").open("wb") as log:
        driver = await asyncio.create_subprocess_exec(*command, cwd=ROOT, stdout=log,
                                                     stderr=subprocess.STDOUT,
                                                     creationflags=subprocess.CREATE_NO_WINDOW)
        next_selection = 0.0
        while driver.returncode is None:
            # Independent, unretained Protobuf samples. The test broker feeds the
            # originally selected ID until the reopened UI observes a mismatch.
            if (evidence / "stop-test-broker.flag").exists():
                await services.aclose()
                subscribers = []
            else:
                sessions = {id(session): session for slots in broker.subscriptions.values() for session, _ in slots}
                subscribers = [s for s in sessions.values() if trace.receiving(s, evidence)]
            waiting_for_mismatch = phase == "reopen" and not (evidence / "allow-matching-data.flag").exists()
            if len(subscribers) > 1:
                await services.aclose()
                await driver.wait()  # Let the bounded window check close its own process.
                raise AssertionError("Overlapping profile sessions")
            if subscribers:
                session, = subscribers
                is_blue = session.client_id == "103" and not waiting_for_mismatch
                for topic, payload in (
                    ("RobotStaticStatus", "20 67 28 03" if is_blue else "20 03 28 03"),
                    ("RuneStatusSync", "08 02 10 04 1d 00 00 e8 40"),
                    ("RobotModuleStatus", "08 01"),
                    ("RobotInjuryStat", "08 07 50 00"),
                    ("RobotRespawnStatus", "20 00 28 2a"),
                    ("GlobalSpecialMechanism", "0a 01 03 12 01 02"),
                    ("RobotDynamicStatus", "08 c2 02" if is_blue else "08 c1 02"),
                    ("GameStatus", "30 0a"),
                    ("GlobalLogisticsStatus", "10 2a"),
                    ("GlobalUnitStatus", "5a 08 01 02 03 04 05 06 07 08 62 06 01 02 03 04 05 06"),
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


async def verify(configuration, evidence):
    broker = Broker({
        "listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
        "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True},
                    f"{ProfileTrace.__module__}.ProfileTrace": {}},
    })
    await broker.start()
    packets = broker.plugins_manager.get_plugin("ProfileTrace").packets
    services = AsyncExitStack()
    services.push_async_callback(broker.shutdown)
    try:
        port = broker._servers["default"].instance.sockets[0].getsockname()[1]
        # The saved infantry seat also starts a video receiver. Keep it off the default UDP port.
        with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as probe:
            probe.bind(("127.0.0.1", 0))
            video_port = probe.getsockname()[1]
        title = "RM27 profile test " + uuid.uuid4().hex
        legacy = {"mode": "simulation", "window": {"title": title, "width": 800, "height": 600},
                  "logging": {"directory": "relative-logs"}, "simulation": {"intervalMs": 735},
                  "video": {"bindAddress": "127.0.0.1", "port": video_port},
                  "mqtt": {"host": "127.0.0.1", "port": port, "robotId": 3, "connectTimeoutMs": 1800}}
        config = evidence / "personal.json"
        config.write_text(json.dumps(legacy, indent=2), encoding="utf-8")
        for phase in ("save", "reopen"):
            await exercise_window(phase, configuration, config, title, broker, services)
            saved = json.loads(config.read_text(encoding="utf-8"))
            expected = {**legacy, "seat": "infantry", "mqtt": {**legacy["mqtt"], "robotId": 103}}
            require(saved == expected, "Saved profile changed fields beyond the seat and robot ID")
    finally:
        await services.aclose()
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
    pids = []
    for phase in ("save", "reopen"):
        records = (evidence / f"{phase}-window.jsonl").read_text(encoding="utf-8").splitlines()
        closed = json.loads(records[-1])
        require(closed["observation"] == "closed", "Missing normal window shutdown")
        pids.append(closed["productPid"])
    return {"connections": counts, "closedProductPids": pids, "releasedPort": port}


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
