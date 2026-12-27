# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""保留 RM26 角色面板演示，不能由旧角色状态推断 RM27 的业务事件。"""

from .legacy_role_state import deploy_mode
from .roster import legacy_panel_team, team_for_robot
from .simulator_services import SimulatorServices


_DEFAULT_SUPPORT_SEC = 30


def _edit_deploy_mode(services, data) -> None:
    state = services.state_manager
    try:
        status = deploy_mode(data.get("status", 0))
        current = team_for_robot(int(state.current_robot_id or 1))
        team = legacy_panel_team(data.get("team", current))
        state.set_deploy_mode_status(status, team)
        state.log_deploy_mode_publish(status, team=team)
    except Exception as error:
        state.log("Referee", f"Publish DeployModeStatusSync failed: {error}", "error")
        return

    if services.mqtt_publisher:
        try:
            services.mqtt_publisher.publish_deploy_mode_status_sync(status, team=team)
        except Exception as error:
            state.log("Referee", f"Publish DeployModeStatusSync via MQTT failed: {error}", "error")


def apply_legacy_role_command(services: SimulatorServices, cmd, data: dict) -> dict | None:
    """旧面板操作返回空字典，未知命令交给下一处理器。"""
    state = services.state_manager
    if cmd == "trigger_hero_snipe":
        raise ValueError("旧版狙击事件已停用，RM27 事件 5、6 表示前哨阵地控制变化")
    if cmd == "set_deploy_mode_status":
        _edit_deploy_mode(services, data)
        return {}
    if cmd == "stop_air_support":
        # 停止时省略阵营表示停止当前支援，不回退到红方。
        state.stop_air_support(data.get("team"))
        return {}

    team = str(data.get("team", "red")).strip().lower()
    if cmd == "trigger_air_support_countered":
        state.counter_air_support(team)
    elif cmd == "set_air_support_status_sync":
        state.set_air_support_status_sync(
            team=team,
            airsupport_status=data.get("airsupport_status"),
            left_time=data.get("left_time"),
            cost_coins=data.get("cost_coins"),
            is_being_targeted=data.get("is_being_targeted"),
            shooter_status=data.get("shooter_status"),
        )
    elif cmd == "start_air_support":
        state.start_air_support(team, data.get("mode", "free"), data.get("duration_sec"))
    elif cmd == "set_air_support_duration":
        state.set_air_support_duration(team, data.get("duration_sec", _DEFAULT_SUPPORT_SEC))
    elif cmd == "reset_air_support_cost":
        state.reset_air_support_cost(team)
    else:
        return None
    return {}
