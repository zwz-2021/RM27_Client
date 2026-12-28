# SPDX-License-Identifier: MIT
"""§5.7.3 的模拟裁判逻辑。只处理当前指挥席样本，不按网页演示阵营归因。"""

from .commander_samples import COMMANDER_IDS


def current_dart_locked(state, context) -> dict:
    """调用方持有状态锁。目标与门态必须来自同一份实收样本。"""
    _, robot_id, current_round = context
    state._check_request_context_locked(robot_id, context)
    if robot_id not in COMMANDER_IDS or state.robot_static_status.get("robot_id") != robot_id:
        raise ValueError("需要当前指挥席样本")
    game = state.game_status
    if not current_round or game.get("current_stage") != 4 or game.get("is_paused") is not False:
        raise ValueError("飞镖操作需在未暂停的比赛中提交")
    snapshot = state._dart_samples.snapshot(robot_id)
    sample = snapshot["dartStatusSample"]
    if not sample or sample.get("target_id") not in range(1, 6) or sample.get("open") not in range(3):
        raise ValueError("请先设置有效的指挥席飞镖目标和闸门状态")
    return snapshot


def apply_dart_request(state, fields: dict, context) -> None:
    """由 MQTT 提交路径调用。按席位和局次更新周期样本，不制造事件或专用回执。"""
    if fields.keys() != {"target_id"} or fields["target_id"] not in range(1, 6):
        raise ValueError("本次请求未提供独立有效的目标编号")
    with state.lock:
        snapshot = current_dart_locked(state, context)
        sample = snapshot["dartStatusSample"]
        if sample["open"] != 0:
            raise ValueError("当前闸门未关闭，无法按开闸前规则改选")
        target = fields["target_id"]
        if sample["target_id"] == target:
            return
        sample["target_id"] = target
        _, robot_id, current_round = context
        state._replace_commander_sample_locked(
            state._dart_samples, sample, robot_id, current_round, snapshot["dartStatusGeneration"]
        )
        state.log("Referee", f"指挥席 {robot_id} 已选择飞镖目标 {target}")
