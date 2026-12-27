# SPDX-License-Identifier: MIT
"""增益首包后每秒更新一次剩余秒数，过期即停。"""

from .sample_stream import SampleStream


class BuffStream(SampleStream):
    PERIOD_SECONDS = 1

    @property
    def sample(self):
        return self.payload

    def begin(self, owner, sample, generation, connection, now):
        """复制首包，按单调时钟秒数计算绝对到期时间。"""
        self._start(owner, dict(sample), generation, connection, now + self.PERIOD_SECONDS)
        self.started = now
        self.expires = now + sample["buff_left_time"]

    def due(self, now):
        if not self.active or now < self.deadline:
            return None
        if now >= self.expires:
            self.stop("已到期")
            return None
        # 浮点减法在整秒附近会舍入，按与到期时间相同的绝对时刻校正。
        elapsed_seconds = int(now - self.started)
        if now < self.started + elapsed_seconds:
            elapsed_seconds -= 1
        elif now >= self.started + (elapsed_seconds + 1):
            elapsed_seconds += 1
        remaining_seconds = self.sample["buff_left_time"] - elapsed_seconds
        return {**self.sample, "buff_left_time": remaining_seconds}

    def advance(self, now, *, waiting):
        self.waiting = waiting
        if not waiting:
            self.count += 1
        # 超时不补发。倒计时到零即停，手动填写的零值仍可单独发送。
        self.deadline = min(now + self.PERIOD_SECONDS, self.expires)
