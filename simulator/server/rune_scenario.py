"""Isolated rune attempts driven only by the simulated battle clock (§5.6.3)."""

from dataclasses import dataclass
from typing import Self

from .rune_opportunities import LARGE_RUNE_START, RuneOpportunities


_TIMEOUT = 20
_INACTIVE, _ACTIVATING, _ACTIVE = 1, 2, 3


@dataclass(frozen=True)
class _Rune:
    status: int | None
    deadline: int | None = None


class RuneScenario:
    """Advance before each action. The caller supplies any successful outcome."""

    def __init__(self) -> None:
        self._ledger = RuneOpportunities()
        self._runes = {team: _Rune(None) for team in ("red", "blue")}

    @classmethod
    def from_start(cls, round_id: int) -> Self:
        scenario = cls()
        scenario._ledger = RuneOpportunities.from_start(round_id)
        scenario._runes = {team: _Rune(_INACTIVE) for team in scenario._runes}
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
        previous = self.rune_type
        self._ledger.advance(round_id, elapsed)
        for team, rune in self._runes.items():
            if self.rune_type is None:
                self._runes[team] = _Rune(None)
            elif previous != self.rune_type:
                # A jump can skip a timeout entirely within the small phase.
                # The official handling of an attempt at the boundary is unknown.
                expired = rune.deadline is not None and rune.deadline < LARGE_RUNE_START
                inactive = rune.status == _INACTIVE or expired
                self._runes[team] = _Rune(_INACTIVE if inactive else None)
            elif rune.deadline is not None and elapsed >= rune.deadline:
                self._runes[team] = _Rune(_INACTIVE)

    def start(self, team: str, rune_type: int, expected_round: int) -> bool:
        status = self.status(team)
        if not self._ledger.matches(rune_type, expected_round) or status != _INACTIVE:
            return False
        elapsed = self._ledger.elapsed
        if elapsed is None or not self._ledger.consume(team, rune_type, expected_round):
            return False
        self._runes[team] = _Rune(_ACTIVATING, elapsed + _TIMEOUT)
        return True

    def complete(self, team: str, rune_type: int, expected_round: int) -> bool:
        status = self.status(team)
        if not self._ledger.matches(rune_type, expected_round) or status != _ACTIVATING:
            return False
        # No hit detection or buff lifetime is inferred in this fixture.
        self._runes[team] = _Rune(_ACTIVE)
        return True
