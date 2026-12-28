# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""控制台裁判命令的共同应答。统一拒绝不在 RM27 范围内的操作。"""

from .client_topics import client_reports
from ..protocol.rm27_base_pb2 import PenaltyInfo
from .dart_commands import apply_dart_command
from .downlink_commands import apply_downlink_command
from .map_commands import MapCommands
from .match_commands import apply_match_command
from .robot_commands import apply_robot_command
from .rune_commands import apply_rune_command
from .seat_commands import apply_seat_command
from .structure_commands import apply_structure_command
from .video_commands import apply_video_command


_COMMAND_HANDLERS = (
    apply_structure_command,
    apply_robot_command,
    apply_seat_command,
    apply_video_command,
    apply_rune_command,
    apply_dart_command,
)


def _test_command(services, data):
    publisher = services.mqtt_publisher
    generation = data.get("generation")
    action, topic, enabled = data.get("action"), data.get("topic"), data.get("enabled")
    with publisher._status_publish_lock, publisher._connection_lock:
        traffic = publisher.traffic
        current = traffic.sync(publisher.traffic_scope())
        broker = services.broker
        # 持续断线、拒订属于该编号的接入条件。恢复只认同一项故障，不要求旧连接仍在线。
        if broker and action in ("reject", "offline", "restore"):
            broker.set_fault(action, topic, enabled, data.get("faultRevision"))
            if action != "restore" or generation != current:
                return
        traffic.check(generation)
        if action == "bad_packet":
            if not services.broker or topic not in client_reports(publisher.current_robot_id):
                raise ValueError("请从本机独立席位选择一个下行主题")
            # 未终止的 varint。只注入本机隔离的 Broker，不改上次有效的业务样本。
            if not publisher._can_publish_now():
                raise ValueError("MQTT 未连接")
            receipt = publisher.client.publish(topic, b"\x80", qos=0, retain=False)
            if not publisher._publish_accepted(receipt):
                raise ValueError("坏包未提交")
        elif action == "disconnect":
            if not broker:
                raise ValueError("外部 Broker 不提供断线控制")
            broker.set_fault(action, topic, enabled, data.get("faultRevision"))
        else:
            traffic.configure(generation, action, topic, enabled, publisher.current_robot_id)


def _penalty(services, data):
    publisher = services.mqtt_publisher
    fields = data.get("fields")
    if not isinstance(fields, dict) or fields.keys() - set(PenaltyInfo.DESCRIPTOR.fields_by_name):
        raise ValueError("判罚字段不正确")
    if any(type(value) is not int or not 0 <= value <= 0xffffffff for value in fields.values()):
        raise ValueError("判罚字段应为 0～4294967295 的整数，或留空")
    with publisher._status_publish_lock, publisher._connection_lock:
        publisher.traffic.sync(publisher.traffic_scope())
        publisher.traffic.check(data.get("generation"))
        if reason := publisher._request_wait(services.state_manager.request_context()):
            raise ValueError(reason)
        receipt = publisher._publish("PenaltyInfo", PenaltyInfo(**fields).SerializeToString())
        if not publisher._publish_accepted(receipt):
            raise ValueError("判罚未提交，请检查 MQTT 或主题停发设置")


def register_console_commands(sio, lab, console, simulation) -> None:
    """按应用实例绑定命令。处理器返回 None 表示不识别，空字典也是一次成功处理。"""
    maps = {}

    async def dispatch(sid, cmd, data) -> dict:
        resources = lab.active
        state = resources.state_manager
        if cmd == "link_test":
            _test_command(resources, data)
            return {}
        if cmd == "send_penalty":
            _penalty(resources, data)
            return {}
        if apply_match_command(state, cmd, data):
            return {}
        for handler in _COMMAND_HANDLERS:
            result = handler(resources, cmd, data)
            if result is not None:
                return result

        if state not in maps:
            maps[state] = MapCommands(resources, sio)
        result = await maps[state].apply(cmd, data)
        if result is not None:
            return result
        result = apply_downlink_command(resources, cmd, data, sio=sio, sid=sid)
        if result is not None:
            return result

        if cmd == "set_current_robot":
            await simulation.select_robot(data.get("robot_id"))
        elif cmd == "reset_all":
            state.reset_all()
        else:
            raise ValueError("控制台指令缺失或无法识别，请刷新后重试")
        return {}

    @sio.event
    async def referee_command(sid, data=None, *extra):
        state = lab.active.state_manager
        try:
            if extra or not isinstance(data, dict):
                raise ValueError("控制台请求格式有误，请刷新页面后重试")
            if data.pop("_selection", lab.selection) != lab.selection:
                raise ValueError("当前测试对象已切换，未应用之前的输入")
            cmd = data.get("command")
            if cmd not in (
                "send_custom_byte_block", "start_custom_byte_stream", "set_robot_path_plan",
                "set_map_click_info", "set_radar_info",
            ):
                print(f"收到指令: {cmd}, 数据: {data}")
            state.log("WebConsole", f"Command: {cmd}", type="command")
            details = await dispatch(sid, cmd, data)
            await sio.emit("update", console.snapshot())
            return {"ok": True, **details}
        except (TypeError, ValueError, OverflowError) as error:
            state.log("WebConsole", str(error), type="error")
            return {"ok": False, "error": str(error)}
