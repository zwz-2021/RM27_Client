# SPDX-License-Identifier: MIT
"""网页启动的定时样本。发布器持有连接锁时才能读取或修改。"""


class SampleStream:
    """记录启动者、连接与局次代次。deadline 是单调时钟的秒数，None 表示未运行。"""

    def __init__(self):
        self.stream_id = 0
        self.count = 0
        self.owner = None
        self.generation = None
        self.connection = None
        self.deadline = None
        self.reason = ""
        self.waiting = False
        self.payload = None

    @property
    def active(self) -> bool:
        # 自定义字节缺项也是合法样本，不能按 payload 是否为空推断状态。
        return self.owner is not None

    def _start(self, owner, payload, generation, connection, deadline_seconds: float) -> None:
        self.stream_id += 1
        self.owner = owner
        self.payload = payload
        self.generation = generation
        self.connection = connection
        self.count = 1  # 启动前首包已被本机接受。
        self.deadline = deadline_seconds
        self.reason = ""
        self.waiting = False

    def stop(self, reason: str) -> None:
        if not self.active:
            return
        self.owner = None
        self.payload = None
        self.deadline = None
        self.waiting = False
        self.reason = reason

    def request_stop(self, stream_id, owner, label: str) -> dict:
        """网页断开只终止自己启动的样本，手动停止须匹配当前编号。"""
        if owner is not None:
            if owner == self.owner:
                self.stop("启动测试的网页已断开")
        elif type(stream_id) is not int or stream_id != self.stream_id:
            raise ValueError(f"{label}已切换，请核对当前状态")
        else:
            self.stop("手动停止")
        return self.status()

    def status(self) -> dict:
        return {
            "active": self.active,
            "stream_id": self.stream_id,
            "count": self.count,
            "waiting": self.waiting,
            "reason": self.reason,
        }
