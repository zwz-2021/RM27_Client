"""MQTT 联通检查的 Qt 驱动、独立订阅和连接证据。不会启动任何场景。"""

from __future__ import annotations

import json
import os
from pathlib import Path
import subprocess
import threading
import time
import uuid

from amqtt.plugins.base import BasePlugin

ROOT = Path(__file__).resolve().parents[1]
PERIODIC_TOPICS = {
    "GameStatus",
    "GlobalUnitStatus",
    "GlobalLogisticsStatus",
    "GlobalSpecialMechanism",
    "RobotStaticStatus",
    "RobotDynamicStatus",
    "RobotModuleStatus",
    "RobotInjuryStat",
    "RobotRespawnStatus",
}
TOPICS = PERIODIC_TOPICS | {"Event", "Buff", "PenaltyInfo", "CustomByteBlock"}
HEAVY_TOPICS = TOPICS | {"RobotPosition", "TechCoreMotionStateSync"}
PERFORMANCE_TOPIC = "RobotPerformanceSelectionSync"
COMMANDER_TOPICS = TOPICS | {
    PERFORMANCE_TOPIC,
    "MapClickInfo",
    "RobotPosition",
    "SentryStatusSync",
    "SentryCtrlResult",
    "DartSelectTargetStatusSync",
}
INFANTRY_PERIODIC_TOPICS = PERIODIC_TOPICS | {"RobotPosition", "RuneStatusSync", PERFORMANCE_TOPIC}
PATH_TOPIC = "RobotPathPlanInfo"
MAP_CLICK_TOPIC = "MapClickInfo"
RADAR_TOPIC = "RadarInfoToClient"
INFANTRY_TOPICS = TOPICS | {
    "RobotPosition",
    PATH_TOPIC,
    MAP_CLICK_TOPIC,
    RADAR_TOPIC,
    "RuneStatusSync",
    PERFORMANCE_TOPIC,
}


def receive_topics(robot_id, seat):
    if seat == "heavy" and robot_id in (1, 101):
        return HEAVY_TOPICS
    if seat == "commander" and robot_id in (6, 106):
        return COMMANDER_TOPICS
    return INFANTRY_TOPICS if seat == "infantry" and robot_id in (3, 4, 5, 103, 104, 105) else TOPICS


TOTAL_ECONOMY = "18446744073709551615"
INFANTRY_LABEL = "本地席位 · 步兵（只读）"
UNSPECIFIED_LABEL = "本地席位 · 未指定（只读）"
INFANTRY_FEEDBACK = "步兵席只读，请在官方操作端执行赛事操作。"


def require(condition, message):
    if not condition:
        raise AssertionError(message)


class QtProbe:
    """独立运行的 Qt 窗口。命令走界面操作，只从完整 JSON 行读取结果。"""

    def __init__(
        self, executable, evidence, name, port, robot_id=3, screenshot=False, timeout_ms=1500, seat=None
    ):
        self.output = evidence / f"{name}.jsonl"
        self.control = evidence / f"{name}.control"
        self.control.write_text("0 none", encoding="utf-8")
        self.console = (evidence / f"{name}.log").open("wb")
        self.sequence = 0
        self.samples = []
        self.offset = 0
        settings = {
            "mode": "simulation",
            "mqtt": {"host": "127.0.0.1", "port": port, "robotId": robot_id, "connectTimeoutMs": timeout_ms},
        }
        if seat is not None:
            settings["seat"] = seat
        config = evidence / f"{name}.config.json"
        config.write_text(json.dumps(settings, indent=2), encoding="utf-8")
        arguments = [
            str(executable),
            "--config",
            str(config),
            "--output",
            str(self.output),
            "--control",
            str(self.control),
        ]
        if screenshot:
            arguments += ["--screenshot", str(evidence / f"{name}.png")]
        self.process = subprocess.Popen(
            arguments,
            cwd=ROOT,
            stdout=self.console,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def read_new(self):
        if not self.output.exists():
            return []
        fresh = []
        with self.output.open("rb") as stream:
            stream.seek(self.offset)
            while True:
                start = stream.tell()
                line = stream.readline()
                if not line or not line.endswith(b"\n"):
                    self.offset = start
                    break
                fresh.append(json.loads(line))
                self.offset = stream.tell()
        self.samples.extend(fresh)
        return fresh

    def wait(self, predicate, description, timeout=10, after=None):
        deadline_sec = time.monotonic() + timeout
        while time.monotonic() < deadline_sec:
            fresh = self.read_new()
            candidates = fresh or self.samples[-1:]
            for sample in candidates:
                if (after is None or sample.get("commandSeq", -1) >= after) and predicate(sample):
                    return sample
            require(
                self.process.poll() is None,
                f"Qt exited ({self.process.returncode}) while waiting for {description}; see {self.output.with_suffix('.log')}",
            )
            time.sleep(0.025)
        last = self.samples[-1] if self.samples else None
        raise AssertionError(f"Qt timeout: {description}; last={last}")

    def command(self, action):
        self.sequence += 1
        # 同一卷写完再替换，避免读取到半条命令。
        pending = self.control.with_suffix(".pending")
        pending.write_text(f"{self.sequence} {action}", encoding="utf-8")
        # Windows 的 QFile 可能暂时占用目标，限时处理文件共享冲突。
        deadline_sec = time.monotonic() + 2
        while True:
            try:
                os.replace(pending, self.control)
                break
            except PermissionError:
                if time.monotonic() >= deadline_sec:
                    raise
                time.sleep(0.01)
        return self.sequence

    def stop(self):
        seq = self.command("stop")
        sample = self.wait(lambda s: not s["running"], "stopped session", after=seq)
        require(
            not sample["connected"] and not sample["subscriptionsReady"],
            "Stopped session still reports transport ready",
        )
        require(
            sample["health"] is None and not sample["topics"],
            "Stopped session retained active authoritative data",
        )
        require(
            sample["fireRate"] is None and sample["dynamicAt"] is None,
            "Stopped session retained a dynamic sample",
        )
        return sample

    def perform(self, action, predicate, description):
        return self.wait(predicate, description, after=self.command(action))

    def blur_with_input(self):
        before = self.perform("focus", lambda s: s["windowFocused"], "Qt window has keyboard focus")
        self.perform(
            "held-input",
            lambda s: s["wPresses"] > before["wPresses"] and s["mouseMoves"] > before["mouseMoves"],
            "W press and mouse movement delivered",
        )
        self.perform(
            "blur",
            lambda s: s["peerFocused"] and not s["windowFocused"],
            "focus transferred to a separate window with W held",
        )
        self.perform(
            "release",
            lambda s: (
                s["peerFocused"]
                and not s["windowFocused"]
                and s["peerFocusedWReleases"] == before["peerFocusedWReleases"] + 1
                and s["wReleases"] == before["wReleases"]
            ),
            "W released in the separate window",
        )

    def close(self):
        try:
            if self.process.poll() is None:
                self.command("quit")
                try:
                    self.process.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    self.process.kill()
                    self.process.wait(timeout=5)
                    raise AssertionError("Qt did not release resources and exit within 5 seconds")
            require(self.process.returncode == 0, f"Qt failed on shutdown: {self.process.returncode}")
        finally:
            self.console.close()

    def __enter__(self):
        return self

    def __exit__(self, exc_type, exc, tb):
        self.close()


class WireCapture:
    """独立订阅读数，对照 Qt 观察值和实际 MQTT 消息。回调与等待方共用条件变量。"""

    def __init__(self, port, evidence):
        import paho.mqtt.client as mqtt
        from simulator.protocol import rm27_base_pb2 as pb

        self.messages = {topic: getattr(pb, topic) for topic in TOPICS}
        self.ready = threading.Event()
        self.condition = threading.Condition()
        self.latest = {}
        self.errors = []
        self.file = (evidence / "mqtt-wire.jsonl").open("w", encoding="utf-8")
        self.peer = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"rm27_check_{uuid.uuid4().hex}")

        self.peer.on_connect = self._on_connect
        self.peer.on_subscribe = self._on_subscribe
        self.peer.on_message = self._on_message
        self.peer.connect("127.0.0.1", port, keepalive=10)
        self.peer.loop_start()
        require(self.ready.wait(5), "Wire capture subscriptions were not acknowledged")

    def _on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code == 0:
            client.subscribe([(topic, 1) for topic in sorted(self.messages)])

    def _on_subscribe(self, client, userdata, mid, reason_codes, properties):
        if all(code < 128 for code in reason_codes):
            self.ready.set()

    def _on_message(self, client, userdata, message):
        with self.condition:
            try:
                require(message.qos <= 1, "Received QoS exceeds fixed protocol limit")
                decoded = self.messages[message.topic].FromString(message.payload)
                self.latest[message.topic] = decoded
                self.file.write(
                    json.dumps(
                        {
                            "at": time.time(),
                            "topic": message.topic,
                            "qos": message.qos,
                            "hex": message.payload.hex(),
                        }
                    )
                    + "\n"
                )
                self.file.flush()
            except Exception as error:
                self.errors.append(str(error))
            self.condition.notify_all()

    def wait(self, topic, predicate, timeout=6):
        with self.condition:
            ok = self.condition.wait_for(
                lambda: self.errors or (topic in self.latest and predicate(self.latest[topic])), timeout
            )
            require(not self.errors, f"Capture decode error: {self.errors}")
            require(ok, f"Expected simulator payload did not arrive: {topic}")
            return self.latest[topic]

    def close(self):
        try:
            self.peer.disconnect()
            self.peer.loop_stop()
        finally:
            self.file.close()


class RecoveryPacketLog(BasePlugin):
    """AMQTT 按客户端记录 CONNECT、订阅回执和消息方向。"""

    def __init__(self, context):
        super().__init__(context)
        self.packets = []

    async def on_mqtt_packet_received(self, *, packet, session=None):
        from amqtt.mqtt.packet import CONNECT, PUBACK, PUBLISH, SUBSCRIBE

        kind = packet.fixed_header.packet_type
        row = {"at": time.monotonic(), "clientId": session.client_id if session else None}
        if kind == CONNECT:
            row.update(kind="connect", clientId=packet.client_id, cleanSession=packet.clean_session_flag)
        elif kind == PUBLISH:
            row.update(
                kind="client-publish",
                topic=packet.variable_header.topic_name,
                qos=packet.qos,
                retain=bool(packet.retain_flag),
            )
        elif kind == SUBSCRIBE:
            row.update(kind="subscribe", id=packet.variable_header.packet_id, topics=packet.payload.topics)
        elif kind == PUBACK:
            row.update(kind="client-puback", id=packet.variable_header.packet_id)
        else:
            return
        self._record(row, session, packet)

    async def on_mqtt_packet_sent(self, *, packet, session=None):
        from amqtt.mqtt.packet import PUBLISH, SUBACK

        row = {"at": time.monotonic(), "clientId": session.client_id if session else None}
        if packet.fixed_header.packet_type == SUBACK:
            row.update(kind="suback", id=packet.variable_header.packet_id, codes=packet.payload.return_codes)
        elif packet.fixed_header.packet_type == PUBLISH:
            row.update(
                kind="broker-publish", topic=packet.variable_header.topic_name, hex=packet.payload.data.hex()
            )
        else:
            return
        self._record(row, session, packet)

    def _record(self, row, session, packet):
        self.packets.append(row)


def check_subscriptions(rows, expected_topics, label):
    """在同一条已归属的连接内核对主题、QoS 和每个请求对应的 SUBACK。"""
    requests = [row for row in rows if row["kind"] == "subscribe"]
    topics = [tuple(pair) for request in requests for pair in request["topics"]]
    require(
        sorted(topics) == sorted((topic, 1) for topic in expected_topics),
        f"{label}: missing, duplicate or incorrect subscription",
    )
    expected = [(request["id"], [1] * len(request["topics"])) for request in requests]
    actual = [(row["id"], row["codes"]) for row in rows if row["kind"] == "suback"]
    require(
        sorted(actual) == sorted(expected), f"{label}: subscriptions did not all receive the expected SUBACK"
    )
    return len(topics)
