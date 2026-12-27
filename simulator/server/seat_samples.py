"""席位专属报文样本。所有方法由 StateManager 持锁调用。"""

from collections.abc import Callable
from uuid import uuid4


class SeatSamples:
    """每种报文按编号分开存储。红蓝两侧共用编辑版本，防止切换后旧表单覆盖新读数。"""

    def __init__(
        self, key: str, label: str, check: Callable[[dict], dict], *, robot_ids: tuple[int, ...], seat: str,
    ) -> None:
        self._robot_ids = robot_ids
        self._seat = seat
        self._sample_key = key + "Sample"
        self._generation_key = key + "Generation"
        self._label = label
        self._check = check
        self._by_robot: dict[int, dict] = {}
        self.invalidate()

    def invalidate(self) -> None:
        """切换席位时只使旧表单和待发快照失效，保留各编号已有读数。"""
        self._generation = uuid4().hex

    def snapshot(self, robot_id: int) -> dict:
        fields = self._by_robot.get(robot_id)
        return {
            self._sample_key: None if fields is None else fields.copy(),
            self._generation_key: self._generation,
        }

    def _matches(self, robot_id, current_round, saved_id, saved_round, generation) -> bool:
        # Python 中 False == 0。身份、局次和版本同时核对类型和值。
        return (
            type(saved_id) is int and saved_id == robot_id
            and type(saved_round) is int and saved_round == current_round
            and type(generation) is str and generation == self._generation
        )

    def replace(
        self, sample, robot_id, current_round, *, expected_robot_id, expected_round, expected_generation,
    ) -> str:
        """返回新版本。未授权编号、旧表单或无效字段抛出 ValueError，保留原样本。"""
        if type(expected_robot_id) is not int or expected_robot_id not in self._robot_ids:
            supported = "、".join(map(str, self._robot_ids))
            raise ValueError(f"{self._label}样本仅支持本机{self._seat} {supported}")
        if not self._matches(robot_id, current_round, expected_robot_id, expected_round, expected_generation):
            raise ValueError(f"席位、局次或{self._label}样本已变更，请核对后重试")
        if sample is None:
            self._by_robot.pop(robot_id, None)
        else:
            self._by_robot[robot_id] = self._check(sample)
        self.invalidate()
        return self._generation

    def _current_snapshot(self, snapshot, robot_id, current_round) -> bool:
        if type(snapshot) is not dict or type(snapshot.get("gameStatus")) is not dict:
            return False
        return self._matches(
            robot_id,
            current_round,
            snapshot.get("currentRobotId"),
            snapshot["gameStatus"].get("current_round"),
            snapshot.get(self._generation_key),
        )

    def submit(self, snapshot, robot_id, current_round, enqueue):
        """只允许当前快照入队。返回非阻塞回调结果，过期或停发时抛出 ValueError。"""
        current = self._by_robot.get(robot_id)
        if (
            current is None
            or not self._current_snapshot(snapshot, robot_id, current_round)
            or self._check(snapshot.get(self._sample_key)) != current
        ):
            raise ValueError(f"{self._label}样本已变更，等待下一周期")
        return enqueue()
