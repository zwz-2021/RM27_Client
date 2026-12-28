"""本机联测读数。只记本局本席最近的请求，不把 MQTT 提交当成操作生效。"""

from __future__ import annotations

import threading
import time
from collections import deque
from uuid import uuid4

from .client_topics import client_reports, client_requests


class ConsoleTraffic:
    """状态和 Paho 线程共用。调用方传入本次代次，锁内不访问发布器与状态表。"""

    def __init__(self):
        self._lock = threading.RLock()
        self._scope = None
        self._reset(None)

    def _reset(self, scope):
        self._scope = scope
        self._reports = {}
        self._requests = deque(maxlen=20)
        self._counts = {}
        self._paused = set()
        self._observing = False
        self._wrong_id = False
        self._generation = uuid4().hex

    def sync(self, scope) -> str:
        with self._lock:
            if scope != self._scope:
                self._reset(scope)
            return self._generation

    def check(self, generation):
        if generation != self._generation:
            raise ValueError("席位、局次或连接已变化，请使用最新的测试面板")

    def configure(self, generation, action, topic, enabled, robot_id):
        with self._lock:
            self.check(generation)
            if type(enabled) is not bool:
                raise ValueError("请明确是否启用")
            if action == "pause" and topic in client_reports(robot_id):
                if enabled:
                    self._paused.add(topic)
                else:
                    self._paused.discard(topic)
            elif action == "observe":
                self._observing = enabled
            elif action == "mismatch":
                self._wrong_id = enabled
            elif action == "restore":
                self._paused.clear()
                self._wrong_id = self._observing = False
            else:
                raise ValueError("本席不支持这项测试")

    def paused(self, topic):
        with self._lock:
            return topic in self._paused

    def mismatch(self):
        with self._lock:
            return self._wrong_id

    def observing(self):
        with self._lock:
            return self._observing or self._wrong_id

    def submitted(self, generation, topic, payload, qos):
        with self._lock:
            if generation == self._generation:
                previous = self._reports.get(topic)
                self._reports[topic] = {
                    "count": previous["count"] + 1 if previous else 1,
                    "bytes": len(payload), "qos": qos, "time": time.time(),
                }

    def received(self, generation, topic, fields, outcome, size):
        with self._lock:
            if generation != self._generation:
                return
            self._counts[topic] = self._counts.get(topic, 0) + 1
            entry = {
                "topic": topic, "time": time.time(), "fields": fields, "outcome": outcome, "bytes": size,
            }
            # 连续输入只保留最新一帧，避免淹没装配和资源请求。
            if topic in ("CustomControl", "KeyboardMouseControl") and self._requests and self._requests[0]["topic"] == topic:
                self._requests.popleft()
            self._requests.appendleft(entry)

    def snapshot(self, scope, robot_id):
        with self._lock:
            return {
                "generation": self.sync(scope),
                "reports": client_reports(robot_id), "requests": client_requests(robot_id),
                "sent": self._reports.copy(), "counts": self._counts.copy(), "recent": list(self._requests),
                "paused": sorted(self._paused), "observe": self._observing, "mismatch": self._wrong_id,
            }
