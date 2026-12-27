# SPDX-License-Identifier: MIT
"""仅供 RM26 模拟器工具兼容。展开与空中支援不在 RM27 桌面端的消息清单内。"""

from ..protocol import robomaster_pb2 as legacy
from .legacy_role_state import SHOOTER_READY, deploy_mode


def deploy_report(status, team: str, state: dict) -> legacy.DeployModeStatusSync:
    """手动设置优先。未传状态时读取当前阵营，只有 1 表示展开。"""
    if status is None:
        by_team = state.get("deployModeStatusByTeam", {})
        status = by_team.get(team) if isinstance(by_team, dict) else state.get("deployModeStatus", 0)
    return legacy.DeployModeStatusSync(status=deploy_mode(status))


def air_support_report(state: dict, team: str) -> legacy.AirSupportStatusSync:
    """仅读取对应阵营。沿用旧工具约定的发射机构初始状态 1。"""
    support = state.get("airSupport", {})

    def value(name: str, default: int = 0) -> int:
        return max(0, int(support.get(f"{team}_{name}", default)))

    return legacy.AirSupportStatusSync(
        airsupport_status=value("status"),
        left_time=value("left_time"),
        cost_coins=value("cost_coins"),
        is_being_targeted=value("is_being_targeted"),
        shooter_status=value("shooter_status", SHOOTER_READY),
    )


def log_air_support(report, team: str, periodic: bool) -> None:
    source = "periodic-1hz" if periodic else "event"
    print(
        "MQTTPublisher: AirSupportStatusSync sent "
        f"source={source} team={team} "
        f"airsupport_status={report.airsupport_status} "
        f"left_time={report.left_time} cost_coins={report.cost_coins} "
        f"is_being_targeted={report.is_being_targeted} shooter_status={report.shooter_status}"
    )
