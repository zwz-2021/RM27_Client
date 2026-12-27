"""RM27 §5.6.3，隔离场景按成功开始的次数扣除机会。"""

from bisect import bisect_right
from typing import Self


SMALL_RUNE = 1
LARGE_RUNE = 2
LARGE_RUNE_START = 180  # 从比赛开始计秒。
BATTLE_DURATION_SECONDS = 420
_GRANT_SECONDS = {
    SMALL_RUNE: (0, 90),
    LARGE_RUNE: (LARGE_RUNE_START, 255, 330),
}


def _check_round(round_id: int) -> None:
    if type(round_id) is not int or not 1 <= round_id < 2**32:
        raise ValueError("局号须为正的 uint32 整数")


class RuneOpportunities:
    """只追踪从开局开始、历史连续的一局。中途加入或历史失效时剩余次数未知。"""

    def __init__(self) -> None:
        self._round_id: int | None = None
        self._elapsed_seconds = 0
        self._used = dict.fromkeys(("red", "blue"), 0)

    @classmethod
    def from_start(cls, round_id: int) -> Self:
        """只有明确的模拟开局才能初始化次数。"""
        _check_round(round_id)
        ledger = cls()
        ledger._round_id = round_id
        return ledger

    @property
    def rune_type(self) -> int | None:
        if self._round_id is None:
            return None
        return SMALL_RUNE if self._elapsed_seconds < LARGE_RUNE_START else LARGE_RUNE

    @property
    def elapsed(self) -> int | None:
        return self._elapsed_seconds if self._round_id is not None else None

    def advance(self, round_id: int, elapsed: int) -> None:
        """elapsed 为比赛已过秒数。跨局、时间回退或比赛结束时作废余额。"""
        _check_round(round_id)
        if type(elapsed) is not int or not 0 <= elapsed < 2**31:
            raise ValueError("比赛已过秒数须为非负的 int32 整数")
        if round_id != self._round_id or not self._elapsed_seconds <= elapsed < BATTLE_DURATION_SECONDS:
            self._round_id = None
            return
        previous = self.rune_type
        self._elapsed_seconds = elapsed
        if self.rune_type != previous:
            # 大小机关机会分别累计，切换时不带入小机关的使用记录。
            self._used = dict.fromkeys(self._used, 0)

    def remaining(self, team: str) -> int | None:
        if not isinstance(team, str) or team not in self._used:
            raise ValueError("阵营须为 red 或 blue")
        current = self.rune_type
        if current is None:
            return None
        # 等于发放时点就可用。按时点数计算，重复收到同一秒不会重复发放。
        granted = bisect_right(_GRANT_SECONDS[current], self._elapsed_seconds)
        return granted - self._used[team]

    def matches(self, rune_type: int, expected_round: int) -> bool:
        _check_round(expected_round)
        if type(rune_type) is not int or rune_type not in _GRANT_SECONDS:
            raise ValueError("机关类型须为 1 或 2")
        return expected_round == self._round_id and rune_type == self.rune_type

    def consume(self, team: str, rune_type: int, expected_round: int) -> bool:
        """调用方核对其他开始条件后再扣一次机会。失败不改变余额。"""
        remaining = self.remaining(team)
        if not self.matches(rune_type, expected_round) or not remaining:
            return False
        self._used[team] += 1
        return True
