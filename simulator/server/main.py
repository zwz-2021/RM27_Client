"""开发用 RM27 模拟服务器入口。解析参数和检查依赖时不创建监听器或后台任务。"""

from __future__ import annotations

import argparse
import asyncio
import importlib
import json
import os
import shutil
import socket
import struct
import sys
import uuid
from pathlib import Path

if __package__:
    from .roster import CLIENT_IDS
else:
    # 兼容直接运行此文件进行 MQTT 探测。
    from roster import CLIENT_IDS


DEFAULT_HOST = "127.0.0.1"
DEFAULT_MQTT_PORT = 3333
DEFAULT_WEB_PORT = 8000
CHECK_MODULES = (
    "fastapi", "socketio", "uvicorn", "amqtt.broker", "multipart", "paho.mqtt.client",
    "simulator.protocol.rm27_base_pb2", "simulator.server.app",
)
CHECK_ASSETS = (
    "server/config.json",
    "tools/video_sender.py",
    "server/static/index.html",
    "server/static/app.js",
    "server/static/rune_scenario.js",
    "server/static/console_bench.js",
    "server/static/console_session.js",
    "server/static/console_snapshot.js",
    "server/static/console_simulation.js",
    "server/static/console_robots.js",
    "server/static/console_minimap.js",
    "server/static/console_drawing.js",
    "server/static/console_match.js",
    "server/static/console_logistics.js",
    "server/static/console_structures.js",
    "server/static/console_events.js",
    "server/static/console_modules.js",
    "server/static/console_robot_static.js",
    "server/static/console_status_fields.js",
    "server/static/console_robot_dynamic.js",
    "server/static/console_injury.js",
    "server/static/console_mechanism.js",
    "server/static/console_buff.js",
    "server/static/console_bytes.js",
    "server/static/console_rune.js",
    "server/static/console_sentry.js",
    "server/static/console_dart.js",
    "server/static/console_video.js",
    "server/static/console_robot_details.js",
    "server/static/style.css",
    "server/static/seat_sample.js",
    "server/static/performance_sample.js",
    "server/static/sentry_status_sample.js",
    "server/static/dart_status_sample.js",
    "server/static/tech_core_motion_state_sample.js",
    "server/static/minimap_bg.png",
    "server/static/map_geometry.js",
    # 地图编辑器须在 app.js 之前注册，缺文件时在监听端口前报告。
    "server/static/path_sample.js",
    "server/static/map_click_sample.js",
    "server/static/radar_sample.js",
    "server/static/vendor/vue.min.js",
    "server/static/vendor/socket.io.min.js",
)


def port(value) -> int:
    number = int(value)
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError("port must be in 1..65535")
    return number


def robot_id(value) -> int:
    number = int(value)
    if number not in CLIENT_IDS:
        raise argparse.ArgumentTypeError("请选择重装、步兵 1、步兵 2 或指挥手，红方 1/3/4/6，蓝方 101/103/104/106")
    return number


def _probe_connect_packet() -> bytes:
    # 仅连接、不订阅。MQTT 3.1.1，清洁会话，保活 10 秒。固定长度的临时 ID 使剩余长度只占一字节。
    client_id = ("rm27_probe_" + uuid.uuid4().hex[:12]).encode("ascii")
    header = b"\x00\x04MQTT\x04\x02\x00\x0a"
    body = header + struct.pack("!H", len(client_id)) + client_id
    return b"\x10" + bytes([len(body)]) + body


def _accepted_connection(connection: socket.socket) -> bool:
    expected = b"\x20\x02\x00\x00"
    response = bytearray()
    while len(response) < len(expected):
        chunk = connection.recv(len(expected) - len(response))
        if not chunk:
            return False
        response.extend(chunk)
    return response == expected


def probe_mqtt(host, mqtt_port, timeout=2) -> bool:
    """timeout 为单次套接字超时秒数。只有收到接受连接的 CONNACK 并正常发送断开包才返回 True。"""
    packet = _probe_connect_packet()
    try:
        with socket.create_connection((host, int(mqtt_port)), timeout=timeout) as connection:
            connection.settimeout(timeout)
            connection.sendall(packet)
            if not _accepted_connection(connection):
                return False
            connection.sendall(b"\xe0\x00")
            return True
    except (OSError, ValueError):
        return False


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="RM27 客户端测试台，MQTT 与 HEVC 图传")
    parser.add_argument("--check", action="store_true", help="只检查 Python 依赖和模拟器资源")
    parser.add_argument("--probe-mqtt", nargs=2, metavar=("HOST", "PORT"), help="检查 MQTT 连接后退出")
    parser.add_argument("--local-broker", action="store_true", help="本机按接入编号独立分发，启动脚本默认开启")
    parser.add_argument("--target-ip", default=os.getenv("RM_SIM_TARGET_IP", DEFAULT_HOST))
    parser.add_argument("--mqtt-host", default=os.getenv("RM_SIM_MQTT_HOST", DEFAULT_HOST))
    parser.add_argument("--mqtt-port", type=port, default=os.getenv("RM_SIM_MQTT_PORT", str(DEFAULT_MQTT_PORT)))
    parser.add_argument("--web-host", default=os.getenv("RM_SIM_WEB_HOST", DEFAULT_HOST))
    parser.add_argument("--web-port", type=port, default=os.getenv("RM_SIM_WEB_PORT", str(DEFAULT_WEB_PORT)))
    parser.add_argument("--current-robot-id", type=robot_id, default=os.getenv("RM_SIM_CURRENT_ROBOT_ID", "1"))
    return parser


def check_environment() -> None:
    """先核对依赖，再按模拟器目录查找资源。与调用时的工作目录无关。"""
    if sys.version_info < (3, 11):
        raise RuntimeError("Python 3.11 or newer is required")
    for name in CHECK_MODULES:
        importlib.import_module(name)
    root = Path(__file__).resolve().parents[1]
    for relative in CHECK_ASSETS:
        if not (root / relative).is_file():
            raise RuntimeError(f"Missing simulator asset: {relative}")
    json.loads((root / "server/config.json").read_text(encoding="utf-8"))


def _print_capabilities() -> None:
    from .mqtt_publisher import TRIGGERED_EVENT_IDS

    print("RM27 客户端测试台。按席位提供 MQTT 下行、请求观察和 HEVC 图传。")
    print("模拟器网页已接入的 RM27 全局事件编号：" + "、".join(map(str, TRIGGERED_EVENT_IDS)) + "。")


def _serve(args) -> None:
    # 先检查网页端口。只有进入服务生命周期后才启动 MQTT、视频和状态线程。
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind((args.web_host, args.web_port))

    import uvicorn
    from .app import create_app

    application = create_app(args)
    config = uvicorn.Config(
        application, host=args.web_host, port=args.web_port, timeout_graceful_shutdown=3,
    )
    server = uvicorn.Server(config)
    application.fastapi_app.state.request_exit = lambda: setattr(server, "should_exit", True)
    print(f"Web: http://{args.web_host}:{args.web_port}; MQTT: {args.mqtt_host}:{args.mqtt_port}")
    if sys.platform == "win32":
        # 浏览器强制关闭 WebSocket 时，Windows Proactor 可能在处理 10054 时漏掉断开通知，
        # 导致等待 HTTP 连接退出的过程卡住。FFmpeg 使用独立线程，主循环只需处理套接字。
        with asyncio.Runner(loop_factory=asyncio.SelectorEventLoop) as runner:
            runner.run(server.serve())
    else:
        server.run()


def main(argv=None) -> int:
    args = build_parser().parse_args(argv)
    if args.probe_mqtt:
        accepted = probe_mqtt(*args.probe_mqtt)
        print("MQTT CONNECT accepted" if accepted else "MQTT CONNECT failed")
        return 0 if accepted else 1
    try:
        check_environment()
        _print_capabilities()
        if args.check:
            print("Simulator dependency and asset check passed; no listeners or workers started.")
            print(f"FFmpeg: {shutil.which('ffmpeg') or 'not found (required for video)'}")
            print(f"Docker: {shutil.which('docker') or 'not found (required for Compose Broker deployment)'}")
            return 0
        _serve(args)
        return 0
    except (ImportError, RuntimeError, OSError, ValueError) as error:
        print(f"Simulator failed: {error}", file=sys.stderr)
        if isinstance(error, ImportError):
            print("Install: powershell -ExecutionPolicy Bypass -File simulator/scripts/start.ps1 -Install", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        return 0


if __name__ == "__main__":
    raise SystemExit(main())
