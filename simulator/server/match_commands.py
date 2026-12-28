# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""比赛配置与后勤的网页参数。阶段时钟、判定和阵营数据由 StateManager 维护。"""


def _change_clock(state, cmd, data) -> bool:
    match cmd:
        case "start":
            state.start_match(expected_round=data.get("expected_round"))
        case "pause":
            state.pause_match(expected_round=data.get("expected_round"))
        case "resume":
            state.resume_match(expected_round=data.get("expected_round"))
        case "end":
            state.end_match(data.get("winner"), expected_round=data.get("expected_round"))
        case "skip_to_battle":
            state.skip_to_battle(expected_round=data.get("expected_round"))
        case "set_match_stage":
            state.set_match_stage(data.get("stage"), data.get("countdown_sec"), expected_round=data.get("expected_round"))
        case "set_stage_countdown":
            state.set_stage_countdown(data.get("seconds"), expected_round=data.get("expected_round"))
        case "set_base_game_status":
            state.set_base_game_status(data)
        case _:
            return False
    return True


def _change_score(state, cmd, data) -> bool:
    team = data.get("team", "red")
    match cmd:
        case "set_round_config":
            state.set_round_config(total_rounds=data.get("total_rounds"), current_round=data.get("current_round"))
        case "set_score":
            state.set_score(team, data.get("score"), expected_round=data.get("expected_round"))
        case "adjust_score":
            state.adjust_score(team, data.get("delta", 0), expected_round=data.get("expected_round"))
        case "set_settlement_totals":
            state.set_settlement_totals(data)
        case _:
            return False
    return True


def _change_logistics(state, cmd, data) -> bool:
    team = data.get("team", "red")
    match cmd:
        case "set_economy":
            state.set_economy(team, data.get("economy", 0))
        case "adjust_economy":
            state.adjust_economy(team, data.get("delta", 0))
        case "set_logistics_protocol_state":
            # 累计金币可达 uint64，保留十进制文本到状态层校验。
            state.set_logistics_protocol_state(
                team,
                total_economy_obtained=data.get("total_economy_obtained"),
                total_damage=data.get("total_damage"),
                tech_level=data.get("tech_level"),
                encryption_level=data.get("encryption_level"),
                expected_round=data.get("expected_round"),
                expected_generation=data.get("expected_generation"),
            )
        case _:
            return False
    return True


def apply_match_command(state, cmd, data) -> bool:
    """命中即停止分发，返回 False 表示交给其他命令组。"""
    return _change_clock(state, cmd, data) or _change_score(state, cmd, data) or _change_logistics(state, cmd, data)
