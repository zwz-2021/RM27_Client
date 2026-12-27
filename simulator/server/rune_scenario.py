"""隔离场景的机关状态只由模拟比赛时钟与显式操作推进（§5.6.3）。"""

from dataclasses import dataclass
from typing import Self

from .rune_opportunities import LARGE_RUNE_START, RuneOpportunities


_ACTIVATION_TIMEOUT_SECONDS = 20
INACTIVE, ACTIVATING, ACTIVE = 1, 2, 3


@dataclass(frozen=True)
class _Rune:
    status: int | None
    deadline_seconds: int | None = None

    def at_large_rune_start(self) -> Self:
        # 跳秒时只认定切换前已超时的尝试。正跨越边界的激活如何处理仍无依据。
        expired = self.deadline_seconds is not None and self.deadline_seconds < LARGE_RUNE_START
        return _Rune(INACTIVE if self.status == INACTIVE or expired else None)


class RuneScenario:
    """操作前先推进已过秒数。成功结果由调用者明确提供。"""

    def __init__(self) -> None:
        self._ledger = RuneOpportunities()
        self._runes = {team: _Rune(None) for team in ("red", "blue")}

    @classmethod
    def from_start(cls, round_id: int) -> Self:
        scenario = cls()
        scenario._ledger = RuneOpportunities.from_start(round_id)
        scenario._runes = {team: _Rune(INACTIVE) for team in scenario._runes}
        return scenario

    @property
    def rune_type(self) -> int | None:
        return self._ledger.rune_type

    def remaining(self, team: str) -> int | None:
        return self._ledger.remaining(team)

    def status(self, team: str) -> int | None:
        if not isinstance(team, str) or team not in self._runes:
            raise ValueError("阵营须为 red 或 blue")
        return self._runes[team].status

    def advance(self, round_id: int, elapsed: int) -> None:
        """推进到本局已过的 elapsed 秒，按阵营独立处理超时。"""
        previous = self.rune_type
        self._ledger.advance(round_id, elapsed)
        current = self.rune_type
        if current is None:
            self._runes = {team: _Rune(None) for team in self._runes}
            return
        for team, rune in self._runes.items():
            if previous != current:
                self._runes[team] = rune.at_large_rune_start()
            elif rune.deadline_seconds is not None and elapsed >= rune.deadline_seconds:
                self._runes[team] = _Rune(INACTIVE)

    def start(self, team: str, rune_type: int, expected_round: int) -> bool:
        status = self.status(team)
        if not self._ledger.matches(rune_type, expected_round) or status != INACTIVE:
            return False
        elapsed_seconds = self._ledger.elapsed
        if elapsed_seconds is None or not self._ledger.consume(team, rune_type, expected_round):
            return False
        self._runes[team] = _Rune(ACTIVATING, elapsed_seconds + _ACTIVATION_TIMEOUT_SECONDS)
        return True

    def complete(self, team: str, rune_type: int, expected_round: int) -> bool:
        status = self.status(team)
        if not self._ledger.matches(rune_type, expected_round) or status != ACTIVATING:
            return False
        # 仅记录已激活，不推定命中判定或增益持续时间。
        self._runes[team] = _Rune(ACTIVE)
        return True
