# SPDX-License-Identifier: MIT
"""§5.7.3 的模拟裁判逻辑。只处理当前指挥席样本，不按网页演示阵营归因。"""

from .commander_samples import COMMANDER_IDS
from .dart_clock import battle_seconds


def current_dart_locked(state, context) -> dict:
    """调用方持有状态锁。目标与门态必须来自同一份实收样本。"""
    _, robot_id, current_round = context
    state._check_request_context_locked(robot_id, context)
    if robot_id not in COMMANDER_IDS or state.robot_static_status.get("robot_id") != robot_id:
        raise ValueError("需要当前指挥席样本")
    game = state.game_status
    if not current_round or game.get("current_stage") != 4 or game.get("is_paused") is not False:
        raise ValueError("飞镖操作需在未暂停的比赛中提交")
    advance_gate_locked(state)
    snapshot = state._dart_samples.snapshot(robot_id)
    sample = snapshot["dartStatusSample"]
    if not sample or sample.get("target_id") not in range(1, 6) or sample.get("open") not in range(3):
        raise ValueError("请先设置有效的指挥席飞镖目标和闸门状态")
    return snapshot


def save_status_locked(state, snapshot: dict) -> None:
    state._replace_commander_sample_locked(
        state._dart_samples, snapshot["dartStatusSample"], state.current_robot_id,
        state.game_status["current_round"], snapshot["dartStatusGeneration"],
    )


def advance_gate_locked(state) -> None:
    robot_id = state.current_robot_id
    clock = state.dart_clocks.get(robot_id)
    elapsed = battle_seconds(state.game_status)
    if clock is None or elapsed is None or clock.opening_until is None:
        return
    snapshot = state._dart_samples.snapshot(robot_id)
    sample = snapshot["dartStatusSample"]
    if sample and sample.get("open") == 1 and clock.finish_opening(elapsed):
        sample["open"] = 2
        save_status_locked(state, snapshot)


def apply_dart_request(state, fields: dict, context) -> None:
    """由 MQTT 提交路径调用。按席位和局次更新周期样本，不制造事件或专用回执。"""
    with state.lock:
        snapshot = current_dart_locked(state, context)
        sample = snapshot["dartStatusSample"]
        robot_id = state.current_robot_id
        clock = state.dart_clocks[robot_id]
        elapsed = battle_seconds(state.game_status)
        if fields == {"launch_confirm": True}:
            clock.confirm_launch(sample["open"], sample["target_id"], elapsed)
            state.log("Referee", f"指挥席 {robot_id} 确认发射，目标 {sample['target_id']}，本局余 {clock.darts_left} 枚")
            return
        if fields.keys() == {"target_id"} and fields["target_id"] in range(1, 6):
            target = fields["target_id"]
            if sample["target_id"] == target:
                return
            if sample["open"] != 0:
                clock.retarget(sample, target)
            sample["target_id"] = target
            action = f"已选择飞镖目标 {target}"
        elif fields == {"open": True}:
            if sample["open"] != 0:
                raise ValueError("闸门未关闭，不能重复开闸")
            if elapsed is None:
                raise ValueError("比赛时间无效，不能开闸")
            clock.start_opening(elapsed)
            sample["open"] = 1
            action = "已开始开闸"
        else:
            raise ValueError("需要独立的目标、开闸或发射确认请求")
        save_status_locked(state, snapshot)
        state.log("Referee", f"指挥席 {robot_id} {action}")
