"""能量机关过程读数（§2.2.27）和成功成绩（事件 3，规则表 5-22/23）。"""

import re
import struct
from decimal import Decimal, InvalidOperation


LARGE_RUNE = "大能量机关"


def _check_ring_precision(score):
    # 用十进制原值判断是否非零，避免极小数在转 float 前就丢失。
    if score and struct.unpack("<f", struct.pack("<f", float(score)))[0] == 0:
        raise ValueError("平均环数过小，转换为 float32 后会变为 0")


def rune_sync_fields(rune):
    """事件 4 待补发时只同步状态，避免把成功成绩当作过程读数。"""
    if not isinstance(rune, dict):
        raise ValueError("没有对应方的机关记录")
    status = rune.get("rune_status")
    pending = rune.get("result_pending", False)
    if status is not None and (type(status) is not int or status not in (1, 2, 3)):
        raise ValueError("机关状态须为 1、2 或 3")
    fields = {} if status is None else {"rune_status": status}
    if type(pending) is not bool:
        raise ValueError("机关结果提交状态无效")
    if pending:
        return fields

    arms = rune.get("activated_arms")
    rings = rune.get("average_rings")
    if arms is not None:
        if type(arms) is not int or not 0 <= arms <= 10:
            raise ValueError("灯臂数须为 0 到 10 的整数")
        fields["activated_arms"] = arms
    if rings is not None:
        if type(rings) not in (int, float) or not 0 <= rings <= 10:
            raise ValueError("平均环数须为 0 到 10 的有限数值")
        if rings and (status != 2 or rune.get("last_rune_activation") != LARGE_RUNE):
            raise ValueError("只有正在激活的大机关可报告非零平均环数")
        _check_ring_precision(rings)
        fields["average_rings"] = rings
    return fields


def _ring_score(text: str, minimum: int) -> Decimal:
    message = f"平均环数须为 {minimum} 到 10 的数值"
    if not re.fullmatch(r"[+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", text):
        raise ValueError(message)
    try:
        score = Decimal(text)
    except InvalidOperation as error:
        raise ValueError(message) from error
    if not minimum <= score <= 10:
        raise ValueError(message)
    return score


def rune_metrics(arms, rings, *, completed):
    """过程允许零。大机关成功需至少 5 臂、1 环，返回灯臂数和平均环数。"""
    arm_text = str(arms)
    minimum_arms, minimum_rings = (5, 1) if completed else (0, 0)
    if not re.fullmatch(r"[0-9]+", arm_text) or not minimum_arms <= Decimal(arm_text) <= 10:
        raise ValueError(f"灯臂数须为 {minimum_arms} 到 10 的整数")
    score = _ring_score(str(rings), minimum_rings)
    if not completed:
        _check_ring_precision(score)
    return int(Decimal(arm_text)), float(score)


def validate_rune_result(param):
    if not isinstance(param, str) or param.count(",") != 1:
        raise ValueError("大机关结果须包含灯臂数和平均环数，用半角逗号分隔")
    rune_metrics(*param.split(","), completed=True)
