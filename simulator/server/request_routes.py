# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Fudan University EGA Team.
"""模拟器 MQTT 上行入口。订阅与处理共用一张表，主题匹配不代表允许执行。"""

from __future__ import annotations

from typing import TYPE_CHECKING

import math

from ..protocol import rm27_base_pb2 as wire
from ..protocol.optional_scalars import decode_optional_scalars
from ..protocol.rm27_base_pb2 import KeyboardMouseControl
from .client_topics import client_requests
from .custom_control import decode_custom_control

if TYPE_CHECKING:
    from paho.mqtt.client import Client, MQTTMessage

    from .mqtt_publisher import MQTTPublisher


def _custom_control(publisher, client, msg):
    # 只读原始块长度，不解读队内的控制器载荷。
    data = decode_custom_control(msg.payload)
    detail = "未提供 data" if data is None else f"data 为 {len(data)} 字节"
    print(f"MQTTPublisher: CustomControl 格式通过，{detail}")


def _keyboard_mouse(publisher, client, msg):
    # §2.2.1 记录实收相对量。未填与 false、0 各自保留，不参与控制。
    fields = decode_optional_scalars(msg.payload, KeyboardMouseControl.DESCRIPTOR)
    mouse = tuple(fields.get(name) for name in ("mouse_x", "mouse_y", "mouse_z"))
    buttons = tuple(fields.get(name) for name in ("left_button_down", "right_button_down", "mid_button_down"))
    mask = fields.get("keyboard_value")
    keys = "未提供" if mask is None else f"0x{mask:04x}"
    print(f"MQTTPublisher: KeyboardMouseControl mouse={mouse} buttons={buttons} keyboard={keys}")


def _observe(publisher, client, msg):
    publisher._receive_observed_request(client, msg)


REQUEST_ROUTES = {
    "KeyboardMouseControl": _keyboard_mouse,
    "CustomControl": _custom_control,
    "MapClickCmd": lambda owner, client, msg: owner._receive_map_click_cmd(msg),
    "AssemblyCommand": _observe,
    "RobotPerformanceSelectionCommand": _observe,
    "CommonCommand": lambda owner, client, msg: owner._receive_common_command(client, msg),
    "RuneActivateCommand": lambda owner, client, msg: owner._receive_rune_request(client, msg),
    "DartCommand": _observe,
    "SentryCtrlCommand": lambda owner, client, msg: owner._receive_sentry_request(client, msg),
}


def _fields(topic, payload):
    """仅用于本机核对。保留显式零、七字节名单和控制器原始字节，不解释队内载荷。"""
    values = {}
    for field, value in getattr(wire, topic).FromString(payload).ListFields():
        if isinstance(value, bytes):
            value = list(value) if field.name == "robot_id" else value[:60].hex(" ")
        elif isinstance(value, float) and not math.isfinite(value):
            value = str(value)
        values[field.name] = value
    return values


def dispatch_request(publisher: MQTTPublisher, client: Client, msg: MQTTMessage) -> None:
    """只在当前连接执行一次。记录实际接收与拒绝原因，无需把队内字节写入日志。"""
    handler = REQUEST_ROUTES.get(msg.topic)
    if handler is None:
        return
    traffic = publisher.traffic
    generation = traffic.sync(publisher.traffic_scope())
    fields = {}
    size = 0
    try:
        if not isinstance(msg.payload, (bytes, bytearray)):
            raise ValueError("报文格式错误")
        size = len(msg.payload)
        if getattr(msg, "retain", False):
            raise ValueError("不处理留存报文")
        if getattr(msg, "qos", 0) not in (0, 1):
            raise ValueError("QoS 超过协议范围")
        fields = _fields(msg.topic, msg.payload)
        if msg.topic in ("KeyboardMouseControl", "RuneActivateCommand"):
            # 只供独立协议样本，三席没有键鼠控车或机关开启权限。
            if msg.topic == "KeyboardMouseControl":
                handler(publisher, client, msg)
            elif msg.payload != wire.RuneActivateCommand(activate=1).SerializeToString():
                raise ValueError("机关开启参数不正确")
            outcome = "仅核对协议，未执行"
        elif msg.topic not in client_requests(publisher.current_robot_id):
            raise ValueError("本席不允许此操作")
        elif traffic.observing():
            outcome = "只记录，未执行或回复"
        else:
            handler(publisher, client, msg)
            outcome = {
                "CustomControl": "已收控制字节，机端动作未知",
                "AssemblyCommand": "已收请求，等待裁判结果",
                "RobotPerformanceSelectionCommand": "已收请求，等待方式同步",
                "MapClickCmd": "已收请求，等待标记同步",
                "SentryCtrlCommand": "已提交干预结果",
                "DartCommand": "模拟裁判已处理，请核对时钟和闸门",
                "CommonCommand": "已受理，请核对资源和复活状态",
            }[msg.topic]
    except Exception as exc:
        outcome = f"拒绝 · {exc}"
        print(f"MQTTPublisher: 拒绝 {msg.topic}，{exc}")
    traffic.received(generation, msg.topic, fields, outcome, size)
