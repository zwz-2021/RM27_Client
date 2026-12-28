# SPDX-License-Identifier: MIT
"""§5.7.3 模拟发射站时钟。只由模拟服务器使用，窗口和余量不写入协议报文。"""

from dataclasses import dataclass


GRANT_SECONDS = (30, 240)
OPENING_SECONDS = 7  # 原文为约 7 秒，模拟器以整秒推进。
FIRST_COOLDOWN_SECONDS = 15
LAUNCH_SECONDS = 30
DETECTION_SECONDS = 40


def battle_seconds(game: dict) -> int | None:
    elapsed = game.get("stage_elapsed_sec")
    if game.get("current_stage") != 4 or type(elapsed) is not int or not 0 <= elapsed < 420:
        return None
    return elapsed


@dataclass
class DartClock:
    used: int = 0
    opening_until: int | None = None
    opened_at: int | None = None
    cooldown_until: int = 0
    active: bool = False

    def remaining(self, elapsed: int) -> int:
        granted = sum(elapsed >= at for at in GRANT_SECONDS)
        return max(0, granted - self.used)

    def start_opening(self, elapsed: int) -> None:
        if self.active or self.remaining(elapsed) == 0 or elapsed < self.cooldown_until:
            raise ValueError("闸门使用中、机会不足或首次关闸仍在冷却")
        self.used += 1
        self.active = True
        self.opened_at = None
        self.opening_until = elapsed + OPENING_SECONDS

    def finish_opening(self, elapsed: int) -> bool:
        """跨过多个比赛秒也从原定到位时刻计窗，不能用本次读取时间续期。"""
        if self.opening_until is None or elapsed < self.opening_until:
            return False
        self.opened_at = self.opening_until
        self.opening_until = None
        return True

    def observe_edit(self, gate: int | None, elapsed: int | None) -> None:
        # 只有明确闭闸才开始冷却。手填已开不能凭空生成可发射窗口。
        if not self.active:
            return
        if gate != 1:
            self.opening_until = None
        if gate == 0 and elapsed is not None:
            self.active = False
            if self.used == 1:
                self.cooldown_until = elapsed + FIRST_COOLDOWN_SECONDS

    def snapshot(self, elapsed: int | None) -> dict | None:
        if elapsed is None:
            return None
        age = None if self.opened_at is None else elapsed - self.opened_at
        timed = age is not None and age >= 0
        return {
            "remaining": self.remaining(elapsed),
            "used": self.used,
            "cooldownSeconds": max(0, self.cooldown_until - elapsed),
            "launchSeconds": max(0, LAUNCH_SECONDS - age) if timed and self.active else 0,
            "detectionSeconds": max(0, DETECTION_SECONDS - age) if timed else 0,
        }
