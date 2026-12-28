# SPDX-License-Identifier: MIT
"""控制台和 MQTT 共用的重装资源操作。席位和局次取自模拟服务器，不取自零参数。"""

from . import ammo_exchange
from .common_command import CommandType, CommonCommand, RESPAWN_COMMANDS
from .respawn_tool import respawn_locked
from .tech_core_motion_state_sample import HEAVY_IDS


def check_heavy_locked(state, robot_id: int) -> None:
    game = state.game_status
    if (game.get("current_stage") != 4 or not game.get("current_round")
            or game.get("is_paused") is not False):
        raise ValueError("当前不在有效比赛阶段")
    robot = state.robot_static_status
    if robot_id not in HEAVY_IDS or robot_id != state.current_robot_id or robot.get("robot_id") != robot_id:
        raise ValueError("需与当前重装身份匹配")
    if robot.get("connection_state") != 1 or robot.get("field_state") != 0:
        raise ValueError("重装未连接或不在场")


def apply_resource_command(state, command: CommonCommand, *, context=None) -> bool | None:
    """调用前已验证 P-006 线格式。拒绝抛出 ValueError，未接入的请求返回 None。"""
    ordinary = command.cmd_type in ammo_exchange.ORDINARY_RULES
    remote_ammo = command.cmd_type == CommandType.REMOTE_AMMO
    if not ordinary and not remote_ammo and command.cmd_type not in RESPAWN_COMMANDS:
        return None
    with state.lock:
        robot_id = state.current_robot_id
        if context is not None:
            state._check_request_context_locked(robot_id, context)
        check_heavy_locked(state, robot_id)
        if ordinary:
            ammo_exchange.exchange_locked(state, robot_id, command)
        elif remote_ammo:
            state.remote_supply.order_ammo(state, robot_id, command.param)
        else:
            respawn_locked(state, robot_id, immediate=command.cmd_type == CommandType.IMMEDIATE_RESPAWN)
    return True
