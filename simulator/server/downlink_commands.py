# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""网页手工下发。事件由发布器按当前局次提交，面板回显不充当发布回执。"""

from .event_reports import TRIGGERED_EVENT_IDS
from .simulator_services import SimulatorServices


# 这些事件依赖所属阵营或特定操作，不能由通用表单代发。
_EVENT_FORM_HINTS = {
    3: "请在能量机关控制区填写大机关结果并完成激活",
    9: "请在飞镖命中通知区选择命中方和命中目标后提交事件 9",
    10: "事件 10 无参数，请在飞镖闸门区选择阵营并提交开启通知",
    11: "事件 11 无参数，请在基地血量区选择阵营并提交受击通知",
    12: "事件 12 无参数，请在前哨站状态区设置指定阵营的停转",
    13: "事件 13 无参数，请在基地护甲状态区选择阵营并展开护甲",
}


def _send_event(services, data) -> dict:
    event_id = int(str(data.get("event_id", "")))
    if event_id in _EVENT_FORM_HINTS:
        raise ValueError(_EVENT_FORM_HINTS[event_id])

    expected_round = data.get("expected_round")
    if event_id not in TRIGGERED_EVENT_IDS:
        raise ValueError("仅支持 RM27 的 1～16 号事件")
    if type(expected_round) is not int:
        raise ValueError("请使用全局事件通知表单并提交当前局次")
    publisher = services.mqtt_publisher
    if publisher is None:
        raise ValueError("MQTT 未启动，无法发送事件")

    param = data.get("param", "")
    publisher.publish_event(event_id, param, expected_round=expected_round)
    state = services.state_manager
    state.set_last_event_command(event_id, param)
    state.log_event_publish(event_id, param)
    return {}


def _send_block(services, cmd, data, sio, sid) -> dict:
    publisher = services.mqtt_publisher
    if not publisher:
        raise ValueError("MQTT 不可用，未提交自定义字节块")
    if cmd == "start_custom_byte_stream":
        if not sio.manager.is_connected(sid, "/"):
            raise ValueError("网页连接已断开，未启动测试")
        return publisher.start_custom_byte_stream(data, owner=sid)
    return publisher.submit_custom_byte_block(data)


def _send_buff(publisher, cmd, data, sio, sid) -> dict:
    if not publisher:
        raise ValueError("模拟器发布器不可用，请检查连接")
    if cmd == "start_buff_stream":
        if not sio.manager.is_connected(sid, "/"):
            raise ValueError("网页连接已断开，未启动增益测试")
        return publisher.start_buff_stream(data, owner=sid)
    if cmd == "stop_buff_stream":
        return publisher.stop_buff_stream(stream_id=data.get("stream_id"))
    return publisher.submit_buff(data)


def apply_downlink_command(services: SimulatorServices, cmd, data: dict, *, sio, sid) -> dict | None:
    """返回本次回执，未知命令返回 None。连续发送只归启动它的页面所有。"""
    if cmd == "send_event":
        return _send_event(services, data)
    if cmd in ("send_custom_byte_block", "start_custom_byte_stream"):
        return _send_block(services, cmd, data, sio, sid)
    if cmd == "stop_custom_byte_stream":
        return services.mqtt_publisher.stop_custom_byte_stream(stream_id=data.get("stream_id"))
    if cmd in ("send_buff", "clear_buff_record", "start_buff_stream", "stop_buff_stream"):
        return _send_buff(services.mqtt_publisher, cmd, data, sio, sid)
    return None
