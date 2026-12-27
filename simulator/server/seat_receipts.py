# SPDX-License-Identifier: MIT
"""模拟器席位同步使用的局次和身份回执。QoS 1 入队后还需等发布确认。"""

import time
from typing import Optional


SEAT_ACK_TIMEOUT_SECONDS = 0.1


class SeatPrerequisite:
    """由发布线程在状态锁内管理。同一代次只跟踪第一条可用的回执。"""

    def __init__(self):
        self.clear()

    def clear(self) -> None:
        self._context = None
        self._receipt = None

    def _confirmed(self) -> Optional[bool]:
        try:
            value = self._receipt.is_published()
            return value if type(value) is bool else None
        except (AttributeError, TypeError, RuntimeError, ValueError):
            return None

    def remember(self, generation, value: int, receipt) -> bool:
        """切换席位或局次后即使编号相同也要重新确认。返回是否替换了回执。"""
        context = generation, value
        # False 表示仍在等待，不能用后续消息越过它。只有无效回执才允许替换。
        if self._context == context and self._confirmed() is not None:
            return False
        self._context = context
        self._receipt = receipt
        return True

    def ready(self, generation, value: int) -> bool:
        return self._context == (generation, value) and self._confirmed() is True


def wait_for_seat_receipts(round_receipt, identity_receipt) -> None:
    """在全部发布锁外等待，两份回执共用 100 ms。超时由调用方跳过本周期。"""
    deadline_seconds = time.monotonic() + SEAT_ACK_TIMEOUT_SECONDS
    for receipt in (round_receipt, identity_receipt):
        if receipt.is_published() is True:
            continue
        remaining_seconds = deadline_seconds - time.monotonic()
        if remaining_seconds > 0:
            receipt.wait_for_publish(timeout=remaining_seconds)
        # Paho 超时和成功都可能返回 None，必须重新读取确认状态。
        if receipt.is_published() is not True:
            raise ValueError("局次或身份尚未确认，等待下一周期")
