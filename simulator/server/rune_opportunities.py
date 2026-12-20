"""Isolated simulator only. Count accepted starts under RM27 rules §5.6.3."""

from bisect import bisect_right
from typing import Self


LARGE_RUNE_START = 180
_GRANTS = {1: (0, 90), 2: (LARGE_RUNE_START, 255, 330)}
_BATTLE_END = 420


def _check_round(round_id: int) -> None:
    if type(round_id) is not int or not 1 <= round_id < 2**32:
        raise ValueError("局号须为正的 uint32 整数")


class RuneOpportunities:
    """One battle with a trusted start and an uninterrupted history of starts."""

    def __init__(self) -> None:
        self._round_id: int | None = None
        self._elapsed = 0
        self._used = {"red": 0, "blue": 0}

    @classmethod
    def from_start(cls, round_id: int) -> Self:
        """Only an explicit simulated battle start establishes known balances."""
        _check_round(round_id)
        ledger = cls()
        ledger._round_id = round_id
        return ledger

    @property
    def rune_type(self) -> int | None:
        if self._round_id is None:
            return None
        return 1 if self._elapsed < LARGE_RUNE_START else 2

    @property
    def elapsed(self) -> int | None:
        return self._elapsed if self._round_id is not None else None

    def advance(self, round_id: int, elapsed: int) -> None:
        """Use battle elapsed seconds, never arrival time or a countdown."""
        _check_round(round_id)
        if type(elapsed) is not int or not 0 <= elapsed < 2**31:
            raise ValueError("比赛已过秒数须为非负的 int32 整数")
        if round_id != self._round_id or not self._elapsed <= elapsed < _BATTLE_END:
            self._round_id = None
            return
        previous = self.rune_type
        self._elapsed = elapsed
        if self.rune_type != previous:
            self._used = {"red": 0, "blue": 0}

    def remaining(self, team: str) -> int | None:
        if not isinstance(team, str) or team not in self._used:
            raise ValueError("阵营须为 red 或 blue")
        current = self.rune_type
        if current is None:
            return None
        return bisect_right(_GRANTS[current], self._elapsed) - self._used[team]

    def matches(self, rune_type: int, expected_round: int) -> bool:
        _check_round(expected_round)
        if type(rune_type) is not int or rune_type not in _GRANTS:
            raise ValueError("机关类型须为 1 或 2")
        return expected_round == self._round_id and rune_type == self.rune_type

    def consume(self, team: str, rune_type: int, expected_round: int) -> bool:
        """Debit once after the caller has checked all other start conditions."""
        remaining = self.remaining(team)
        if not self.matches(rune_type, expected_round) or not remaining:
            return False
        self._used[team] += 1
        return True
