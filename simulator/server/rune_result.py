"""Validate Event 3 against communication §2.2.7 and rules tables 5-22/23."""

import re
from decimal import Decimal, InvalidOperation


def rune_metrics(arms, rings, *, completed):
    arm_text, ring_text = str(arms), str(rings)
    minimum_arms, minimum_rings = (5, 1) if completed else (0, 0)
    if not re.fullmatch(r"[0-9]+", arm_text) or not minimum_arms <= Decimal(arm_text) <= 10:
        raise ValueError(f"灯臂数须为 {minimum_arms} 到 10 的整数")
    if re.fullmatch(r"[+]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", ring_text):
        try:
            score = Decimal(ring_text)
            if minimum_rings <= score <= 10:
                return int(Decimal(arm_text)), float(score)
        except InvalidOperation:
            pass
    raise ValueError(f"平均环数须为 {minimum_rings} 到 10 的数值")


def validate_rune_result(param):
    if not isinstance(param, str) or param.count(",") != 1:
        raise ValueError("大机关结果须包含灯臂数和平均环数，用半角逗号分隔")
    rune_metrics(*param.split(","), completed=True)
