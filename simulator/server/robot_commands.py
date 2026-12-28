# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""机器人面板命令。旧详情工具传下标，裁判警告与单次存活样本传场上编号。"""

from . import heavy_field


def _edit_detail(state, index, data) -> None:
    # 缺少射速时保留读数，显式 0 仍须提交。
    optional = {"bullets": data.get("bullets", 0)}
    if "fire_rate" in data:
        optional["fire_rate"] = data["fire_rate"]
    state.set_robot_detail(
        index,
        data.get("level"),
        data.get("heat"),
        data.get("power"),
        hold_heat=data.get("hold_heat", False),
        **optional,
    )


def _edit_by_index(state, cmd, data) -> bool:
    index = data.get("robot_id")
    match cmd:
        case "set_hp":
            state.set_robot_hp(index, data.get("hp"))
        case "adjust_robot_hp":
            state.adjust_robot_hp(index, data.get("delta", 0))
        case "set_basic_robot_values":
            state.set_basic_robot_values(data.get("robot_index"), data)
        case "set_robot_detail":
            _edit_detail(state, index, data)
        case "penalty":
            state.apply_penalty(index, data.get("damage"))
        case _:
            return False
    return True


def _save_life_sample(save, data) -> None:
    # 只剥离表单上下文，其余字段交给状态层整体验证，未知字段不能静默跳过。
    context = ("command", "robot_id", "expected_generation")
    fields = {name: value for name, value in data.items() if name not in context}
    save(data.get("robot_id"), expected_generation=data.get("expected_generation"), **fields)


def _edit_periodic_readings(state, cmd, data) -> bool:
    # send_* 保留旧网页命名。这里只更新样本，按原有 1 Hz 或 10 Hz 周期发布。
    match cmd:
        case "send_robot_static_status":
            state.set_robot_static_status(data)
        case "send_robot_dynamic_status":
            state.set_robot_dynamic_status(data)
        case "send_robot_module_status":
            state.set_robot_module_status(data)
        case "set_robot_module_publishing":
            state.set_robot_module_publishing(data.get("enabled"))
        case "set_robot_injury_stat":
            _save_life_sample(state.set_robot_injury_stat, data)
        case "set_heavy_field_point":
            heavy_field.set_point(
                state, robot_id=data.get("robot_id"), generation=data.get("expected_generation"),
                point=data.get("point"),
            )
        case "set_robot_respawn_status":
            _save_life_sample(state.set_robot_respawn_status, data)
        case "set_robot_respawn_publishing":
            state.set_robot_respawn_publishing(data.get("enabled"))
        case "set_robot_injury_publishing":
            state.set_robot_injury_publishing(data.get("enabled"))
        case _:
            return False
    return True


def apply_robot_command(services, cmd, data) -> dict | None:
    """处理后返回应答内容。只有裁判警告触发立即发布，其余组返回 None 继续分发。"""
    state = services.state_manager
    if cmd == "referee_warning":
        state.issue_referee_warning(data.get("level", 2), data.get("robot_id"))
        if services.mqtt_publisher:
            services.mqtt_publisher.publish_pending_warnings()
        return {}
    if _edit_by_index(state, cmd, data) or _edit_periodic_readings(state, cmd, data):
        return {}
    return None
