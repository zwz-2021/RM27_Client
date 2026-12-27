# SPDX-License-Identifier: MIT
# 兼容工具沿用 RM26 模拟器。Copyright (c) 2026 Fudan University EGA Team.
"""模拟器 MQTT 上行入口。订阅与处理共用一张表，主题匹配不代表允许执行。"""

from __future__ import annotations

from typing import TYPE_CHECKING

from ..protocol import robomaster_pb2 as legacy
from ..protocol.optional_scalars import decode_optional_scalars
from ..protocol.rm27_base_pb2 import KeyboardMouseControl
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


def _deploy_mode(publisher, client, msg):
    command = legacy.HeroDeployModeEventCommand.FromString(msg.payload)
    status = int(command.mode == 1)
    team = publisher._current_team_name()
    state = publisher.state_manager
    print(f"MQTTPublisher: HeroDeployModeEventCommand mode={command.mode} -> status={status}")
    if hasattr(state, "set_deploy_mode_status"):
        state.set_deploy_mode_status(status, team)
    if hasattr(state, "log_deploy_mode_publish"):
        state.log_deploy_mode_publish(status, source="MQTT", team=team)
    publisher.publish_deploy_mode_status_sync(status, team=team)


def _air_support(publisher, client, msg):
    command = legacy.AirSupportCommand.FromString(msg.payload)
    state = publisher.state_manager
    if hasattr(state, "handle_air_support_command"):
        state.handle_air_support_command(publisher._current_team_name(), command.command_id)
    publisher._publish_air_support_status_sync(state.get_state())
    name = {0: "cancel", 1: "free", 2: "paid"}.get(command.command_id, "unknown")
    print(f"MQTTPublisher: AirSupportCommand command_id={command.command_id} name={name}")


def _observe(publisher, client, msg):
    publisher._receive_observed_request(client, msg)


# 保留原有订阅次序。英雄部署和空中支援仅供旧工具使用，不属于 RM27 的请求清单。
REQUEST_ROUTES = {
    "KeyboardMouseControl": _keyboard_mouse,
    "CustomControl": _custom_control,
    "MapClickCmd": lambda owner, client, msg: owner._receive_map_click_cmd(msg),
    "AssemblyCommand": _observe,
    "RobotPerformanceSelectionCommand": _observe,
    "CommonCommand": lambda owner, client, msg: owner._receive_common_command(msg.payload),
    "HeroDeployModeEventCommand": _deploy_mode,
    "RuneActivateCommand": lambda owner, client, msg: owner._receive_rune_request(client, msg),
    "DartCommand": _observe,
    "SentryCtrlCommand": lambda owner, client, msg: owner._receive_sentry_request(client, msg),
    "AirSupportCommand": _air_support,
}


def dispatch_request(publisher: MQTTPublisher, client: Client, msg: MQTTMessage) -> None:
    """同步借用当前包。拒绝错误输入并隔离单包异常，不中断 Paho 接收线程。"""
    handler = REQUEST_ROUTES.get(msg.topic)
    if handler is None:
        return
    if handler in (_keyboard_mouse, _deploy_mode, _air_support):
        if not isinstance(msg.payload, (bytes, bytearray)):
            return
        print(f"MQTTPublisher: 收到消息 [{msg.topic}]: {len(msg.payload)} bytes")
    try:
        handler(publisher, client, msg)
    except ValueError as exc:
        label = "机关开启请求" if msg.topic == "RuneActivateCommand" else msg.topic
        print(f"MQTTPublisher: 拒绝 {label}，{exc}")
    except Exception as exc:
        print(f"MQTTPublisher: 处理 {msg.topic} 请求失败，{exc}")
