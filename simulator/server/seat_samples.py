"""Local seat-specific fixtures. All accesses are serialized by StateManager.lock."""

from collections.abc import Callable
from uuid import uuid4


class SeatSamples:
    """One independent message family, with one active edit version across both seats."""

    def __init__(self, key: str, label: str, check: Callable[[dict], dict], *,
                 robot_ids: tuple[int, ...], seat: str):
        self._robot_ids = robot_ids
        self._seat = seat
        self._sample_key = key + "Sample"
        self._generation_key = key + "Generation"
        self._label = label
        self._check = check
        self._by_robot: dict[int, dict] = {}
        self.invalidate()

    def invalidate(self):
        """A seat switch expires outstanding forms and reports, keeping the saved values."""
        self._generation = uuid4().hex

    def snapshot(self, robot_id: int) -> dict:
        fields = self._by_robot.get(robot_id)
        return {self._sample_key: None if fields is None else fields.copy(),
                self._generation_key: self._generation}

    def replace(self, sample, robot_id, current_round, *, expected_robot_id, expected_round,
                expected_generation) -> str:
        if type(expected_robot_id) is not int or expected_robot_id not in self._robot_ids:
            supported = "、".join(map(str, self._robot_ids))
            raise ValueError(f"{self._label}样本仅支持本机{self._seat} {supported}")
        if (expected_robot_id != robot_id or type(expected_round) is not int or expected_round != current_round
                or type(expected_generation) is not str or expected_generation != self._generation):
            raise ValueError(f"席位、局次或{self._label}样本已变更，请核对后重试")
        if sample is None:
            self._by_robot.pop(robot_id, None)
        else:
            self._by_robot[robot_id] = self._check(sample)
        self.invalidate()
        return self._generation

    def submit(self, snapshot, robot_id, current_round, enqueue):
        """Recheck before nonblocking enqueue. Python equality alone treats False as 0."""
        current = self._by_robot.get(robot_id)
        if (current is None or type(snapshot) is not dict
                or type(snapshot.get(self._generation_key)) is not str
                or snapshot[self._generation_key] != self._generation
                or type(snapshot.get("currentRobotId")) is not int or snapshot["currentRobotId"] != robot_id
                or type(snapshot.get("gameStatus")) is not dict
                or type(snapshot["gameStatus"].get("current_round")) is not int
                or snapshot["gameStatus"]["current_round"] != current_round
                or self._check(snapshot.get(self._sample_key)) != current):
            raise ValueError(f"{self._label}样本已变更，等待下一周期")
        return enqueue()
