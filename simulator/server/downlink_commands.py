# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""网页手工下发。事件由发布器按当前局次提交，面板回显不充当发布回执。"""

from .event_reports import TRIGGERED_EVENT_IDS
from .simulator_services import SimulatorServices


# 这些事件依赖所属阵营或特定操作，不能由通用表单代发。
_EVENT_FORM_HINTS = {
    3: "请在能量机关控制区填写大机关结果并完成激活",
    11: "事件 11 无参数，请通过基地血量操作触发",
    12: "事件 12 无参数，请在前哨站状态区设置指定阵营的停转",
    13: "事件 13 无参数，请在基地护甲状态区选择阵营并展开护甲",
}


def _send_event(services, data) -> dict:
    event_id = int(str(data.get("event_id", "")))
    if event_id in _EVENT_FORM_HINTS:
        raise ValueError(_EVENT_FORM_HINTS[event_id])

    expected_round = data.get("expected_round")
    triggered = event_id in TRIGGERED_EVENT_IDS
    if triggered and type(expected_round) is not int:
        raise ValueError("请使用全局事件通知表单并提交当前局次")
    publisher = services.mqtt_publisher
    if publisher is None:
        raise ValueError("MQTT 未启动，无法发送事件")

    # 新表单交给协议层检查原值。只有旧工具允许先转换成字符串。
    param = data.get("param", "")
    publisher.publish_event(event_id, param if triggered else str(param), expected_round=expected_round)
    state = services.state_manager
    state.set_last_event_command(event_id, param)
    state.log_event_publish(event_id, param)
    return {}


def _send_block(services, data) -> None:
    encoding = str(data.get("encoding", "hex")).strip().lower()
    text = data.get("text_data", "")
    hex_input = data.get("hex_data", "")
    if encoding == "utf8":
        payload = str(text).encode("utf-8")
    else:
        digits = "".join(str(hex_input).replace(",", " ").split())
        payload = bytes.fromhex(digits)

    services.state_manager.set_custom_byte_block(payload, encoding=encoding, hex_data=hex_input, text_data=text)
    if services.mqtt_publisher:
        services.mqtt_publisher.publish_custom_byte_block(payload)


def _send_buff(services, data, default_robot_id) -> None:
    state = services.state_manager
    robot_id = int(data.get("robot_id", default_robot_id))
    if robot_id <= 0:
        robot_id = int(getattr(state, "current_robot_id", None) or default_robot_id)
    remaining_sec = int(data.get("buff_left_time", 0))
    fields = (
        robot_id,
        int(data.get("buff_type", 0)),
        int(data.get("buff_level", 1)),
        int(data.get("buff_max_time", 0)),
        remaining_sec,
    )
    state.set_buff_status(*fields)
    state.log_buff_publish(*fields)
    # 旧面板以剩余 0 秒表示停止发送，仍保留此次编辑。
    if services.mqtt_publisher and remaining_sec != 0:
        services.mqtt_publisher.publish_buff(*fields)


def apply_downlink_command(services: SimulatorServices, cmd, data: dict, *, default_robot_id) -> dict | None:
    """返回应答附加字段，未知命令返回 None。旧面板的两类发送失败仍写入裁判日志。"""
    if cmd == "send_event":
        return _send_event(services, data)
    if cmd not in ("send_custom_byte_block", "send_buff"):
        return None
    try:
        if cmd == "send_buff":
            _send_buff(services, data, default_robot_id)
        else:
            _send_block(services, data)
    except Exception as error:
        topic = "Buff" if cmd == "send_buff" else "CustomByteBlock"
        services.state_manager.log("Referee", f"Publish {topic} failed: {error}", "error")
    return {}
