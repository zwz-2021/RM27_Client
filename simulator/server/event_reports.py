# SPDX-License-Identifier: MIT
"""RM27 通信 §2.2.7 的模拟器事件参数和报文。阵营、冷却与局次在提交时检查。"""

from ..protocol import rm27_base_pb2 as pb
from .rune_result import validate_rune_result


TRIGGERED_EVENT_PARAMS = {
    2: ("11", "111"),
    4: ("1", "2"),
    5: ("1", "2", "3", "4"),
    6: ("1", "2", "3", "4"),
    7: ("1", "2"),
    8: ("1", "2"),
    15: tuple("012345678"),
}
PARAMETERLESS_EVENT_IDS = (10, 11, 12, 13, 14, 16)
TRIGGERED_EVENT_IDS = tuple(sorted((*TRIGGERED_EVENT_PARAMS, *PARAMETERLESS_EVENT_IDS, 1, 3, 9)))
# 附录二保留 2 和 102，不能作为淘汰事件的机器人编号。
ELIMINATION_ROBOT_IDS = tuple(
    str(offset + role)
    for offset in (0, 100)
    for role in (1, 3, 4, 5, 6, 7, 8, 9, 10, 11)
)
# 已在专用提交路径处理过的事件不能从演示队列再发一遍。
DIRECT_EVENT_IDS = (1, 2, 9, 10, 12)


def validate_manual_event(event_id: int, param: str) -> None:
    """仅用于已接入的手动触发入口。参数错误或需走阵营专用入口时抛出 ValueError。"""
    if event_id == 1:
        ids = param.split(",") if isinstance(param, str) else []
        if len(ids) != 2 or any(value.lstrip("0") not in ELIMINATION_ROBOT_IDS for value in ids):
            raise ValueError("事件 1 参数须为被淘汰方和淘汰方的有效机器人编号，用英文逗号分隔")
        return
    if event_id == 3:
        validate_rune_result(param)
        return
    if event_id == 9:
        raise ValueError("事件 9 请通过飞镖命中通知提交命中方和命中目标")
    if event_id == 10:
        raise ValueError("事件 10 请通过对应阵营的飞镖闸门开启通知触发")
    if event_id == 11:
        if param != "":
            raise ValueError("事件 11 无参数")
        return
    if event_id == 12:
        if param != "":
            raise ValueError("事件 12 无参数")
        raise ValueError("事件 12 请通过对应阵营的前哨站状态触发")
    if event_id == 13:
        if not isinstance(param, str) or param != "":
            raise ValueError("事件 13 无参数")
        raise ValueError("事件 13 请通过对应阵营的基地护甲状态触发")
    if event_id in PARAMETERLESS_EVENT_IDS:
        if not isinstance(param, str) or param != "":
            raise ValueError(f"事件 {event_id} 未定义参数值，请省略参数或使用空字符串")
        return

    allowed = TRIGGERED_EVENT_PARAMS[event_id]
    if param not in allowed:
        raise ValueError(f"事件 {event_id} 的参数须为字符串：{'、'.join(allowed)}")


def event_payload(event_id: int, param: str) -> bytes:
    """无参数事件省略字段 2，避免把未提供参数写成显式空串。"""
    message = pb.Event(event_id=event_id)
    if event_id not in PARAMETERLESS_EVENT_IDS:
        message.param = param
    return message.SerializeToString()
