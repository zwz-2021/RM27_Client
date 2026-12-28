"""指挥席专属的哨兵和飞镖样本，按本机 6 或 106 号分别保存。"""

from collections.abc import Callable

from .seat_samples import SeatSamples
from .roster import COMMANDER_IDS


class CommanderSamples(SeatSamples):
    def __init__(self, key: str, label: str, check: Callable[[dict], dict]):
        super().__init__(key, label, check, robot_ids=COMMANDER_IDS, seat="指挥席")
