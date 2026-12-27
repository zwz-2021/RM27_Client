# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""仅兼容 RM26 旧面板。这里的状态与费用不授予 RM27 席位能力，调用方持有状态锁。"""

from .simulation_frame import DEMO_SUPPORT_SECONDS


SHOOTER_READY = 1
SHOOTER_DISABLED = 2
# 限制来自旧面板的输入范围，时长单位为秒。每项依次为缺省值、最大值。
_STATUS_LIMITS = {
    "status": (0, 2),
    "left_time": (0, 999),
    "cost_coins": (0, 9999),
    "is_being_targeted": (0, 1),
    "shooter_status": (SHOOTER_READY, SHOOTER_DISABLED),
}


def deploy_mode(value) -> int:
    return 1 if int(value) == 1 else 0


def new_support(teams) -> dict:
    support = {}
    for team in teams:
        for name, (default, _) in _STATUS_LIMITS.items():
            support[f"{team}_{name}"] = default
        support[f"{team}_default_time"] = DEMO_SUPPORT_SECONDS
        support[f"{team}_left_time"] = DEMO_SUPPORT_SECONDS
        support[f"{team}_mode"] = "free"
    support.update(active_team="", last_command_team="")
    return support


def _other_team(team: str) -> str:
    return "blue" if team == "red" else "red"


def _active_team(support: dict) -> str:
    return str(support.get("active_team", "")).strip().lower()


def start(support: dict, team: str, mode, duration_seconds) -> None:
    mode = "paid" if str(mode or "free").strip().lower() == "paid" else "free"
    default_key = f"{team}_default_time"
    if duration_seconds is not None:
        support[default_key] = max(0, int(duration_seconds))
    default_seconds = max(0, int(support.get(default_key, DEMO_SUPPORT_SECONDS)))
    # 免费启动重置倒计时，连续付费沿用剩余时间。每秒计费只由演示时钟推进。
    left_key = f"{team}_left_time"
    if mode == "paid" and int(support.get(f"{team}_status", 0)) != 0:
        support[left_key] = max(0, int(support.get(left_key, 0)))
    else:
        support[left_key] = default_seconds
    other = _other_team(team)
    support[f"{other}_status"] = 0
    support[f"{other}_mode"] = "free"
    support[f"{team}_status"] = 1
    support[f"{team}_mode"] = mode
    support[f"{team}_is_being_targeted"] = 0
    support[f"{team}_shooter_status"] = SHOOTER_READY
    support.update(active_team=team, last_command_team=team)


def stop(support: dict, team=None):
    active = _active_team(support)
    if team is None:
        team = active
    if team not in ("red", "blue"):
        return None
    support[f"{team}_status"] = 0
    support[f"{team}_mode"] = "free"
    if team == active:
        support["active_team"] = ""
    support["last_command_team"] = team
    return team


def edit(support: dict, team: str, inputs: dict) -> dict:
    """未指定或无法转换的字段沿用旧值。一次性写回并返回本方读数。"""
    fields = {}
    for name, (default, maximum) in _STATUS_LIMITS.items():
        previous = int(support.get(f"{team}_{name}", default))
        try:
            value = int(inputs.get(name))
        except (TypeError, ValueError, OverflowError):
            value = previous
        fields[name] = max(0, min(maximum, value))
    for name, value in fields.items():
        support[f"{team}_{name}"] = value
    support["last_command_team"] = team
    if fields["status"] > 0:
        support["active_team"] = team
        support[f"{_other_team(team)}_status"] = 0
    elif _active_team(support) == team:
        support["active_team"] = ""
    return fields


def counter(support: dict, team: str) -> bool:
    """首次反制停止支援并禁用发射机构。再次点击只恢复机构，不启动支援。"""
    key = f"{team}_shooter_status"
    disabled = int(support.get(key, SHOOTER_READY)) != SHOOTER_DISABLED
    if disabled:
        stop(support, team)
    support[key] = SHOOTER_DISABLED if disabled else SHOOTER_READY
    support[f"{team}_is_being_targeted"] = int(disabled)
    support["last_command_team"] = team
    return disabled
