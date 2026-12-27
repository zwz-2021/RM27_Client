"""本机 HTTP、WebSocket、MQTT 联通检查。旧协议 UDP 也可单独运行。

默认启动临时 AMQTT 服务，传入 --mqtt-port 则复用指定服务。
安装可选依赖用 python -m pip install -e "simulator[test]"。
"""

from __future__ import annotations

import argparse
import asyncio
from contextlib import ExitStack
import importlib
import logging
from pathlib import Path
import socket
import struct
import sys
import tempfile
import threading
import time
import uuid


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def check_stopped(component):
    require(not component.running, f"Component still running: {type(component).__name__}")
    workers = list(getattr(component, "_workers", []))
    worker = getattr(component, "_worker", None)
    if worker is not None:
        workers.append(worker)
    require(all(not worker.is_alive() for worker in workers),
            f"Worker still alive: {type(component).__name__}")


def exercise_udp():
    """独立检查 RM26 的简化状态帧和带 CRC 的控制帧。"""
    from simulator.server import crc, protocol
    from simulator.server.state_manager import StateManager
    from simulator.server.udp_receiver import UDPReceiver
    from simulator.server.udp_sender import UDPSender

    state = StateManager()
    sender = receiver = None
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as capture:
        capture.bind(("127.0.0.1", 0))
        capture.settimeout(3)
        try:
            sender = UDPSender(state, host="127.0.0.1", port=capture.getsockname()[1])
            sender.start()
            frame, _ = capture.recvfrom(65535)
            cmd_id, length = struct.unpack("<HH", frame[:4])
            require(cmd_id == protocol.CmdID.GAME_STATUS, "Unexpected UDP status command")
            require(length == len(frame) - 4 and length > 0, "UDP status length mismatch")

            receiver = UDPReceiver(state, host="127.0.0.1", port=0)
            receiver.start()
            payload = struct.pack(protocol.ROBOT_CONTROL_FMT, 1, 3)
            header = bytearray(protocol.pack_header(len(payload), 0, protocol.CmdID.ROBOT_CONTROL))
            header[4] = crc.get_crc8_check_sum(header, 4, 0xff)
            command = header + payload
            crc.append_crc16_check_sum(command)
            capture.sendto(command, receiver.sock.getsockname())
            deadline = time.monotonic() + 3
            while not any(entry["source"] == "UDP" and "Type=1, ID=3" in entry["message"]
                          for entry in state.logs):
                require(time.monotonic() < deadline, "CRC-protected UDP command was not received")
                time.sleep(0.02)
        finally:
            for component in (receiver, sender):
                if component is not None:
                    component.stop()
    for component in (receiver, sender):
        check_stopped(component)
        require(component.sock.fileno() == -1, "UDP socket was not released")


_REPLY_TIMEOUT_SEC = 5
_HTTP_TIMEOUT_SEC = 3
_POLL_INTERVAL_SEC = 0.05


class _MqttObservation:
    """MQTT 网络线程写入，检查线程等到目标值或首个解码错误。"""

    def __init__(self) -> None:
        from simulator.protocol import rm27_base_pb2 as base_pb

        self.subscribed = threading.Event()
        self.received = threading.Condition()
        self.latest = {}
        self.decode_errors = []
        self.messages = {
            "GameStatus": base_pb.GameStatus,
            "GlobalUnitStatus": base_pb.GlobalUnitStatus,
            "GlobalLogisticsStatus": base_pb.GlobalLogisticsStatus,
            "RobotStaticStatus": base_pb.RobotStaticStatus,
            "RobotDynamicStatus": base_pb.RobotDynamicStatus,
            "RobotPerformanceSelectionSync": base_pb.RobotPerformanceSelectionSync,
        }

    def on_connect(self, client, userdata, flags, reason_code, properties):
        if reason_code != 0:
            return
        client.subscribe([(topic, 1) for topic in self.messages])

    def on_subscribe(self, client, userdata, mid, reason_codes, properties):
        if all(code < 128 for code in reason_codes):
            self.subscribed.set()

    def on_message(self, client, userdata, message):
        try:
            decoded = self.messages[message.topic].FromString(message.payload)
        except Exception as error:
            # 回调线程中的异常需交还等待方，避免报成收包超时。
            with self.received:
                self.decode_errors.append(str(error))
                self.received.notify_all()
            return

        with self.received:
            self.latest[message.topic] = decoded
            self.received.notify_all()

    def wait_message(self, topic, predicate=lambda message: True):
        with self.received:
            ready = self.received.wait_for(
                lambda: self.decode_errors or (topic in self.latest and predicate(self.latest[topic])),
                timeout=_REPLY_TIMEOUT_SEC,
            )
            require(not self.decode_errors, f"Protobuf decoding failed: {self.decode_errors}")
            require(ready, f"Expected MQTT payload did not arrive: {topic}")
            return self.latest[topic]


class _SmokeClients:
    """同步观察端由工作线程调用，避免占用网页和 MQTT 服务的事件循环。"""

    def __init__(self, base_url: str, video_directory: str):
        import paho.mqtt.client as mqtt
        import requests
        import socketio

        self.base_url = base_url
        self.video_directory = Path(video_directory)
        self.uploaded_file = None
        self.video_error_update = threading.Event()
        self.session = requests.Session()
        self.session.trust_env = False
        self.console = socketio.Client(
            reconnection=False,
            request_timeout=_HTTP_TIMEOUT_SEC,
            http_session=self.session,
        )
        self.console.on("update", self.on_console_update)
        self.inbox = _MqttObservation()
        self.peer = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id=f"rm27_smoke_{uuid.uuid4().hex}")
        self.peer.on_connect = self.inbox.on_connect
        self.peer.on_subscribe = self.inbox.on_subscribe
        self.peer.on_message = self.inbox.on_message

    def on_console_update(self, state):
        video = state.get("videoStatus", {})
        if video.get("error") and not video["is_streaming"]:
            self.video_error_update.set()

    def get_json(self, path):
        response = self.session.get(self.base_url + path, timeout=_HTTP_TIMEOUT_SEC)
        response.raise_for_status()
        return response.json()

    def wait_state(self, predicate, description):
        deadline = time.monotonic() + _REPLY_TIMEOUT_SEC
        while time.monotonic() < deadline:
            state = self.get_json("/api/state")
            if predicate(state):
                return state
            time.sleep(_POLL_INTERVAL_SEC)
        raise RuntimeError(f"State change did not arrive: {description}")

    def check_assets(self):
        paths = (
            "/",
            "/app.js",
            "/seat_sample.js",
            "/performance_sample.js",
            "/sentry_status_sample.js",
            "/tech_core_motion_state_sample.js",
            "/dart_status_sample.js",
            "/style.css",
            "/minimap_bg.png",
            "/vendor/vue.min.js",
            "/vendor/socket.io.min.js",
        )
        for path in paths:
            response = self.session.get(self.base_url + path, timeout=_HTTP_TIMEOUT_SEC)
            require(
                response.status_code == 200 and response.content,
                f"Web asset unavailable: {path} ({response.status_code})",
            )

    def connect(self, mqtt_host: str, mqtt_port: int):
        deadline = time.monotonic() + _REPLY_TIMEOUT_SEC
        while not self.get_json("/api/health")["mqttConnected"]:
            require(time.monotonic() < deadline, "Simulator did not connect to MQTT broker")
            time.sleep(_POLL_INTERVAL_SEC)
        self.peer.connect(mqtt_host, mqtt_port, keepalive=10)
        self.peer.loop_start()
        require(
            self.inbox.subscribed.wait(timeout=_REPLY_TIMEOUT_SEC), "MQTT subscriptions were not acknowledged"
        )
        require(self.inbox.wait_message("GameStatus").total_rounds >= 1, "GameStatus has no round data")
        self.console.connect(self.base_url, transports=["websocket"], wait_timeout=_REPLY_TIMEOUT_SEC)

    def referee(self, fields: dict):
        return self.console.call("referee_command", fields, timeout=_REPLY_TIMEOUT_SEC)

    def check_robot_values(self):
        reply = self.referee(
            {
                "command": "set_basic_robot_values",
                "robot_index": 0,
                "health": 321,
                "heat": 12.5,
                "bullets": -7,
            }
        )
        require(reply.get("ok"), f"Base fixture rejected: {reply}")
        self.wait_state(
            lambda state: state["globalUnitStatus"]["robot_health"][0] == 321, "Web referee HP command"
        )
        self.inbox.wait_message(
            "GlobalUnitStatus", lambda message: bool(message.robot_health) and message.robot_health[0] == 321
        )
        unit = self.inbox.wait_message("GlobalUnitStatus")
        require(
            len(unit.robot_health) == 8 and len(unit.robot_bullets) == 4,
            "RM27 health/P-002 bullet array lengths differ",
        )
        require(unit.robot_bullets[0] == -7, "Signed P-002 cumulative ammo was lost")
        # 动态状态以 10 Hz 发布同一台机器人的血量。
        self.inbox.wait_message(
            "RobotDynamicStatus",
            lambda message: message.current_health == 321 and message.current_heat == 12.5,
        )
        static = self.inbox.wait_message("RobotStaticStatus")
        require(
            static.HasField("robot_type") and static.robot_type == 1,
            "P-003 user-designated robot type was not present in actual field 5",
        )

    def check_match_fields(self):
        total = "18446744073709551615"
        reply = self.referee(
            {"command": "set_logistics_protocol_state", "team": "red", "total_economy_obtained": total}
        )
        require(reply.get("ok"), f"uint64 economy rejected: {reply}")
        self.inbox.wait_message(
            "GlobalLogisticsStatus", lambda message: message.total_economy_obtained == int(total)
        )
        require(
            self.get_json("/api/state")["globalLogisticsStatus"]["red_total_economy_obtained"] == total,
            "Console uint64 economy lost decimal precision",
        )
        reply = self.referee(
            {
                "command": "set_base_game_status",
                "current_stage": 4,
                "stage_countdown_sec": -1,
                "stage_elapsed_sec": 30,
                "is_paused": True,
            }
        )
        require(reply.get("ok"), f"Signed game time rejected: {reply}")
        self.inbox.wait_message(
            "GameStatus", lambda message: message.stage_countdown_sec == -1 and message.is_paused
        )

    def check_performance(self):
        from simulator.protocol import robomaster_pb2 as pb

        selection = pb.RobotPerformanceSelectionCommand(shooter=2, chassis=3, sentry_control=1)
        delivery = self.peer.publish("RobotPerformanceSelectionCommand", selection.SerializeToString(), qos=1)
        delivery.wait_for_publish(timeout=_REPLY_TIMEOUT_SEC)
        require(delivery.is_published(), "MQTT upstream command was not acknowledged")
        expected_selection = {"shooter": 2, "chassis": 3, "sentry_control": 1}
        self.wait_state(
            lambda state: state["robotPerformanceSelectionSync"] == expected_selection,
            "MQTT upstream performance selection",
        )
        # 同一连接先走旧版请求，再切换身份，排除把请求直接当状态回显。
        reply = self.referee({"command": "set_current_robot", "robot_id": 3})
        require(reply.get("ok"), f"Infantry selection rejected: {reply}")
        self.inbox.wait_message("RobotStaticStatus", lambda message: message.robot_id == 3)
        with self.inbox.received:
            require(
                "RobotPerformanceSelectionSync" not in self.inbox.latest,
                "Unexpected performance command echo",
            )
        state = self.get_json("/api/state")
        reply = self.referee(
            {
                "command": "set_performance_sample",
                "expected_robot_id": 3,
                "expected_round": state["gameStatus"]["current_round"],
                "expected_generation": state["performanceGeneration"],
                "sample": {"shooter": 0, "chassis": 2, "sentry_control": 0},
            }
        )
        require(reply.get("ok"), f"Performance sample rejected: {reply}")
        self.inbox.wait_message(
            "RobotPerformanceSelectionSync",
            lambda message: message.SerializeToString() == bytes.fromhex("080010021800"),
        )
        reply = self.referee({"command": "set_current_robot", "robot_id": 1})
        require(reply.get("ok"), f"Original robot not restored: {reply}")

    def check_controls(self):
        for action, expected in (
            ("start", "running"),
            ("pause", "paused"),
            ("resume", "running"),
            ("stop", "stopped"),
        ):
            result = self.console.call(
                "simulation_control", {"action": action, "mode": "quick"}, timeout=_REPLY_TIMEOUT_SEC
            )
            require(
                isinstance(result, dict) and result.get("status") == expected,
                f"Unexpected simulation acknowledgement for {action}: {result}",
            )

    def check_invalid_upload(self):
        name = f"smoke-{uuid.uuid4().hex}.mp4"
        self.uploaded_file = self.video_directory / name
        require(not self.uploaded_file.exists(), "Unique upload filename already exists")
        sample = b"RM27 simulator upload route smoke test\n"
        response = self.session.post(
            self.base_url + "/upload", files={"file": (name, sample, "video/mp4")}, timeout=_REPLY_TIMEOUT_SEC
        )
        response.raise_for_status()
        require("error" not in response.json(), f"Upload failed: {response.text}")
        require(
            self.uploaded_file.is_file() and self.uploaded_file.read_bytes() == sample,
            "Upload was not saved inside the isolated video directory",
        )
        require(name in self.get_json("/api/state")["videos"], "Uploaded video is not listed")
        for command in (
            {"command": "set_video", "filename": name},
            {"command": "video_control", "action": "start"},
        ):
            reply = self.referee(command)
            require(reply.get("ok"), f"Video command rejected: {reply}")
        require(
            self.video_error_update.wait(_REPLY_TIMEOUT_SEC),
            "WebSocket did not report the invalid uploaded video",
        )
        failed = self.get_json("/api/state")["videoStatus"]
        require(
            failed["current_video"] == name and not failed["is_streaming"] and failed["error"],
            "Console state does not expose the stopped video and error",
        )
        print(f"WebSocket reported the video source failure: {failed['error']}")

    def close(self):
        # 先断开网页，再停止 MQTT 网络线程，最后释放 HTTP 会话和本次上传文件。
        with ExitStack() as cleanup:
            if self.uploaded_file is not None:
                cleanup.callback(self.uploaded_file.unlink, missing_ok=True)
            cleanup.callback(self.session.close)
            cleanup.callback(self.peer.loop_stop)
            cleanup.callback(self.peer.disconnect)
            if self.console.connected:
                self.console.disconnect()


def exercise_clients(base_url, mqtt_host, mqtt_port, video_directory):
    clients = _SmokeClients(base_url, video_directory)
    try:
        clients.check_assets()
        clients.connect(mqtt_host, mqtt_port)
        clients.check_robot_values()
        clients.check_match_fields()
        clients.check_performance()
        clients.check_controls()
        clients.check_invalid_upload()
    finally:
        clients.close()


async def run_smoke(mqtt_host="127.0.0.1", mqtt_port=None, *, exercise=exercise_clients):
    import uvicorn
    from simulator.server.app import create_app
    from simulator.server.main import build_parser

    broker = None
    server = server_task = application = None
    listener = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    videos = tempfile.TemporaryDirectory(prefix="rm27-smoke-videos-")
    try:
        if mqtt_port is None:
            from amqtt.broker import Broker
            broker = Broker({
                "listeners": {"default": {"type": "tcp", "bind": "127.0.0.1:0"}},
                "plugins": {"amqtt.plugins.authentication.AnonymousAuthPlugin": {"allow_anonymous": True}},
            })
            await broker.start()
            mqtt_port = broker._servers["default"].instance.sockets[0].getsockname()[1]
            mqtt_host = "127.0.0.1"
        listener.bind(("127.0.0.1", 0))
        listener.listen()
        web_port = listener.getsockname()[1]
        args = build_parser().parse_args([
            "--web-host", "127.0.0.1", "--web-port", str(web_port),
            "--mqtt-host", mqtt_host, "--mqtt-port", str(mqtt_port), "--current-robot-id", "1",
        ])
        application = create_app(args)
        server = uvicorn.Server(uvicorn.Config(application, log_level="error", access_log=False))
        server_task = asyncio.create_task(server.serve(sockets=[listener]))
        deadline = asyncio.get_running_loop().time() + 10
        while not server.started:
            if server_task.done():
                await server_task
                raise RuntimeError("Web server stopped before startup completed")
            require(asyncio.get_running_loop().time() < deadline, "Web startup timed out")
            await asyncio.sleep(0.05)
        runtime = application.fastapi_app.state.simulator
        for component in (runtime.video_streamer, runtime.industrial_camera_streamer):
            component.video_resource_path = videos.name
            component.video_dir = videos.name
        await asyncio.to_thread(exercise, f"http://127.0.0.1:{web_port}",
                                mqtt_host, mqtt_port, videos.name)
    finally:
        try:
            if server is not None and server_task is not None:
                server.should_exit = True
                await asyncio.wait_for(server_task, timeout=15)
        finally:
            try:
                listener.close()
                if broker is not None:
                    await broker.shutdown()
            finally:
                videos.cleanup()
    runtime = application.fastapi_app.state.simulator
    for component in (runtime.state_manager, runtime.mqtt_publisher,
                      runtime.video_streamer, runtime.industrial_camera_streamer):
        check_stopped(component)
    require(runtime.video_streamer.sock.fileno() == -1, "Video socket was not closed")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--mqtt-host", default="127.0.0.1")
    parser.add_argument("--mqtt-port", type=int, help="reuse an explicit external broker (e.g. 3333)")
    parser.add_argument("--udp-only", action="store_true", help="run standard-library UDP checks only")
    args = parser.parse_args(argv)
    if not args.udp_only:
        try:
            modules = ["requests", "websocket", "socketio", "paho.mqtt.client"]
            if args.mqtt_port is None:
                modules.append("amqtt.broker")
            for module in modules:
                importlib.import_module(module)
        except ImportError as error:
            print(f"Smoke dependency missing: {error}", file=sys.stderr)
            print('Install: python -m pip install -e "simulator[test]"', file=sys.stderr)
            return 1
    logging.basicConfig(level=logging.ERROR)
    try:
        exercise_udp()
        if not args.udp_only:
            asyncio.run(run_smoke(args.mqtt_host, args.mqtt_port))
    except Exception as error:
        print(f"Simulator smoke check failed: {error}", file=sys.stderr)
        return 1
    broker_mode = "external broker" if args.mqtt_port is not None else "isolated AMQTT (not Docker verification)"
    print("UDP smoke check passed." if args.udp_only else
          f"Simulator smoke passed: HTTP, WebSocket, MQTT/Protobuf both ways ({broker_mode}), UDP, controls, upload, shutdown.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
