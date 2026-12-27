# SPDX-License-Identifier: MIT
"""主图传的待发帧。只在发送线程内使用，输出来不及时按原先的截止时刻放行。"""

from collections import deque


class VideoQueue:
    """最多暂存两帧。每次交给调用方后再计时，避免把发送耗时算进下一次等待。"""

    def __init__(self, startup_sec: float, interval_sec: float):
        self.frames = deque()
        self.deadline_sec = None
        self._second_deadline_sec = None
        self._startup_sec = startup_sec
        self._interval_sec = interval_sec
        self._sent = False

    def begin_wait(self, now_sec: float) -> None:
        self.deadline_sec = now_sec + self._startup_sec

    def after_full_queue_send(self, now_sec: float) -> None:
        if self._sent:
            # 两帧共用一个计时起点。第一帧唤醒稍晚时不推迟第二帧。
            self.deadline_sec = now_sec + self._interval_sec
            self._second_deadline_sec = now_sec + 2 * self._interval_sec
        else:
            self.begin_wait(now_sec)
        self._sent = True

    def after_timeout_send(self, now_sec: float) -> None:
        if self._second_deadline_sec is not None and self.frames:
            self.deadline_sec = self._second_deadline_sec
        else:
            self.begin_wait(now_sec)
        self._second_deadline_sec = None
        self._sent = True
