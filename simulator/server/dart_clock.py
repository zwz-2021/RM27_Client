# SPDX-License-Identifier: MIT
"""§5.7.3 模拟发射站时钟。只由模拟服务器使用，窗口和余量不写入协议报文。"""

from dataclasses import dataclass


DARTS_PER_ROUND = 4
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
    darts_left: int = DARTS_PER_ROUND
    outpost_shot_at: int | None = None
    outpost_hit: bool = False
    retargeted: bool = False

    def remaining(self, elapsed: int) -> int:
        granted = sum(elapsed >= at for at in GRANT_SECONDS)
        return max(0, granted - self.used)

    def start_opening(self, elapsed: int) -> None:
        if self.active or self.remaining(elapsed) == 0 or elapsed < self.cooldown_until:
            raise ValueError("闸门使用中、机会不足或首次关闸仍在冷却")
        self.used += 1
        self.active = True
        self.outpost_shot_at = None
        self.outpost_hit = False
        self.retargeted = False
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

    def window_left(self, elapsed: int, limit_seconds: int) -> int:
        if self.opened_at is None or elapsed < self.opened_at:
            return 0
        return max(0, limit_seconds - (elapsed - self.opened_at))

    def launch_seconds(self, elapsed: int) -> int:
        return self.window_left(elapsed, LAUNCH_SECONDS) if self.active else 0

    def confirm_launch(self, gate: int, target: int, elapsed: int | None) -> None:
        # 闭闸或发射窗到期都不能再发射。检测窗可继续，不据此续时。
        if gate != 2 or elapsed is None or not self.launch_seconds(elapsed):
            raise ValueError("闸门未完全开启或不在本次发射窗")
        if not self.darts_left:
            raise ValueError("本局飞镖已用尽")
        self.darts_left -= 1
        if target == 1:
            self.outpost_shot_at = elapsed

    def can_record_hit(self, elapsed: int | None) -> bool:
        return (
            self.active and not self.retargeted and not self.outpost_hit
            and elapsed is not None and self.outpost_shot_at is not None and elapsed >= self.outpost_shot_at
            and self.window_left(elapsed, DETECTION_SECONDS) > 0
        )

    def retarget(self, sample: dict, target: int) -> None:
        if (sample["open"] != 2 or sample["target_id"] != 1 or target not in range(2, 6)
                or not self.active or not self.outpost_hit or self.retargeted):
            raise ValueError("需在本次开启期间命中前哨，且只可改选一次基地目标")
        self.retargeted = True

    def snapshot(self, elapsed: int | None) -> dict | None:
        if elapsed is None:
            return None
        return {
            "openedAtSeconds": self.opened_at if self.active else None,
            "remainingDarts": self.darts_left,
            "canRecordOutpostHit": self.can_record_hit(elapsed),
            "outpostHit": self.outpost_hit,
            "retargeted": self.retargeted,
            "remaining": self.remaining(elapsed),
            "used": self.used,
            "cooldownSeconds": max(0, self.cooldown_until - elapsed),
            "launchSeconds": self.launch_seconds(elapsed),
            "detectionSeconds": self.window_left(elapsed, DETECTION_SECONDS),
        }
