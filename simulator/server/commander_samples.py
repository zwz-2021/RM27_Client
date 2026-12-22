"""The sentry and dart fixtures both belong to the local commander seats."""

from collections.abc import Callable

from .seat_samples import SeatSamples


COMMANDER_IDS = (6, 106)


class CommanderSamples(SeatSamples):
    def __init__(self, key: str, label: str, check: Callable[[dict], dict]):
        super().__init__(key, label, check, robot_ids=COMMANDER_IDS, seat="指挥席")
