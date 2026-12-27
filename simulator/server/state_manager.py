#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
"""
比赛状态管理器

@file state_manager.py
@brief 管理比赛全局状态，包括阶段、比分、血量等
@author Fudan EGA Team
@date 2025-12-07
@copyright Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).

功能说明:
    - 管理比赛阶段（准备/比赛/结算）
    - 管理红蓝方比分和机器人血量
    - 提供状态读写的线程安全访问
"""

import time
import threading
import math
import re
import struct
from datetime import datetime
from uuid import uuid4
from .performance_sync import INFANTRY_IDS, checked_performance_sample
from ..protocol.sentry_ctrl import checked_sentry_ctrl_command_id, encode_sentry_ctrl_result
from .commander_samples import CommanderSamples
from .dart_status_sample import checked_dart_status_sample
from .seat_samples import SeatSamples
from .sentry_status_sample import checked_sentry_status_sample
from .tech_core_motion_state_sample import HEAVY_IDS, checked_tech_core_motion_state_sample
from .rune_scenario import RuneScenario
from .rune_result import rune_metrics

_NOT_PROVIDED = object()


class StateManager:
    # 重装收到自身位置，指挥席 P-007 收到同方哨兵位置。
    SEAT_POSITION_OWNERS = {1: 1, 101: 101, 6: 7, 106: 107}
    GAME_SECONDS_MIN = -2147483648
    GAME_SECONDS_MAX = 2147483647

    OUTPOST_HP_MAX = 1000  # RM27 比赛规则 §5.6.1
    BASE_HP_MAX = 10000  # §5.6.1, also the reference for remote healing
    SCORE_MIN = 0
    SCORE_MAX = 999
    ECONOMY_MIN = 0
    ECONOMY_MAX = 4294967295
    # Appendix 2 IDs; robot_health on MQTT is a separate, documented 8-item view.
    BASIC_ROBOT_IDS = (1, 3, 4, 5, 6, 7, 101, 103, 104, 105, 106, 107)
    # Opening fixtures: heavy, level-1 health-first infantry, automatic sentry.
    # Rules tables 5-16, 5-17 and 3-6. No static HP is specified for aircraft.
    OPENING_MAX_HEALTH = {1: 400, 3: 200, 4: 200, 5: 200, 7: 400}
    # Rules tables 3-6, 5-16 and 5-18. Level-1 default infantry and automatic
    # sentry only. No opening limit is specified for heavy or aircraft.
    # Pairs of (max_heat, heat_cooldown_rate per second).
    OPENING_HEAT = {3: (40, 12.0), 4: (40, 12.0), 5: (40, 12.0), 7: (260, 30.0)}
    # Chassis limit in W (rules tables 5-16, 5-17, 3-6). Default infantry
    # chassis is health-first. No opening chassis limit is given for aircraft.
    OPENING_MAX_POWER = {1: 50, 3: 45, 4: 45, 5: 45, 7: 100}
    # Rules table 2-1 and §5.1.4, fig. 5-2. Ground robots start at 60 J.
    # The two samples are independent after initialization.
    OPENING_BUFFER_ENERGY = dict.fromkeys((1, 3, 4, 5, 7), 60)
    # Rules tables 3-3, 3-5 and 3-6. No opening allowance is given for the air system.
    OPENING_REMAINING_AMMO = {1: 0, 3: 0, 4: 0, 5: 0, 7: 300}
    LEGACY_MAX_HP = 65535  # Compatibility UDP packs a positive simulation limit as uint16.
    _default_robot_max_hp = 600  # Legacy demo fallback only.
    TEAM_NAMES = ("red", "blue")
    # Fixed 2027 communication protocol §2.2.12, PDF 63–64. Armor is one
    # optional scalar; the message does not identify individual armor plates.
    MODULE_STATUS_FIELDS = (
        "power_manager", "rfid", "light_strip", "small_shooter", "big_shooter",
        "uwb", "armor", "video_transmission", "capacitor", "main_controller",
        "modular_42mm",
    )

    # Fixed 2027 communication protocol §2.2.8, PDF 59 (printed 58).
    INJURY_FIELDS = (
        "total_damage", "collision_damage", "small_projectile_damage",
        "large_projectile_damage", "dart_splash_damage", "module_offline_damage",
        "offline_damage", "penalty_damage", "server_kill_damage", "killer_id",
    )

    # Fixed 2027 communication protocol §2.2.9, PDF 60 (printed 59).
    RESPAWN_BOOL_FIELDS = {"is_pending_respawn", "can_free_respawn", "can_pay_for_respawn"}
    RESPAWN_UINT_FIELDS = {"total_respawn_progress", "current_respawn_progress", "gold_cost_for_respawn"}

    def __init__(self):
        self.lock = threading.Lock()
        self.running = False
        self._worker = None
        self._stop_event = threading.Event()

        # 按协议消息分组维护后端状态；红蓝方数据仍保留在服务端，
        # 发送 MQTT/UDP 时再根据客户端视角转换成己方/敌方字段。
        self.game_status = self._create_game_status_state()
        self.global_logistics_status = self._create_global_logistics_status_state()
        self.global_unit_status = self._create_global_unit_status_state()
        self.stopped_outposts = set()
        self._base_notice_due = {}
        self.pending_outpost_stops = {}

        self._reset_rune_states()
        self._reset_request_context_locked()
        self._reset_performance_samples_locked()
        self._reset_seat_samples_locked()

        self.air_support = {
            "red_status": 0,
            "blue_status": 0,
            "red_left_time": 30,
            "blue_left_time": 30,
            "red_default_time": 30,
            "blue_default_time": 30,
            "red_cost_coins": 0,
            "blue_cost_coins": 0,
            "red_mode": "free",
            "blue_mode": "free",
            "red_is_being_targeted": 0,
            "blue_is_being_targeted": 0,
            "red_shooter_status": 1,
            "blue_shooter_status": 1,
            "active_team": "",
            "last_command_team": "",
        }

        self.tech_core_motion_state = {
            "maximum_difficulty_level": 1,
            "basic_state": 1,
            "status": 1,  # 兼容旧版模拟器界面和状态结构
            "putin_state": 0,
            "move_state": 0,
            "rotate_state": 0,
            "enemy_core_status": 0,
            "remain_time_all": 0,
            "remain_time_step": 0,
        }

        self.deploy_mode_status_by_team = self._create_deploy_mode_status_by_team()
        self.deploy_mode_status = 0
        self.current_robot_id = 1
        # Fortress IDs and signed progress use the receiving team's viewpoint.
        self.mechanism_samples_by_team = {}
        self.mechanism_publishing = True
        self.mechanism_form_generation = 0
        self.robot_performance_selection_sync = {
            "shooter": 1,
            "chassis": 1,
            "sentry_control": 0,
        }
        self.robot_static_status = self._create_robot_static_status_state()
        self.robot_dynamic_status = self._create_robot_dynamic_status_state()
        self.robot_module_status = self._create_robot_module_status_state()
        self.robot_module_publishing = True
        self.sentry_status_sync = {
            "posture_id": 0,
            "is_weakened": False,
            "is_powered": False,
        }
        self.robot_path_plan_info = {
            "intention": 1,
            "start_pos_x": 0,
            "start_pos_y": 0,
            "offset_x": [],
            "offset_y": [],
            "sender_id": 7,
        }
        self.last_game_result = {
            "winner": 0,
            "winner_label": "未结算",
            "reason": "",
            "end_reason": 255,
            "red_score": 0,
            "blue_score": 0,
        }
        self.pending_game_result_reason = ""
        self.pending_game_result_end_reason = 255

        self.event_queue = []        # 0x0101 EVENT_DATA 专用队列
        self.warning_queue = []      # 0x0104 REFEREE_WARNING 专用队列
        self.game_result_queue = []  # 0x0002 GAME_RESULT 专用队列
        self._game_result_enqueued = False
        self.kicked_all = False # 踢出全员标记（用于裁判系统“踢出所有”）
        self.penalty_counts = {} # 判罚计数字典: key=(level, offending_robot_id), value=次数

        # 机器人位置 (x, y, 角度) - 归一化 0.0 到 1.0 还是米?
        # 协议使用米。地图通常为 28m x 15m。
        self.positions = [
            {"x": 2.0 + (index % 6) * 2.0, "y": 2.0 if rid < 100 else 10.0,
             "angle": 0.0 if rid < 100 else 180.0}
            for index, rid in enumerate(self.BASIC_ROBOT_IDS)
        ]
        self._initial_positions = [dict(position) for position in self.positions]
        self._match_simulation_clock_active = False
        self.match_simulation_status = {
            "state": "idle",
            "status": "idle",
            "mode": "quick",
            "speed": 1.0,
            "features": {"positions": True, "hp": True, "events": True},
            "elapsed": 0.0,
            "elapsed_sec": 0.0,
            "remaining": 90.0,
            "remaining_sec": 90.0,
            "duration": 90.0,
            "duration_sec": 90.0,
            "current_stage": 0,
            "phase": "idle",
            "pause_reason": "",
            "recent_events": [],
        }

        self.logs = []

        # --- 复活相关 ---
        # 机器人 ID 顺序与 robot_health 列表索引保持一致
        self.robot_ids = list(self.BASIC_ROBOT_IDS)
        self.robot_static_by_id = {}
        self.robot_dynamic_by_id = {}
        self.robot_module_by_id = {}
        for rid in self.robot_ids:
            self.current_robot_id = rid
            self.robot_static_by_id[rid] = self._create_robot_static_status_state()
            self.robot_dynamic_by_id[rid] = self._create_robot_dynamic_status_state()
            self.robot_module_by_id[rid] = self._create_robot_module_status_state()
        self.current_robot_id = 1
        self.robot_static_status = self.robot_static_by_id[1]
        self.robot_dynamic_status = self.robot_dynamic_by_id[1]
        self.robot_module_status = self.robot_module_by_id[1]

        # Absent robot = no fixture yet. An explicitly saved {} is an empty packet.
        self.robot_respawn_statuses = {}
        self.robot_respawn_publishing = True
        self.robot_injury_stats = {}
        self.robot_injury_publishing = True
        self.dead_fixture_robots = set()
        self.life_form_generation = 0  # Local console draft guard, never sent on MQTT.

        # 黄牌统计状态
        self.last_yellow_ts = {rid: 0.0 for rid in self.robot_ids}
        self.yellow_streak = {rid: 0 for rid in self.robot_ids}
        self.yellow_count = {rid: 0 for rid in self.robot_ids}
        self.double_yellow_count = 0

        # 复活信息以 robot_id 为键保存
        self.respawn_info = {}
        for rid in self.robot_ids:
            self.respawn_info[rid] = {
                "is_pending": False,              # 是否在复活队列中
                "start_ts": 0.0,                  # 触发时间戳
                "total_progress": 0,              # 需要的总进度
                "current_progress": 0,            # 当前进度
                "can_free": False,                # 是否允许免费复活
                "can_pay": False,                # 是否允许金币买活
                "gold_cost": 100,                 # 默认金币消耗
                "immediate_exchange_count": 0,    # 累计立即复活次数
                "is_dead": False,                 # 是否处于死亡状态
                "last_immediate_ts": 0.0,         # 最近一次立即复活时间戳
                "notified_complete": False        # 读条完成是否已通知（防止重复入队）
            }

        # 进度推进时间基准
        self._last_respawn_tick = time.time()
        self._default_respawn_gold_cost = 100

        # --- 飞镖相关 ---
        self.dart_status_by_team = {
            "red": self._create_dart_status(),
            "blue": self._create_dart_status(),
        }
        self.active_dart_team = "red"
        self.dart_status = dict(self.dart_status_by_team[self.active_dart_team])
        self.last_buff_status = self._create_buff_status_state()
        self.last_event_command = self._create_event_command_state()
        self.custom_byte_block_form = self._create_custom_byte_block_form_state()
        self.custom_byte_block_hex = ""

        self.log("System", "Server Initialized")

    @staticmethod
    def _create_game_status_state():
        return {
            "current_round": 1,
            "total_rounds": 3,
            "red_score": 0,
            "blue_score": 0,
            "current_stage": 0, # 0: 未开始
            "stage_countdown_sec": 300,
            "stage_elapsed_sec": 0,
            "is_paused": False,
            "game_result": 255,
            "end_reason": 255,
        }

    @staticmethod
    def _create_rune_state():
        return {
            "rune_status": 1,
            "activated_arms": 0,
            "average_rings": 0,
            "last_rune_activation": "",
        }

    def _reset_rune_states(self):
        self._clear_rune_scenario_locked()
        self._rune_edits = {team: 0 for team in self.TEAM_NAMES}
        self._rune_actions = dict(self._rune_edits)
        self.pending_rune_results = {}
        self.referee_info_by_team = {
            team: self._create_rune_state() for team in self.TEAM_NAMES
        }
        self.active_rune_team = "red"
        self.referee_info = dict(self.referee_info_by_team[self.active_rune_team])

    @staticmethod
    def _create_deploy_mode_status_by_team():
        return {
            "red": 0,
            "blue": 0,
        }

    @staticmethod
    def _normalize_rune_type(rune_type):
        try:
            value = int(rune_type)
        except Exception:
            text = str(rune_type or "").strip().lower()
            return 2 if text in {"large", "big", "2"} else 1
        return 2 if value == 2 else 1

    @classmethod
    def _rune_type_label(cls, rune_type):
        return "大能量机关" if cls._normalize_rune_type(rune_type) == 2 else "小能量机关"

    @staticmethod
    def _create_dart_status():
        return {
            "target_id": 2,
            "open": 0,
        }

    @staticmethod
    def _create_event_command_state():
        return {
            "event_id": 14,
            "param": "",
        }

    @staticmethod
    def _create_custom_byte_block_form_state():
        return {
            "encoding": "hex",
            "hex_data": "01 02 03 04",
            "text_data": "SIM",
        }

    @staticmethod
    def _create_buff_status_state():
        return {
            "robot_id": 0,
            "buff_type": 1,
            "buff_level": 1,
            "buff_max_time": 30,
            "buff_left_time": 30,
        }

    @classmethod
    def _opening_hp(cls, robot_id):
        return cls.OPENING_MAX_HEALTH.get(robot_id % 100, cls._default_robot_max_hp)

    def _create_robot_static_status_state(self):
        state = {
            "connection_state": 1,
            "field_state": 0,
            "alive_state": 1,
            "robot_id": int(self.current_robot_id or 1),
            # P-003 user-designated RM26 simulator convention, renamed by RM27 IDs.
            "robot_type": int(self.current_robot_id or 1) % 100,
            "performance_system_shooter": 1,
            "performance_system_chassis": 1,
            "level": 1,
        }
        # §2.2.10 gives no opening max_chassis_energy for any role.
        if state["robot_type"] in self.OPENING_MAX_HEALTH:
            state["max_health"] = self.OPENING_MAX_HEALTH[state["robot_type"]]
        if state["robot_type"] in self.OPENING_HEAT:
            state["max_heat"], state["heat_cooldown_rate"] = self.OPENING_HEAT[state["robot_type"]]
        if state["robot_type"] in self.OPENING_MAX_POWER:
            state["max_power"] = self.OPENING_MAX_POWER[state["robot_type"]]
        if state["robot_type"] in self.OPENING_BUFFER_ENERGY:
            state["max_buffer_energy"] = self.OPENING_BUFFER_ENERGY[state["robot_type"]]
        return state

    def _create_robot_dynamic_status_state(self):
        state = {
            "current_heat": 0.0,
            "last_projectile_fire_rate": 0.0,
            "reserved": 0,
            # Rules table 2-1 defines the opening flag, not an initial countdown.
            "is_out_of_combat": True,
            # The two permissions are independent simulator fixtures.
            "can_remote_heal": True,
            "can_remote_ammo": True,
        }
        # Only ground robots have a defined opening value (rules §5.1.4).
        role = self.current_robot_id % 100
        if role in self.OPENING_MAX_HEALTH:
            state["current_health"] = self._opening_hp(self.current_robot_id)
        if role in self.OPENING_REMAINING_AMMO:
            # A fresh ground-robot sample starts at zero, independent of its allowance.
            state["total_projectiles_fired"] = 0
            state["remaining_ammo"] = self.OPENING_REMAINING_AMMO[role]
        if role in self.OPENING_BUFFER_ENERGY:
            state["current_buffer_energy"] = self.OPENING_BUFFER_ENERGY[role]
        # Rules §5.5.1, table 5-15. Only infantry uses experience. The two
        # opening fixtures are independent once the operator starts editing.
        if role in (3, 4, 5):
            state.update(current_experience=0, experience_for_upgrade=550)
        return state

    @classmethod
    def _create_robot_module_status_state(cls):
        # None means omitted, not an online module. The console supplies
        # explicit fixtures instead of silently creating "all healthy" data.
        return dict.fromkeys(cls.MODULE_STATUS_FIELDS)

    @staticmethod
    def _normalize_sentry_posture_id(posture_id):
        try:
            value = int(posture_id)
        except Exception:
            value = 1
        return value if value in (1, 2, 3) else 1

    @classmethod
    def _resolve_sentry_command_effect(cls, command_id):
        try:
            value = int(command_id or 0)
        except Exception:
            value = 0

        command_name_map = {
            1: "supply_hp_ammo",
            3: "remote_ammo",
            4: "remote_heal",
            5: "confirm_respawn",
            6: "pay_respawn",
            7: "attack_posture",
            8: "defense_posture",
            9: "move_posture",
            10: "enhanced_attack_posture",
            11: "enhanced_defense_posture",
            12: "enhanced_move_posture",
        }
        posture_map = {
            7: 1,
            8: 2,
            9: 3,
            10: 1,
            11: 2,
            12: 3,
        }
        return {
            "command_id": value,
            "name": command_name_map.get(value, "unknown"),
            "is_valid": value in command_name_map,
            "posture_id": posture_map.get(value),
        }

    @staticmethod
    def _create_global_logistics_status_state():
        return {
            "red_economy": 550,
            "blue_economy": 550,
            "red_total_economy_obtained": 550,
            "blue_total_economy_obtained": 550,
            "red_total_damage": 0,
            "blue_total_damage": 0,
            "red_tech_level": 1,
            "blue_tech_level": 1,
            "red_encryption_level": 1,
            "blue_encryption_level": 1,
        }

    def _create_global_unit_status_state(self):
        opening_hp = [self._opening_hp(rid) for rid in self.BASIC_ROBOT_IDS]
        return {
            "base_max_health": self.BASE_HP_MAX,
            "base_health": self.BASE_HP_MAX,
            "base_status": 0,
            "base_shield": 1,
            "outpost_max_health": self.OUTPOST_HP_MAX,
            "outpost_health": self.OUTPOST_HP_MAX,
            "outpost_status": 1,
            # --- 分队伍数据 ---
            "red_base_health": self.BASE_HP_MAX,
            "blue_base_health": self.BASE_HP_MAX,
            "red_base_status": 0,
            "blue_base_status": 0,
            "red_base_shield": 1,
            "blue_base_shield": 1,
            "red_outpost_health": self.OUTPOST_HP_MAX,
            "blue_outpost_health": self.OUTPOST_HP_MAX,
            "red_outpost_status": 1,
            "blue_outpost_status": 1,
            "red_outpost_destroyed": False,
            "blue_outpost_destroyed": False,
            "robot_health": opening_hp.copy(),
            "robot_max_hp": opening_hp,
            "robot_bullets": [0] * 12,
            "robot_heat": [0.0] * 12,
            "robot_heat_manual_hold": [True] * 12,
            "robot_fire_rate": [0.0] * 12,
            "robot_speed_over_limit": [False] * 12,
            "robot_power_over_limit": [False] * 12,
            "robot_level": [1] * 12,
            "robot_power": [0] * 12,
            "total_damage_red": 0,
            "total_damage_blue": 0,
            "total_CP_red": 0,
            "total_CP_blue": 0,
        }

    def _get_robot_fire_rate_limit(self, robot_id):
        """根据机器人类型返回射速上限（m/s）。"""
        try:
            normalized_id = int(robot_id) % 100
        except Exception:
            normalized_id = 0

        if normalized_id == 1:
            return 12.0
        if normalized_id == 2:
            return 30.0
        return 25.0

    def _get_robot_power_limit(self, robot_id):
        """返回机器人功率超限阈值（W）。"""
        return 120.0

    @staticmethod
    def _stage_default_countdown(stage):
        defaults = {
            0: 300,
            1: 180,
            2: 15,
            3: 5,
            4: 420,
            5: 0,
        }
        try:
            return int(defaults.get(int(stage), 0))
        except Exception:
            return 0

    @staticmethod
    def _winner_label(winner):
        labels = {
            0: "平局",
            1: "红方",
            2: "蓝方",
        }
        try:
            return labels.get(int(winner), "未知")
        except Exception:
            return "未知"

    @staticmethod
    def _normalize_robot_performance_value(value, maximum, default=0):
        try:
            normalized = int(value)
        except Exception:
            normalized = int(default)
        return max(0, min(int(maximum), normalized))

    @staticmethod
    def _normalize_robot_status_uint(value, default=0, minimum=0, maximum=4294967295):
        try:
            normalized = int(value)
        except Exception:
            normalized = int(default)
        return max(int(minimum), min(int(maximum), normalized))

    @staticmethod
    def _normalize_robot_status_float(value, default=0.0, minimum=None, maximum=None):
        try:
            normalized = float(value)
        except Exception:
            normalized = float(default)
        if minimum is not None:
            normalized = max(float(minimum), normalized)
        if maximum is not None:
            normalized = min(float(maximum), normalized)
        return normalized

    @staticmethod
    def _normalize_robot_status_bool(value, default=False):
        if isinstance(value, str):
            normalized = value.strip().lower()
            if normalized in {"1", "true", "yes", "on"}:
                return True
            if normalized in {"0", "false", "no", "off"}:
                return False
        if value is None:
            return bool(default)
        return bool(value)

    def can_pay_for_respawn(self, robot_id, cost):
        """
        检查指定机器人是否有足够的金币支付复活费用。
        参数 robot_id: 机器人 id（与 self.robot_ids 中的 id 对应）
        参数 cost: 需要支付的金币数（int）
        返回: bool - 是否可以支付
        """
        try:
            if cost is None:
                return False
            cost = int(cost)
        except Exception:
            return False

        # 根据机器人 id 判断队伍（小于 100 视为红，>=100 视为蓝）
        try:
            team = "blue" if int(robot_id) >= 100 else "red"
        except Exception:
            team = "red"

        if team == "red":
            econ = self.global_logistics_status.get("red_economy", 0)
        else:
            econ = self.global_logistics_status.get("blue_economy", 0)

        try:
            econ = int(econ)
        except Exception:
            econ = 0

        return econ >= cost

    @staticmethod
    def _clamp(value, minimum, maximum):
        return max(minimum, min(maximum, int(value)))

    @classmethod
    def _clamp_base_hp(cls, hp):
        return cls._clamp(hp, 0, cls.BASE_HP_MAX)

    @staticmethod
    def _normalize_team(team):
        if isinstance(team, str):
            value = team.strip().lower()
            if value in ("blue", "b", "2", "enemy"):
                return "blue"
        if team == 2:
            return "blue"
        return "red"

    def _current_team_name(self):
        try:
            return "blue" if int(self.current_robot_id or 1) >= 100 else "red"
        except Exception:
            return "red"

    def start(self):
        if self.running:
            return
        self._stop_event.clear()
        self.running = True
        self.log("System", "Simulation Started")
        self._worker = threading.Thread(target=self._update_loop, daemon=True)
        self._worker.start()

    def stop(self):
        self.running = False
        self._stop_event.set()
        if self._worker is not None and self._worker is not threading.current_thread():
            self._worker.join(timeout=2)
        with self.lock:
            self._clear_rune_scenario_locked()
        self.log("System", "Simulation Stopped")

    def _update_loop(self):
        while self.running:
            if self._stop_event.wait(1) or not self.running:
                break
            with self.lock:
                if not self.running:
                    break
                now = time.time()
                if self.game_status["is_paused"]:
                    self._last_respawn_tick = now  # 暂停时不推进复活进度，重置基准时间
                    continue

                stage = self.game_status["current_stage"]

                # 一键赛事演示由单调时钟以 10 Hz 原子写入阶段，避免与这里的 1 Hz
                # 传统倒计时重复推进；其余热量、复活等后台状态仍沿用本循环。
                if (
                    not self._match_simulation_clock_active
                    and stage in [1, 2, 3, 4]
                ):  # 有倒计时的阶段
                    self.game_status["stage_countdown_sec"] -= 1
                    self.game_status["stage_elapsed_sec"] += 1

                    # 阶段自动转换
                    if self.game_status["stage_countdown_sec"] <= 0:
                        if stage == 1:  # 准备阶段结束 -> 自检阶段
                            self.game_status["current_stage"] = 2
                            self.game_status["stage_countdown_sec"] = 15
                            self.game_status["stage_elapsed_sec"] = 0
                            self.log("Referee", "自动进入自检阶段 (Stage 2)")
                        elif stage == 2:  # 自检阶段结束 -> 五秒倒计时
                            self.game_status["current_stage"] = 3
                            self.game_status["stage_countdown_sec"] = 5
                            self.game_status["stage_elapsed_sec"] = 0
                            self.log("Referee", "自动进入五秒倒计时 (Stage 3)")
                        elif stage == 3:  # 五秒倒计时结束 -> 比赛开始
                            self.game_status["current_stage"] = 4
                            self.game_status["stage_countdown_sec"] = 420
                            self.game_status["stage_elapsed_sec"] = 0
                            self.log("Referee", "比赛开始! (Stage 4)")
                        elif stage == 4:  # 比赛时间结束 -> 结算
                            self.game_status["current_stage"] = 5
                            self.game_status["stage_countdown_sec"] = 0
                            self.game_status["stage_elapsed_sec"] = 0
                            self.game_status["is_paused"] = False
                            self.log("Referee", "比赛时间结束，进入结算阶段 (Stage 5)")
                            self.pending_game_result_reason = "比赛时间结束"
                            self.pending_game_result_end_reason = 1
                            self._enqueue_game_result()
                    self._sync_rune_clock_locked()

                # 热量自动冷却：统一 30/s
                try:
                    robot_heat = self.global_unit_status.get("robot_heat", [])
                    robot_fire_rate = self.global_unit_status.get("robot_fire_rate", [])
                    robot_speed_over_limit = self.global_unit_status.get("robot_speed_over_limit", [])
                    robot_power = self.global_unit_status.get("robot_power", [])
                    robot_power_over_limit = self.global_unit_status.get("robot_power_over_limit", [])
                    robot_heat_manual_hold = self.global_unit_status.get("robot_heat_manual_hold", [])
                    for i in range(len(robot_heat)):
                        h = int(robot_heat[i])
                        is_manual_hold = bool(robot_heat_manual_hold[i]) if i < len(robot_heat_manual_hold) else False
                        if h > 0 and not is_manual_hold:
                            robot_heat[i] = max(0, h - 30)

                        # 检查热量上限并发送判罚 (超限)
                        if robot_heat[i] > 240:
                            try:
                                rid = self.robot_ids[i]
                                self.warning_queue.append({
                                    "type": "referee_warning",
                                    "level": 5, # 5 对应 PenaltyInfo penalty_type=5
                                    "offending_robot_id": rid,
                                    "count": 1
                                })
                                self.log("Referee", f"Robot {rid} overheated! Heat: {robot_heat[i]} > 240. Issuing level 5 penalty.")
                            except Exception:
                                pass

                        # 检查射速上限并发送判罚（超限 -> penalty_type=6）
                        try:
                            current_fire_rate = float(robot_fire_rate[i]) if i < len(robot_fire_rate) else 0.0
                            rid = self.robot_ids[i]
                            fire_rate_limit = self._get_robot_fire_rate_limit(rid)
                            was_over_limit = bool(robot_speed_over_limit[i]) if i < len(robot_speed_over_limit) else False
                            is_over_limit = current_fire_rate > fire_rate_limit
                            if i < len(robot_speed_over_limit):
                                robot_speed_over_limit[i] = is_over_limit
                            if is_over_limit and not was_over_limit:
                                self.warning_queue.append({
                                    "type": "referee_warning",
                                    "level": 6,
                                    "offending_robot_id": rid,
                                    "count": 1
                                })
                                self.log(
                                    "Referee",
                                    f"Robot {rid} fire rate over limit! FireRate: {current_fire_rate} > {fire_rate_limit}. Issuing level 6 penalty."
                                )
                        except Exception:
                            pass

                        # 检查功率上限并发送判罚（超限 -> penalty_type=4）
                        try:
                            current_power = float(robot_power[i]) if i < len(robot_power) else 0.0
                            rid = self.robot_ids[i]
                            power_limit = self._get_robot_power_limit(rid)
                            was_power_over_limit = bool(robot_power_over_limit[i]) if i < len(robot_power_over_limit) else False
                            is_power_over_limit = current_power > power_limit
                            if i < len(robot_power_over_limit):
                                robot_power_over_limit[i] = is_power_over_limit
                            if is_power_over_limit and not was_power_over_limit:
                                self.warning_queue.append({
                                    "type": "referee_warning",
                                    "level": 4,
                                    "offending_robot_id": rid,
                                    "count": 1
                                })
                                self.log(
                                    "Referee",
                                    f"Robot {rid} power over limit! Power: {current_power} > {power_limit}. Issuing level 4 penalty."
                                )
                        except Exception:
                            pass
                except Exception as e:
                    self.log("Referee", f"Heat cooldown error: {e}")

                # --- 复活进度推进（按时间戳差值计算，每秒推进 1）---
                delta_sec = int(now - self._last_respawn_tick)
                if delta_sec > 0:
                    for rid, info in list(self.respawn_info.items()):
                        if info.get("is_pending"):
                            info["current_progress"] += delta_sec * 1
                            # 检查是否完成：不再自动复活，等待手动确认
                            if info["current_progress"] >= info.get("total_progress", 0):
                                info["current_progress"] = info.get("total_progress", info["current_progress"])
                                info["can_free"] = True  # 读条完成后允许免费复活
                                # 仅首次读条完成时入队通知，保持 is_pending=True，is_dead=True 由确认指令处理
                                if not info.get("notified_complete", False):
                                    robot_index = None
                                    try:
                                        robot_index = self.robot_ids.index(rid)
                                    except ValueError:

                                        robot_index = None
                                    self.event_queue.append({
                                        "id": 201,
                                        "robot_id": rid,
                                        "robot_index": robot_index,
                                        "type": "robot_respawn_status",
                                        "is_pending": True
                                    })
                                    info["notified_complete"] = True

                    # 更新基准时间，避免浮点累积
                    self._last_respawn_tick += delta_sec

                active_team = str(self.air_support.get("active_team", "")).strip().lower()
                if active_team in ("red", "blue"):
                    left_key = f"{active_team}_left_time"
                    status_key = f"{active_team}_status"
                    cost_key = f"{active_team}_cost_coins"
                    mode_key = f"{active_team}_mode"
                    remaining = max(0, int(self.air_support.get(left_key, 0)))
                    mode_name = str(self.air_support.get(mode_key, "free")).strip().lower()
                    if remaining > 0:
                        self.air_support[left_key] = remaining - 1
                    elif mode_name == "paid":
                        self.air_support[left_key] = 0
                        self.air_support[cost_key] = max(
                            0, int(self.air_support.get(cost_key, 0))
                        ) + 1
                    else:
                        self.air_support[left_key] = 0
                        self.air_support[status_key] = 0
                        self.air_support["active_team"] = ""
                        self.log("Referee", f"Air support finished automatically for {active_team}")

                # Buff 剩余时间倒计时
                buff_status = self.last_buff_status
                if int(buff_status.get("buff_left_time", 0)) > 0:
                    buff_status["buff_left_time"] = max(
                        0, int(buff_status.get("buff_left_time", 0)) - 1
                    )
                    if buff_status["buff_left_time"] == 0:
                        self.log(
                            "Referee",
                            f"Buff expired: robot_id={buff_status.get('robot_id', 0)} type={buff_status.get('buff_type', 0)}",
                        )

    # --- 裁判动作 ---
    def start_match(self):
        """
        开始比赛流程
        按照官方协议阶段流转: 0(未开始) -> 1(准备阶段) -> 2(自检阶段) -> 3(五秒倒计时) -> 4(比赛中) -> 5(结算)
        """
        with self.lock:
            if self.game_status["current_stage"] == 0:
                # 从未开始 -> 准备阶段
                self.game_status["current_stage"] = 1  # 准备阶段
                self.game_status["stage_countdown_sec"] = 180  # 准备阶段 3 分钟
                self.game_status["stage_elapsed_sec"] = 0
                self.game_status["is_paused"] = False
                self.log("Referee", "进入准备阶段 (Stage 1)")
            elif self.game_status["current_stage"] == 1:
                # 准备阶段 -> 自检阶段
                self.game_status["current_stage"] = 2  # 自检阶段
                self.game_status["stage_countdown_sec"] = 15  # 15秒自检
                self.game_status["stage_elapsed_sec"] = 0
                self.log("Referee", "进入自检阶段 (Stage 2)")
            elif self.game_status["current_stage"] == 2:
                # 自检阶段 -> 五秒倒计时
                self.game_status["current_stage"] = 3  # 五秒倒计时
                self.game_status["stage_countdown_sec"] = 5
                self.game_status["stage_elapsed_sec"] = 0
                self.log("Referee", "进入五秒倒计时 (Stage 3)")
            elif self.game_status["current_stage"] == 3:
                # 五秒倒计时 -> 比赛中
                self.game_status["current_stage"] = 4  # 比赛中
                self.game_status["stage_countdown_sec"] = 420  # 7分钟比赛
                self.game_status["stage_elapsed_sec"] = 0
                self.log("Referee", "比赛开始! (Stage 4)")
            elif self.game_status["current_stage"] == 5:
                # 结算阶段：再次点击“开始比赛”进入下一轮（仅当未到最后一轮）
                current_round = int(self.game_status.get("current_round", 1))
                total_rounds = max(1, int(self.game_status.get("total_rounds", 1)))

                if current_round < total_rounds:
                    self.game_status["current_round"] = current_round + 1
                    # 进入下一轮时保留当前大比分（red_score/blue_score）
                    self._reset_game_state(reset_series_score=False)
                    self.game_status["current_stage"] = 1  # 准备阶段
                    self.game_status["stage_countdown_sec"] = 180  # 准备阶段 3 分钟
                    self.log("Referee", f"进入第 {self.game_status['current_round']} 轮准备阶段 (Stage 1)")
                else:
                    # 最后一轮结算完成后点击“开始比赛”回到未开始状态
                    self._reset_game_state()
                    self.game_status["current_stage"] = 0  # 回到未开始状态
                    self.game_status["stage_countdown_sec"] = self._stage_default_countdown(0)
                    self.game_status["stage_elapsed_sec"] = 0
                    self.game_status["is_paused"] = False
                    self.log("Referee", "已是最后一轮结算，点击开始比赛回到未开始状态")
    '''
            elif self.game_status["current_stage"] in [4, 5]:
                # 如果在比赛中或结算阶段，重置为未开始状态，然后进入准备阶段
                self._reset_game_state()
                self.game_status["current_stage"] = 1  # 准备阶段
                self.game_status["stage_countdown_sec"] = 180  # 准备阶段 3 分钟
                self.log("Referee", "重置比赛，进入准备阶段 (Stage 1)")
    '''

    def skip_to_battle(self):
        with self.lock:
            self._skip_to_battle_locked()

    def _skip_to_battle_locked(self):
        previous_stage = int(self.game_status.get("current_stage", 0))
        self.game_status["current_stage"] = 4
        self.game_status["stage_countdown_sec"] = 420
        self.game_status["stage_elapsed_sec"] = 0
        self.game_status["is_paused"] = False
        self._sync_rune_clock_locked()
        self.log("Referee", f"Skip to battle stage: {previous_stage} -> 4")

    def _reset_game_state(self, reset_series_score=True):
        """重置比赛状态到初始值"""
        if reset_series_score:
            self.game_status["red_score"] = 0
            self.game_status["blue_score"] = 0
        self.global_logistics_status = self._create_global_logistics_status_state()
        self.game_status["stage_countdown_sec"] = self._stage_default_countdown(
            self.game_status.get("current_stage", 0)
        )
        self.game_status["stage_elapsed_sec"] = 0
        self.game_status["is_paused"] = False
        self._game_result_enqueued = False
        self.penalty_counts = {}
        self.event_queue.clear()
        self.warning_queue.clear()
        self.game_result_queue.clear()
        self.last_yellow_ts = {rid: 0.0 for rid in self.robot_ids}
        self.yellow_streak = {rid: 0 for rid in self.robot_ids}
        self.yellow_count = {rid: 0 for rid in self.robot_ids}
        self.double_yellow_count = 0
        # 重置血量
        self.global_unit_status["robot_max_hp"] = [self._opening_hp(rid) for rid in self.robot_ids]
        for i in range(len(self.global_unit_status["robot_health"])):
            self.global_unit_status["robot_health"][i] = int(self.global_unit_status["robot_max_hp"][i])
            self.global_unit_status["robot_bullets"][i] = 0
            self.global_unit_status["robot_heat"][i] = 0
            self.global_unit_status["robot_heat_manual_hold"][i] = True
            self.global_unit_status["robot_fire_rate"][i] = 0
            self.global_unit_status["robot_speed_over_limit"][i] = False
            self.global_unit_status["robot_power_over_limit"][i] = False
            self.global_unit_status["robot_level"][i] = 1
            self.global_unit_status["robot_power"][i] = 0
        self.global_unit_status["base_health"] = self.BASE_HP_MAX
        self.global_unit_status["base_status"] = 0
        self.global_unit_status["base_shield"] = 1
        self.global_unit_status["outpost_health"] = self.OUTPOST_HP_MAX
        self.global_unit_status["outpost_status"] = 1
        self.global_unit_status["red_base_health"] = self.BASE_HP_MAX
        self.global_unit_status["blue_base_health"] = self.BASE_HP_MAX
        self.global_unit_status["red_base_status"] = 0
        self.global_unit_status["blue_base_status"] = 0
        self.global_unit_status["red_base_shield"] = 1
        self.global_unit_status["blue_base_shield"] = 1
        self.global_unit_status["red_outpost_health"] = self.OUTPOST_HP_MAX
        self.global_unit_status["blue_outpost_health"] = self.OUTPOST_HP_MAX
        self.global_unit_status["red_outpost_status"] = 1
        self.global_unit_status["blue_outpost_status"] = 1
        self.stopped_outposts.clear()
        self._base_notice_due.clear()
        self.pending_outpost_stops.clear()
        self.global_unit_status["red_outpost_destroyed"] = False
        self.global_unit_status["blue_outpost_destroyed"] = False
        self.global_unit_status["total_damage_red"] = 0
        self.global_unit_status["total_damage_blue"] = 0
        self._reset_rune_states()
        self._reset_request_context_locked()
        self._reset_performance_samples_locked()
        self._reset_seat_samples_locked()
        self.air_support["red_status"] = 0
        self.air_support["blue_status"] = 0
        self.air_support["red_left_time"] = 30
        self.air_support["blue_left_time"] = 30
        self.air_support["red_default_time"] = 30
        self.air_support["blue_default_time"] = 30
        self.air_support["red_cost_coins"] = 0
        self.air_support["blue_cost_coins"] = 0
        self.air_support["red_mode"] = "free"
        self.air_support["blue_mode"] = "free"
        self.air_support["red_is_being_targeted"] = 0
        self.air_support["blue_is_being_targeted"] = 0
        self.air_support["red_shooter_status"] = 1
        self.air_support["blue_shooter_status"] = 1
        self.air_support["active_team"] = ""
        self.air_support["last_command_team"] = ""
        self.deploy_mode_status_by_team = self._create_deploy_mode_status_by_team()
        self.deploy_mode_status = 0
        self._clear_mechanism_samples_locked()
        self.robot_performance_selection_sync["shooter"] = 1
        self.robot_performance_selection_sync["chassis"] = 1
        self.robot_performance_selection_sync["sentry_control"] = 0
        self.sentry_status_sync["posture_id"] = 0
        self.sentry_status_sync["is_weakened"] = False
        self.robot_path_plan_info["intention"] = 1
        self.robot_path_plan_info["start_pos_x"] = 0
        self.robot_path_plan_info["start_pos_y"] = 0
        self.robot_path_plan_info["offset_x"] = []
        self.robot_path_plan_info["offset_y"] = []
        self.robot_path_plan_info["sender_id"] = 7
        self._reset_life_fixtures_locked()
        self.dart_status_by_team = {
            team_name: self._create_dart_status() for team_name in self.TEAM_NAMES
        }
        self.active_dart_team = "red"
        self.dart_status = dict(self.dart_status_by_team[self.active_dart_team])
        self.last_buff_status = self._create_buff_status_state()
        self.last_event_command = self._create_event_command_state()
        self.custom_byte_block_form = self._create_custom_byte_block_form_state()
        self.custom_byte_block_hex = ""
        self.last_game_result = {
            "winner": 0,
            "winner_label": "未结算",
            "reason": "",
            "end_reason": 255,
            "red_score": int(self.game_status.get("red_score", 0)),
            "blue_score": int(self.game_status.get("blue_score", 0)),
        }
        self.pending_game_result_reason = ""
        self.pending_game_result_end_reason = 255
        self.game_status["game_result"] = 255
        self.game_status["end_reason"] = 255
        saved_robot_id = self.current_robot_id
        for rid in self.robot_ids:
            self.current_robot_id = rid
            self.robot_static_by_id[rid] = self._create_robot_static_status_state()
            self.robot_dynamic_by_id[rid] = self._create_robot_dynamic_status_state()
        self.current_robot_id = saved_robot_id
        self._sync_basic_robot_locked()
        # 重置 respawn 状态
        for rid, info in self.respawn_info.items():
            info.update({
                "is_pending": False,
                "start_ts": 0.0,
                "total_progress": 0,
                "current_progress": 0,
                "can_free": False,
                "can_pay": False,
                "gold_cost": self._default_respawn_gold_cost,
                "immediate_exchange_count": 0,
                "is_dead": False,
                "last_immediate_ts": 0.0,
                "notified_complete": False
            })
        self.log("Referee", "比赛状态已重置")

    def kick_all(self):
        """踢出所有客户端：标记 kicked_all 并推送事件"""
        with self.lock:
            self.kicked_all = True
            self.log("Referee", "踢出所有客户端")
            self.event_queue.append({"id": 3001, "type": "kick_all"})

    def reset_all(self):
        """全局重置：阶段回到未开始，重置所有状态并清除踢出标记"""
        with self.lock:
            self._reset_game_state()
            self.game_status["current_stage"] = 0
            self.game_status["stage_countdown_sec"] = 300
            self.kicked_all = False
            self.event_queue.append({"id": 3002, "type": "reset_all"})
            self.log("Referee", "全局重置，阶段回到未开始")

    def get_dart_status(self, team=None):
        with self.lock:
            team_name = self._normalize_team(team or self.active_dart_team)
            dart_status = self.dart_status_by_team.get(
                team_name, self._create_dart_status()
            )
            return {
                "target_id": int(dart_status.get("target_id", 2)),
                "open": int(dart_status.get("open", 0)),
            }

    def set_dart_status_sync(self, target_id, open_state, team="red"):
        with self.lock:
            team_name = self._normalize_team(team)
            dart_status = self.dart_status_by_team.setdefault(
                team_name, self._create_dart_status()
            )
            dart_status["target_id"] = max(1, min(5, int(target_id or 2)))
            dart_status["open"] = max(0, min(2, int(open_state or 0)))
            self.log(
                "Referee",
                f"Set {team_name.upper()} DartSelectTargetStatusSync: "
                f"target_id={dart_status['target_id']}, open={dart_status['open']}",
            )
            self.active_dart_team = team_name
            self.dart_status = dict(dart_status)

    def _clear_mechanism_samples_locked(self):
        self.mechanism_samples_by_team.clear()
        self.mechanism_form_generation += 1

    def _check_mechanism_context_locked(self, generation):
        if generation is not None and generation != self.mechanism_form_generation:
            raise ValueError("阵营或局次已变化，请重新填写机制计时")

    def set_global_special_mechanism(self, mechanism_id, mechanism_time_sec, expected_generation=None):
        if not isinstance(mechanism_id, list) or not isinstance(mechanism_time_sec, list):
            raise ValueError("机制编号和对应秒数必须各为一个整数列表")
        if len(mechanism_id) != len(mechanism_time_sec):
            raise ValueError("机制编号与对应秒数的个数必须相同")
        if any(type(value) is not int or not 0 <= value <= 4294967295 for value in mechanism_id):
            raise ValueError("机制编号必须是 0 到 4294967295 的整数")
        if any(type(value) is not int or not -2147483648 <= value <= 2147483647 for value in mechanism_time_sec):
            raise ValueError("机制秒数必须是 -2147483648 到 2147483647 的整数")
        with self.lock:
            self._check_mechanism_context_locked(expected_generation)
            self.mechanism_samples_by_team[self._current_team_name()] = {
                "mechanism_id": mechanism_id.copy(), "mechanism_time_sec": mechanism_time_sec.copy(),
            }

    def set_global_special_mechanism_publishing(self, enabled, expected_generation=None):
        if not isinstance(enabled, bool):
            raise ValueError("机制计时周期发布开关必须是布尔值")
        with self.lock:
            self._check_mechanism_context_locked(expected_generation)
            self.mechanism_publishing = enabled

    def _reset_life_fixtures_locked(self, robot_id=None):
        if robot_id is None:
            self.robot_respawn_statuses.clear()
            self.robot_injury_stats.clear()
            self.dead_fixture_robots.clear()
        else:
            self.robot_respawn_statuses.pop(robot_id, None)
            self.robot_injury_stats.pop(robot_id, None)
            self.dead_fixture_robots.discard(robot_id)
        if robot_id is None or robot_id == self.current_robot_id:
            self.life_form_generation += 1

    def set_robot_injury_stat(self, robot_ref, *, expected_generation=None, **fields):
        robot_id = self._check_basic_uint(robot_ref, "robot_id")
        unknown = fields.keys() - set(self.INJURY_FIELDS)
        if unknown:
            raise ValueError(f"RobotInjuryStat 未定义字段：{', '.join(sorted(unknown))}")
        stats = {key: self._check_basic_uint(value, key)
                 for key, value in fields.items() if value is not None}
        self._save_life_fixture(robot_id, expected_generation, self.robot_injury_stats, "RobotInjuryStat", stats)

    def _save_life_fixture(self, robot_id, generation, fixtures, topic, sample):
        with self.lock:
            if robot_id != self.current_robot_id:
                raise ValueError("当前机器人已切换，请重新填写")
            if generation is not None and generation != self.life_form_generation:
                raise ValueError("机器人、存活状态或局次已变化，请重新填写")
            fixtures[robot_id] = sample
            self.log("Referee", f"Set {topic}: robot_id={robot_id}, fields={sample}")

    def set_robot_respawn_status(self, robot_ref, *, expected_generation=None, **fields):
        robot_id = self._check_basic_uint(robot_ref, "robot_id")
        unknown = fields.keys() - self.RESPAWN_BOOL_FIELDS - self.RESPAWN_UINT_FIELDS
        if unknown:
            raise ValueError(f"RobotRespawnStatus 未定义字段：{', '.join(sorted(unknown))}")
        sample = {}
        for key, value in fields.items():
            if value is None:
                continue
            if key in self.RESPAWN_BOOL_FIELDS:
                if not isinstance(value, bool):
                    raise ValueError(f"{key} 必须是布尔值")
                sample[key] = value
            else:
                sample[key] = self._check_basic_uint(value, key)
        self._save_life_fixture(robot_id, expected_generation, self.robot_respawn_statuses,
                                "RobotRespawnStatus", sample)

    def set_robot_respawn_publishing(self, enabled):
        if not isinstance(enabled, bool):
            raise ValueError("复活状态周期发布开关必须是布尔值")
        with self.lock:
            self.robot_respawn_publishing = enabled

    def get_robot_injury_stat(self, robot_id):
        with self.lock:
            stats = self.robot_injury_stats.get(robot_id)
            return None if stats is None else dict(stats)

    def set_robot_injury_publishing(self, enabled):
        if not isinstance(enabled, bool):
            raise ValueError("伤害统计周期发布开关必须是布尔值")
        with self.lock:
            self.robot_injury_publishing = enabled

    def set_robot_path_plan(
        self,
        intention=1,
        start_pos_x=0,
        start_pos_y=0,
        offset_x=None,
        offset_y=None,
        sender_id=7,
    ):
        with self.lock:
            next_offset_x = [int(v) for v in (offset_x or [])]
            next_offset_y = [int(v) for v in (offset_y or [])]
            self.robot_path_plan_info = {
                "intention": max(1, min(3, int(intention or 1))),
                "start_pos_x": max(0, int(start_pos_x or 0)),
                "start_pos_y": max(0, int(start_pos_y or 0)),
                "offset_x": next_offset_x,
                "offset_y": next_offset_y,
                "sender_id": max(1, int(sender_id or 7)),
            }
            self.log(
                "Referee",
                "Set RobotPathPlanInfo: "
                f"intention={self.robot_path_plan_info['intention']}, "
                f"sender_id={self.robot_path_plan_info['sender_id']}, "
                f"points={min(len(next_offset_x), len(next_offset_y))}",
            )

    def get_robot_path_plan_info(self):
        with self.lock:
            return {
                "intention": int(self.robot_path_plan_info["intention"]),
                "start_pos_x": int(self.robot_path_plan_info["start_pos_x"]),
                "start_pos_y": int(self.robot_path_plan_info["start_pos_y"]),
                "offset_x": list(self.robot_path_plan_info["offset_x"]),
                "offset_y": list(self.robot_path_plan_info["offset_y"]),
                "sender_id": int(self.robot_path_plan_info["sender_id"]),
            }

    def _reset_request_context_locked(self):
        self._request_epoch = uuid4().hex
        self.last_sentry_ctrl_result = {}

    def _reset_seat_samples_locked(self):
        self._sentry_samples = CommanderSamples("sentryStatus", "哨兵姿态", checked_sentry_status_sample)
        self._dart_samples = CommanderSamples("dartStatus", "飞镖状态", checked_dart_status_sample)
        self._tech_core_samples = SeatSamples(
            "techCoreMotionState", "科技核心运动状态", checked_tech_core_motion_state_sample,
            robot_ids=HEAVY_IDS, seat="重装")

    def set_tech_core_motion_state_sample(self, sample, *, expected_robot_id, expected_round,
                                          expected_generation) -> str:
        """Replace the current heavy robot's report. None clears it, {} saves an empty report."""
        with self.lock:
            return self._tech_core_samples.replace(
                sample, self.current_robot_id, self.game_status["current_round"], expected_robot_id=expected_robot_id,
                expected_round=expected_round, expected_generation=expected_generation)

    def submit_tech_core_motion_state_sample(self, snapshot, enqueue):
        with self.lock:
            if type(snapshot) is not dict or snapshot.get("sentryCtrlGeneration") != self._request_epoch:
                raise ValueError("席位或局次已变化，等待下一周期")
            return self._tech_core_samples.submit(
                snapshot, self.current_robot_id, self.game_status["current_round"], enqueue)

    def set_sentry_status_sample(self, sample, *, expected_robot_id, expected_round, expected_generation) -> str:
        with self.lock:
            return self._sentry_samples.replace(
                sample, self.current_robot_id, self.game_status["current_round"], expected_robot_id=expected_robot_id,
                expected_round=expected_round, expected_generation=expected_generation)

    def submit_seat_position(self, snapshot, enqueue) -> None:
        """等待回执期间若切席、换局或坐标被编辑，跳过旧快照。锁内回调只负责入队。"""
        with self.lock:
            owner = self.SEAT_POSITION_OWNERS.get(self.current_robot_id)
            if owner is None or snapshot.get("currentRobotId") != self.current_robot_id:
                return
            if snapshot.get("sentryCtrlGeneration") != self._request_epoch:
                return
            if snapshot.get("gameStatus", {}).get("current_round") != self.game_status["current_round"]:
                return

            ids = snapshot.get("robotIds")
            positions = snapshot.get("positions")
            if ids != self.robot_ids or ids.count(owner) != 1:
                return
            if not isinstance(positions, list) or len(positions) != len(ids) or len(self.positions) != len(ids):
                return
            index = ids.index(owner)
            pose = positions[index]
            if isinstance(pose, dict) and pose == self.positions[index]:
                enqueue(owner, pose)

    def submit_sentry_status_sample(self, snapshot, enqueue):
        with self.lock:
            return self._sentry_samples.submit(snapshot, self.current_robot_id, self.game_status["current_round"], enqueue)

    def set_dart_status_sample(self, sample, *, expected_robot_id, expected_round, expected_generation) -> str:
        with self.lock:
            return self._dart_samples.replace(
                sample, self.current_robot_id, self.game_status["current_round"], expected_robot_id=expected_robot_id,
                expected_round=expected_round, expected_generation=expected_generation)

    def submit_dart_status_sample(self, snapshot, enqueue):
        with self.lock:
            return self._dart_samples.submit(snapshot, self.current_robot_id, self.game_status["current_round"], enqueue)

    def _reset_performance_samples_locked(self):
        self._performance_samples = {}
        self._performance_generation = uuid4().hex

    def set_performance_sample(self, sample, *, expected_robot_id, expected_round, expected_generation) -> str:
        """Replace the selected infantry fixture. None stops it, {} is a valid empty report."""
        fields = None if sample is None else checked_performance_sample(sample)
        with self.lock:
            if type(expected_robot_id) is not int or expected_robot_id not in INFANTRY_IDS:
                raise ValueError("性能同步仅支持步兵编号 3、4、5、103、104、105")
            if (expected_robot_id != self.current_robot_id
                    or type(expected_round) is not int or expected_round != self.game_status["current_round"]
                    or type(expected_generation) is not str or expected_generation != self._performance_generation):
                raise ValueError("席位、局次或性能样本已变更，请核对后重试")
            if fields is None:
                self._performance_samples.pop(expected_robot_id, None)
            else:
                self._performance_samples[expected_robot_id] = fields
            self._performance_generation = uuid4().hex
            return self._performance_generation

    def submit_performance_sample(self, snapshot, enqueue):
        """Recheck the sampled revision at enqueue time. Never wait for network I/O here."""
        with self.lock:
            if (snapshot.get("performanceGeneration") != self._performance_generation
                    or snapshot["currentRobotId"] != self.current_robot_id
                    or snapshot["gameStatus"]["current_round"] != self.game_status["current_round"]
                    or snapshot["performanceSample"] != self._performance_samples.get(self.current_robot_id)):
                raise ValueError("性能同步样本已变更，等待下一周期")
            return enqueue()

    def _check_request_context_locked(self, robot_id, expected_context):
        if robot_id != self.current_robot_id or expected_context != self.request_context():
            raise ValueError("席位或局次已变化，旧请求已丢弃")

    def record_observed_request(self, topic: str, detail: str, *, robot_id, expected_context):
        """§2.2.21、§2.2.29 只在当前选席和局次下记录请求，无法据此识别发送方。"""
        if topic not in ("AssemblyCommand", "DartCommand"):
            raise ValueError("未识别的请求主题")
        with self.lock:
            self._check_request_context_locked(robot_id, expected_context)
            self.log("MQTT", f"{topic} 格式通过，{detail}")

    def record_performance_request(self, fields: dict[str, int], *, robot_id, expected_context):
        """Replace only the legacy inspection table with an already decoded §2.2.23 request."""
        with self.lock:
            self._check_request_context_locked(robot_id, expected_context)
            self.robot_performance_selection_sync = dict(fields)
            self.log("MQTT", f"收到 RobotPerformanceSelectionCommand {fields}")

    def set_robot_performance_selection_sync(
        self, shooter=1, chassis=1, sentry_control=0
    ):
        with self.lock:
            self.robot_performance_selection_sync = {
                "shooter": self._normalize_robot_performance_value(shooter, 4),
                "chassis": self._normalize_robot_performance_value(chassis, 4),
                "sentry_control": self._normalize_robot_performance_value(
                    sentry_control, 1
                ),
            }
            self.log(
                "Referee",
                "Set RobotPerformanceSelectionSync: "
                f"shooter={self.robot_performance_selection_sync['shooter']}, "
                f"chassis={self.robot_performance_selection_sync['chassis']}, "
                f"sentry_control={self.robot_performance_selection_sync['sentry_control']}",
            )

    def get_robot_performance_selection_sync(self):
        with self.lock:
            return dict(self.robot_performance_selection_sync)

    def _sync_basic_robot_locked(self):
        """All console and wire views read the same selected robot values."""
        rid = int(self.current_robot_id)
        index = self.robot_ids.index(rid)
        self.robot_static_status = self.robot_static_by_id[rid]
        self.robot_dynamic_status = self.robot_dynamic_by_id[rid]
        self.robot_static_status.update({
            "robot_id": rid, "robot_type": rid % 100,
            "level": self.global_unit_status["robot_level"][index],
        })
        # Team values still drive the demo when the dynamic sample omits a field.
        for field, shared in (("current_health", "robot_health"), ("last_projectile_fire_rate", "robot_fire_rate")):
            if field in self.robot_dynamic_status:
                self.robot_dynamic_status[field] = self.global_unit_status[shared][index]
        self.robot_dynamic_status.update({
            "current_heat": self.global_unit_status["robot_heat"][index],
            "reserved": 0,
        })

    def select_robot(self, robot_id):
        rid = int(robot_id)
        if rid not in self.robot_ids:
            raise ValueError("当前基础数据支持的机器人编号中不存在此编号")
        with self.lock:
            if self.current_robot_id != rid:
                self._performance_generation = uuid4().hex
                self._sentry_samples.invalidate()
                self._dart_samples.invalidate()
                self._tech_core_samples.invalidate()
                self._reset_request_context_locked()
                self.life_form_generation += 1
                self.pending_outpost_stops.clear()
            if (self.current_robot_id >= 100) != (rid >= 100):
                self.mechanism_form_generation += 1
            self.current_robot_id = rid
            self.robot_module_status = self.robot_module_by_id[rid]
            self._sync_basic_robot_locked()

    @staticmethod
    def _check_basic_uint(value, name, maximum=4294967295):
        try:
            integer = int(value)
        except (TypeError, ValueError, OverflowError) as error:
            raise ValueError(f"{name} 必须是协议范围内的整数") from error
        decimal_string = isinstance(value, str) and value.isascii() and value.isdecimal()
        if (isinstance(value, bool) or (isinstance(value, str) and not decimal_string)
                or (not isinstance(value, str) and integer != value)
                or not 0 <= integer <= maximum):
            raise ValueError(f"{name} 必须是 0～{maximum} 的整数")
        return integer

    @classmethod
    def _check_basic_status_fields(cls, source, uint_fields, float_fields):
        """Validate migrated entry points before touching the shared state."""
        for key in uint_fields:
            if key in source:
                cls._check_basic_uint(source[key], key)
        for key in float_fields:
            if key not in source:
                continue
            try:
                value = float(source[key])
            except (TypeError, ValueError, OverflowError) as error:
                raise ValueError(f"{key} 必须是有限的非负 float32 数值") from error
            if (isinstance(source[key], bool) or not math.isfinite(value)
                    or not 0 <= value <= 3.4028234663852886e38):
                raise ValueError(f"{key} 必须是有限的非负 float32 数值")

    @staticmethod
    def _check_status_float32(value, label):
        """Keep the actual binary32 sample, never turn invalid input into omission or zero."""
        error = f"{label}必须是可用 float32 表示的有限非负数"
        if isinstance(value, str):
            match = re.fullmatch(r"([0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE][+-]?[0-9]+)?", value)
            if not match:
                raise ValueError(error)
            nonzero = any(digit in "123456789" for digit in match[1])
        elif type(value) in (int, float):
            nonzero = value != 0
        else:
            raise ValueError(error)
        try:
            number = float(value)
            rate, = struct.unpack("<f", struct.pack("<f", number))
        except (ValueError, OverflowError, struct.error) as exc:
            raise ValueError(error) from exc
        if not math.isfinite(rate) or rate < 0 or (nonzero and rate == 0):
            raise ValueError(error)
        return rate

    def set_robot_static_status(self, payload=None):
        source = dict(payload or {})
        self._check_basic_status_fields(source, (
            "connection_state", "field_state", "alive_state", "robot_id", "robot_type",
            "performance_system_shooter", "performance_system_chassis", "level",
        ), ())
        with self.lock:
            current_robot_id = int(self.current_robot_id or 1)
            if (source.get("expected_round", self.game_status["current_round"]) != self.game_status["current_round"]
                    or source.get("expected_generation", self.life_form_generation) != self.life_form_generation
                    or source.get("robot_id", current_robot_id) != current_robot_id):
                raise ValueError("局次或机器人已变化，请重新编辑静态状态")
            expected_type = current_robot_id % 100
            if "robot_type" in source and int(source["robot_type"]) != expected_type:
                raise ValueError(f"机器人类型与当前编号不匹配：{current_robot_id} 的类型应为 {expected_type}")
            self._sync_basic_robot_locked()
            normalized = dict(self.robot_static_status)
            source = dict(payload or {})
            normalized["connection_state"] = self._normalize_robot_status_uint(
                source.get("connection_state", normalized["connection_state"]), 1
            )
            normalized["field_state"] = self._normalize_robot_status_uint(
                source.get("field_state", normalized["field_state"]), 0
            )
            normalized["alive_state"] = self._normalize_robot_status_uint(
                source.get("alive_state", normalized["alive_state"]), 1
            )
            normalized["robot_id"] = current_robot_id
            normalized["robot_type"] = expected_type
            normalized["performance_system_shooter"] = self._normalize_robot_status_uint(
                source.get("performance_system_shooter", normalized["performance_system_shooter"]),
                1,
            )
            normalized["performance_system_chassis"] = self._normalize_robot_status_uint(
                source.get("performance_system_chassis", normalized["performance_system_chassis"]),
                1,
            )
            normalized["level"] = self._normalize_robot_status_uint(
                source.get("level", normalized["level"]), 1
            )
            for key, label in (("max_health", "血量上限"), ("max_heat", "热量上限"),
                               ("max_power", "最大功率（W）"), ("max_buffer_energy", "最大缓冲能量（J）"),
                               ("max_chassis_energy", "最大底盘能量")):
                if key not in source:
                    continue
                if source[key] is None:
                    normalized.pop(key, None)
                else:
                    normalized[key] = self._check_basic_uint(source[key], label)
            if "heat_cooldown_rate" in source:
                rate = source["heat_cooldown_rate"]
                if rate is None:
                    normalized.pop("heat_cooldown_rate", None)
                else:
                    normalized["heat_cooldown_rate"] = self._check_status_float32(rate, "每秒冷却")
            if normalized["alive_state"] == 2:
                self.dead_fixture_robots.add(current_robot_id)
            elif normalized["alive_state"] == 1 and current_robot_id in self.dead_fixture_robots:
                self._reset_life_fixtures_locked(current_robot_id)
            self.robot_static_status = normalized
            self.robot_static_by_id[current_robot_id] = normalized
            index = self.robot_ids.index(current_robot_id)
            self.global_unit_status["robot_level"][index] = normalized["level"]
            # Raw MQTT samples may be absent, zero or wider than the legacy HP bar.
            # Editing a limit alone is not a level-up or a change of current HP.
            maximum = normalized.get("max_health")
            if "max_health" in source and maximum is not None and 0 < maximum <= self.LEGACY_MAX_HP:
                self.global_unit_status["robot_max_hp"][index] = maximum
            self.log("Referee", f"Set RobotStaticStatus: {normalized}")
            return dict(self.robot_static_status)

    def get_robot_static_status(self):
        with self.lock:
            self._sync_basic_robot_locked()
            return dict(self.robot_static_status)

    def set_robot_dynamic_status(self, payload=None):
        source = dict(payload or {})
        # Missing keys preserve saved values. Only explicit nulls remove optional fields.
        optional_uint = {"current_health": "当前血量", "current_buffer_energy": "当前缓冲能量（J）",
                         "current_experience": "当前经验值",
                         "experience_for_upgrade": "距下级仍需经验", "total_projectiles_fired": "累计已发弹量",
                         "remaining_ammo": "剩余允许发弹量", "out_of_combat_countdown": "脱战倒计时（秒）"}
        updates = {key: self._check_basic_uint(source[key], label)
                   for key, label in optional_uint.items() if source.get(key) is not None}
        if source.get("last_projectile_fire_rate") is not None:
            updates["last_projectile_fire_rate"] = self._check_status_float32(
                source["last_projectile_fire_rate"], "上一次弹丸射速")
        self._check_basic_status_fields(source, ("reserved",), ("current_heat",))
        if "current_heat" in source:
            updates["current_heat"] = float(source["current_heat"])
        optional_bool = {"is_out_of_combat": "脱战状态", "can_remote_heal": "远程回血许可",
                         "can_remote_ammo": "远程补弹许可"}
        for key, label in optional_bool.items():
            value = source.get(key)
            if value is not None:
                if not isinstance(value, bool):
                    raise ValueError(f"{label}必须是布尔值，或用 null 表示未填")
                updates[key] = value

        with self.lock:
            context = {"expected_round": self.game_status["current_round"],
                       "expected_generation": self.life_form_generation, "robot_id": self.current_robot_id}
            for key, expected in context.items():
                if key in source and (type(source[key]) is not int or source[key] != expected):
                    raise ValueError("局次或机器人已变化，请重新编辑动态状态")
            self._sync_basic_robot_locked()
            normalized = self.robot_dynamic_status
            for key in (*optional_uint, "last_projectile_fire_rate", *optional_bool):
                if key in source and source[key] is None:
                    normalized.pop(key, None)
            normalized.update(updates)
            index = self.robot_ids.index(self.current_robot_id)
            for key, target in (("current_health", "robot_health"), ("current_heat", "robot_heat"),
                                ("last_projectile_fire_rate", "robot_fire_rate")):
                if key in updates:
                    self.global_unit_status[target][index] = updates[key]
            if "current_heat" in updates:
                self.global_unit_status["robot_heat_manual_hold"][index] = True
            self.log("Referee", f"Set RobotDynamicStatus: {normalized}")
            return dict(self.robot_dynamic_status)

    def get_robot_dynamic_status(self):
        with self.lock:
            self._sync_basic_robot_locked()
            return dict(self.robot_dynamic_status)

    @classmethod
    def check_module_value(cls, name: str, value) -> int:
        """§2.2.12 里 42 mm 发射机构是安装许可，只有其他模块允许状态 2。"""
        maximum = 1 if name == "modular_42mm" else 2
        return cls._check_basic_uint(value, name, maximum)

    def set_robot_module_status(self, payload=None):
        source = dict(payload or {})
        unknown = set(source) - set(self.MODULE_STATUS_FIELDS) - {"command", "expected_robot_id"}
        if unknown:
            raise ValueError(f"RobotModuleStatus 未定义字段：{', '.join(sorted(unknown))}")
        normalized = self._create_robot_module_status_state()
        for key in normalized:
            value = source.get(key)
            if value is not None:
                normalized[key] = self.check_module_value(key, value)
        with self.lock:
            if ("expected_robot_id" in source and
                    self._check_basic_uint(source["expected_robot_id"], "expected_robot_id") != self.current_robot_id):
                raise ValueError("当前机器人已切换，请确认模块表单后重新保存")
            self.robot_module_by_id[int(self.current_robot_id)] = normalized
            self.robot_module_status = normalized
            self.log("Referee", f"Set RobotModuleStatus: {normalized}")
            return dict(self.robot_module_status)

    def set_robot_module_publishing(self, enabled):
        if not isinstance(enabled, bool):
            raise ValueError("模块周期发布开关必须是布尔值")
        with self.lock:
            self.robot_module_publishing = enabled

    def get_robot_module_status(self):
        with self.lock:
            return dict(self.robot_module_status)

    def set_sentry_status_sync(self, posture_id=0, is_weakened=False, is_powered=False):
        with self.lock:
            self.sentry_status_sync = {
                "posture_id": self._normalize_sentry_posture_id(posture_id),
                "is_weakened": bool(is_weakened),
                "is_powered": bool(is_powered),
            }
            self.log(
                "Referee",
                "Set SentryStatusSync: "
                f"posture_id={self.sentry_status_sync['posture_id']}, "
                f"is_weakened={self.sentry_status_sync['is_weakened']}, "
                f"is_powered={self.sentry_status_sync['is_powered']}",
            )

    def get_sentry_status_sync(self):
        with self.lock:
            return dict(self.sentry_status_sync)

    def request_context(self):
        # 席位或局次变化就更换代次，改动独立的周期样本不影响本次请求。
        return self._request_epoch, self.current_robot_id, self.game_status["current_round"]

    def submit_sentry_result(self, command_id, result_code, *, robot_id, expected_context, enqueue):
        """本地提交通过后更新一次演示状态，不表示已投递或已授权。"""
        command_id = checked_sentry_ctrl_command_id(command_id)
        if result_code is None:
            raise ValueError("哨兵演示须明确填写结果码")
        payload = encode_sentry_ctrl_result(command_id, result_code)
        with self.lock:
            self._check_request_context_locked(robot_id, expected_context)
            # Nonblocking submission only. Never wait for a receipt on the Paho callback thread.
            enqueue(payload)
            self.last_sentry_ctrl_result = {"command_id": command_id, "result_code": result_code}
            self.log("Referee", f"已提交哨兵演示结果 command_id={command_id} result_code={result_code}")
            if result_code == 0:
                return self._apply_sentry_command_locked(command_id)

    def apply_sentry_command(self, command_id):
        with self.lock:
            return self._apply_sentry_command_locked(checked_sentry_ctrl_command_id(command_id))

    def _apply_sentry_command_locked(self, command_id):
        effect = self._resolve_sentry_command_effect(command_id)
        result_code = 0 if effect["is_valid"] else 1
        posture_id = effect.get("posture_id")
        if posture_id is not None and result_code == 0:
            self.sentry_status_sync = {
                "posture_id": int(posture_id),
                # 协议同步状态仅包含 posture_id/is_weakened/is_powered，强化姿态先映射到同姿态常态。
                "is_weakened": False,
                "is_powered": False,
            }
            self.log(
                "Referee",
                "Apply SentryCtrlCommand: "
                f"command_id={effect['command_id']} name={effect['name']} "
                f"-> posture_id={posture_id}, is_weakened={self.sentry_status_sync['is_weakened']}, "
                f"is_powered={self.sentry_status_sync['is_powered']}",
            )
        else:
            self.log(
                "Referee",
                "Apply SentryCtrlCommand: "
                f"command_id={effect['command_id']} name={effect['name']} "
                f"result_code={result_code}",
            )
        return {
            "command_id": int(effect["command_id"]),
            "command_name": str(effect["name"]),
            "result_code": int(result_code),
            "posture_id": posture_id,
        }


    def set_buff_status(
        self,
        robot_id=0,
        buff_type=1,
        buff_level=1,
        buff_max_time=0,
        buff_left_time=0,
    ):
        with self.lock:
            self.last_buff_status = {
                "robot_id": max(0, int(robot_id or 0)),
                "buff_type": max(0, int(buff_type or 0)),
                "buff_level": int(buff_level or 0),
                "buff_max_time": max(0, int(buff_max_time or 0)),
                "buff_left_time": max(0, int(buff_left_time or 0)),
            }
            self.log(
                "Referee",
                "Set Buff status: "
                f"robot_id={self.last_buff_status['robot_id']}, "
                f"buff_type={self.last_buff_status['buff_type']}, "
                f"buff_level={self.last_buff_status['buff_level']}, "
                f"buff_max_time={self.last_buff_status['buff_max_time']}, "
                f"buff_left_time={self.last_buff_status['buff_left_time']}",
            )

    def get_buff_status(self):
        with self.lock:
            return dict(self.last_buff_status)

    def set_last_event_command(self, event_id=0, param=""):
        with self.lock:
            self.last_event_command = {
                "event_id": max(0, int(event_id or 0)),
                "param": str(param or ""),
            }
            self.log(
                "Referee",
                "Set Event command draft: "
                f"event_id={self.last_event_command['event_id']}, "
                f"param={self.last_event_command['param']!r}",
            )

    def set_custom_byte_block(
        self,
        payload_bytes,
        *,
        encoding="hex",
        hex_data=None,
        text_data=None,
    ):
        normalized = bytes(payload_bytes or b"")
        with self.lock:
            self.custom_byte_block_hex = normalized.hex(" ")
            normalized_encoding = str(encoding or "hex").strip().lower()
            if normalized_encoding not in {"hex", "utf8"}:
                normalized_encoding = "hex"
            self.custom_byte_block_form = {
                "encoding": normalized_encoding,
                "hex_data": str(
                    self.custom_byte_block_hex if hex_data is None else hex_data
                ),
                "text_data": str("" if text_data is None else text_data),
            }
            self.log("Referee", f"Set CustomByteBlock: {len(normalized)} bytes")
        return normalized

    def pause_match(self):
        with self.lock:
            self.game_status["is_paused"] = True
            self.log("Referee", "比赛暂停")

    def resume_match(self):
        with self.lock:
            self.game_status["is_paused"] = False
            self.log("Referee", "比赛恢复")

    def end_match(self):
        with self.lock:
            self.game_status["current_stage"] = 5  # 结算阶段
            self.game_status["stage_countdown_sec"] = 0
            self.game_status["stage_elapsed_sec"] = 0
            self.game_status["is_paused"] = False
            self._sync_rune_clock_locked()
            self.pending_game_result_reason = "裁判手动结束比赛"
            self.pending_game_result_end_reason = 1
            self.log("Referee", "比赛结束，进入结算阶段 (Stage 5)")
            self._enqueue_game_result()

    def set_robot_hp(self, robot_index, hp):
        with self.lock:
            if 0 <= robot_index < len(self.global_unit_status["robot_health"]):
                old_hp = self.global_unit_status["robot_health"][robot_index]
                max_hp_list = self.global_unit_status.get("robot_max_hp", [])
                max_hp = (
                    int(max_hp_list[robot_index])
                    if robot_index < len(max_hp_list)
                    else self._default_robot_max_hp
                )
                next_hp = max(0, min(max_hp, int(hp)))
                self.global_unit_status["robot_health"][robot_index] = next_hp
                self.log("Referee", f"Set Robot {robot_index} HP: {old_hp} -> {hp}")
                # HP 归零只能确定被淘汰方；Event 1 需要两个身份。
                if old_hp > 0 and next_hp <= 0:
                    try:
                        rid = self.robot_ids[robot_index]
                    except Exception:
                        rid = None
                    if rid is not None and not self.respawn_info.get(rid, {}).get("is_pending", False):
                        self._start_respawn(robot_index)

    def adjust_robot_hp(self, robot_index, delta):
        """按增减量调整机器人血量"""
        with self.lock:
            if 0 <= robot_index < len(self.global_unit_status["robot_health"]):
                old_hp = self.global_unit_status["robot_health"][robot_index]
                max_hp_list = self.global_unit_status.get("robot_max_hp", [])
                max_hp = (
                    int(max_hp_list[robot_index])
                    if robot_index < len(max_hp_list)
                    else self._default_robot_max_hp
                )
                next_hp = max(0, min(max_hp, int(old_hp) + int(delta)))
                self.global_unit_status["robot_health"][robot_index] = next_hp
                self.log("Referee", f"Adjust Robot {robot_index} HP: {old_hp} -> {next_hp} (delta={delta})")
                if old_hp > 0 and next_hp <= 0:
                    try:
                        rid = self.robot_ids[robot_index]
                    except Exception:
                        rid = None
                    if rid is not None and not self.respawn_info.get(rid, {}).get("is_pending", False):
                        self._start_respawn(robot_index)

    def apply_base_change(self, team, value=None, *, relative=False, expected_round=None,
                          expected_robot_id=None, send_notice=None):
        """Commit a health edit or submit a notice without changing health."""
        with self.lock:
            current_round = self.game_status["current_round"]
            if expected_round is not None and (type(expected_round) is not int or expected_round != current_round):
                raise ValueError("局次已变化，请重新核对基地")
            if expected_robot_id is not None and (type(expected_robot_id) is not int
                                                   or expected_robot_id != self.current_robot_id):
                raise ValueError("机器人身份已变化，请重新核对基地")
            own = self._current_team_name()
            if team is None and value is None:
                team = own
            if team not in self.TEAM_NAMES:
                raise ValueError("请选择红方或蓝方基地")
            if value is not None and type(value) is not int:
                raise ValueError("基地血量和变化量须为整数")
            key = f"{team}_base_health"
            before = self.global_unit_status[key]
            after = before if value is None else self._clamp_base_hp(before + value if relative else value)
            outcome = "updated"
            if value is None or after < before:
                if team != own:
                    outcome = "other_team"
                elif send_notice is None:
                    if value is None:
                        raise ValueError("MQTT 未启动，无法发送受击通知")
                elif time.monotonic() < self._base_notice_due.get(team, 0):
                    outcome = "cooldown"
                else:
                    # §2.2.7 Event 11. No damage field. Only an accepted publish
                    # starts the cooldown, and cooldown never freezes health.
                    send_notice(current_round)
                    self._base_notice_due[team] = time.monotonic() + 5.0
                    outcome = "published"
            if value is not None:
                self.global_unit_status[key] = after
                if team == "red":
                    self.global_unit_status["base_health"] = after
            self.log("Referee", f"Base {team} HP {before} -> {after}, notice: {outcome}")
            return outcome

    def set_base_hp(self, hp, team="red"):
        self.apply_base_change(self._normalize_team(team), int(hp))

    def adjust_base_hp(self, delta, team="red"):
        self.apply_base_change(self._normalize_team(team), int(delta), relative=True)

    def update_outpost_health(self, team, value, *, relative, expected_round, notify_destroyed):
        with self.lock:
            if team not in self.TEAM_NAMES:
                raise ValueError("请选择红方或蓝方前哨站")
            current_round = self.game_status["current_round"]
            if expected_round is not None and (type(expected_round) is not int or expected_round != current_round):
                raise ValueError("局次已变化，请核对后重新修改前哨站血量")
            key = f"{team}_outpost_health"
            previous = self.global_unit_status[key]
            if relative:
                if type(value) is not int:
                    raise ValueError("前哨站血量增减值须为整数")
                hp = max(0, min(self.OUTPOST_HP_MAX, previous + value))
            else:
                hp = self._check_basic_uint(value, "前哨站血量", self.OUTPOST_HP_MAX)
            destroyed = previous > 0 and hp == 0
            if destroyed:
                param = "11" if team == "red" else "111"
                # Publish before committing the transition so a rejected edit can be retried.
                notify_destroyed(param, current_round)
                self.event_queue.append({"id": 2, "param": param})  # legacy UDP consumer
            status_key = f"{team}_outpost_status"
            if destroyed:
                self.global_unit_status[status_key] = 3
                self.stopped_outposts.add(team)
                self.pending_outpost_stops.pop(team, None)
            elif previous == 0 and hp > 0:
                self.global_unit_status[status_key] = 2 if team in self.stopped_outposts else 1
            self.global_unit_status[key] = hp
            self.global_unit_status[f"{team}_outpost_destroyed"] = hp == 0
            if team == "red":
                self.global_unit_status["outpost_health"] = hp
                self.global_unit_status["outpost_status"] = self.global_unit_status[status_key]
            self.log("Referee", f"Outpost HP ({team}): {previous} -> {hp}")
            return destroyed

    def update_outpost_status(self, team, status, *, expected_round, expected_robot_id, notify_stopped):
        """更新前哨装甲的模拟状态；阵地控制由独立的协议字段表示。"""
        with self.lock:
            if team not in self.TEAM_NAMES:
                raise ValueError("请选择红方或蓝方前哨站")
            if type(expected_round) is not int or expected_round != self.game_status["current_round"]:
                raise ValueError("请核对当前局次后重新设置前哨站")
            if type(expected_robot_id) is not int or expected_robot_id != self.current_robot_id:
                raise ValueError("请核对当前机器人身份后重新设置前哨站")
            status = self._check_basic_uint(status, "前哨站模拟状态", 5)
            key = f"{team}_outpost_status"
            result = "updated"
            if status == 2:
                if team in self.pending_outpost_stops and team != self._current_team_name():
                    notify_stopped(expected_round)
                    del self.pending_outpost_stops[team]
                    return "published"
                if self.global_unit_status[f"{team}_outpost_health"] == 0 or self.global_unit_status[key] >= 3:
                    raise ValueError("前哨站已被摧毁，无法设置停转")
                if team in self.stopped_outposts:
                    return "already_stopped"
                if team != self._current_team_name():
                    notify_stopped(expected_round)
                    result = "published"
                else:
                    result = "own_team"
                self.stopped_outposts.add(team)
            elif status <= 1 and team in self.stopped_outposts:
                raise ValueError("前哨站已停转，当局不能恢复旋转")
            self.global_unit_status[key] = status
            if team == "red":
                self.global_unit_status["outpost_status"] = status
            self.log("Referee", f"Set Outpost Status ({team}): {status} ({result})")
            return result

    def publish_pending_outpost_stop(self, team, ticket, notify_stopped):
        with self.lock:
            # A reset or another submission may have consumed this particular transition.
            if self.pending_outpost_stops.get(team) is not ticket or team == self._current_team_name():
                return False
            notify_stopped(self.game_status["current_round"])
            del self.pending_outpost_stops[team]
            return True

    def set_score(self, team, score):
        with self.lock:
            team_name = self._normalize_team(team)
            key = f"{team_name}_score"
            old_value = self.game_status.get(key, 0)
            new_value = self._clamp(score, self.SCORE_MIN, self.SCORE_MAX)
            self.game_status[key] = new_value
            self.log("Referee", f"Set {team_name.capitalize()} Score: {old_value} -> {new_value}")

    def adjust_score(self, team, delta):
        with self.lock:
            team_name = self._normalize_team(team)
            key = f"{team_name}_score"
            current = self.game_status.get(key, 0)
            next_score = self._clamp(current + int(delta), self.SCORE_MIN, self.SCORE_MAX)
            self.game_status[key] = next_score
            self.log("Referee", f"Adjust {team_name.capitalize()} Score: {current} -> {next_score} (delta={delta})")

    def set_economy(self, team, economy):
        value = int(economy)
        if value != economy or not 0 <= value <= 4294967295:
            raise ValueError("当前经济必须是 uint32 范围内的整数")
        with self.lock:
            team_name = self._normalize_team(team)
            key = f"{team_name}_economy"
            old_value = self.global_logistics_status.get(key, 0)
            # Manual fixtures preserve protocol fields independently. They do not
            # infer spending or rewrite this value from the cumulative counter.
            self.global_logistics_status[key] = value
            self.log("Referee", f"Set {team_name.capitalize()} Economy: {old_value} -> {value}")

    def adjust_economy(self, team, delta):
        with self.lock:
            team_name = self._normalize_team(team)
            key = f"{team_name}_economy"
            current = self.global_logistics_status.get(key, 0)
            self.global_logistics_status[key] = self._clamp(current + int(delta), 0, 4294967295)

    def set_round_config(self, total_rounds=None, current_round=None):
        with self.lock:
            previous_round = int(self.game_status.get("current_round", 1))
            previous_total = int(self.game_status.get("total_rounds", 3))

            next_total = previous_total
            if total_rounds is not None:
                next_total = max(1, min(9, int(total_rounds)))
                self.game_status["total_rounds"] = next_total

            if current_round is None:
                next_round = max(
                    1,
                    min(int(self.game_status.get("current_round", 1)), next_total),
                )
            else:
                next_round = max(1, min(int(current_round), next_total))
            if next_round != previous_round:
                # Base armor is a per-round fixture. Do not carry an old open
                # state into the next round or suppress its first notification.
                for team in self.TEAM_NAMES:
                    self.global_unit_status[f"{team}_base_status"] = 0
                self.global_unit_status["base_status"] = 0
                for team in self.stopped_outposts:
                    if self.global_unit_status[f"{team}_outpost_status"] == 2:
                        self.global_unit_status[f"{team}_outpost_status"] = 1
                self.global_unit_status["outpost_status"] = self.global_unit_status["red_outpost_status"]
                self.stopped_outposts.clear()
                self._base_notice_due.clear()
                self.pending_outpost_stops.clear()
                self._reset_life_fixtures_locked()
                self._clear_mechanism_samples_locked()
                self._reset_rune_states()
                self._reset_request_context_locked()
                self._reset_performance_samples_locked()
                self._reset_seat_samples_locked()
            self.game_status["current_round"] = next_round

            self.log(
                "Referee",
                "Set RoundConfig: "
                f"current_round {previous_round} -> {next_round}, "
                f"total_rounds {previous_total} -> {next_total}",
            )

    def set_match_stage(self, stage, countdown_sec=None):
        with self.lock:
            previous_stage = int(self.game_status.get("current_stage", 0))
            next_stage = max(0, min(5, int(stage)))
            next_countdown = (
                self._stage_default_countdown(next_stage)
                if countdown_sec is None
                else max(0, int(countdown_sec))
            )

            self.game_status["current_stage"] = next_stage
            self.game_status["stage_countdown_sec"] = next_countdown
            self.game_status["is_paused"] = False
            if next_stage == 4:
                self.game_status["stage_elapsed_sec"] = max(0, 420 - next_countdown)
            else:
                self.game_status["stage_elapsed_sec"] = 0
                if next_stage != 5:
                    self.pending_game_result_reason = ""
                    self.pending_game_result_end_reason = 255
                    self._game_result_enqueued = False

            self._sync_rune_clock_locked()
            self.log(
                "Referee",
                f"Set MatchStage: {previous_stage} -> {next_stage}, countdown={next_countdown}",
            )

            if next_stage == 5:
                self.pending_game_result_reason = "裁判切换到结算阶段"
                self.pending_game_result_end_reason = 1
                self._enqueue_game_result()

    def _check_game_status_round_locked(self, expected_round):
        if expected_round is not None and (
            type(expected_round) is not int or expected_round != self.game_status["current_round"]
        ):
            raise ValueError("比赛局次已变化，请核对后重新设置")

    def set_base_game_status(self, payload):
        """Set a reproducible wire fixture without inferring elapsed time."""
        updates = {}
        if "current_stage" in payload:
            updates["current_stage"] = self._check_basic_uint(payload["current_stage"], "比赛阶段", 5)
        for key, label in (("stage_countdown_sec", "阶段剩余秒数"), ("stage_elapsed_sec", "阶段已过秒数")):
            if key not in payload:
                continue
            value = payload[key]
            if type(value) is not int or not self.GAME_SECONDS_MIN <= value <= self.GAME_SECONDS_MAX:
                raise ValueError(f"{label}必须是 {self.GAME_SECONDS_MIN}～{self.GAME_SECONDS_MAX} 的整数")
            updates[key] = value
        if "is_paused" in payload:
            if type(payload["is_paused"]) is not bool:
                raise ValueError("暂停状态必须明确选择暂停或恢复")
            updates["is_paused"] = payload["is_paused"]
        with self.lock:
            if "expected_generation" in payload:
                self._check_scenario_request_locked(payload.get("expected_round"), payload["expected_generation"])
            else:
                self._check_game_status_round_locked(payload.get("expected_round"))
            if any(self.game_status[key] != value for key, value in updates.items()):
                self.game_status.update(updates)
                self._sync_rune_clock_locked()
            self.log("Referee", "Set RM27 base GameStatus fixture")

    def set_basic_robot_values(self, robot_index, payload):
        """Manual protocol fixtures have no legacy death/respawn side effects."""
        if "fire_rate" in payload and (type(robot_index) is not int
                                       or type(payload.get("expected_round")) is not int
                                       or type(payload.get("expected_generation")) is not int):
            raise ValueError("请核对机器人和局次后重新编辑射速")
        index = int(robot_index)
        if not 0 <= index < len(self.robot_ids):
            raise ValueError("机器人索引不存在")
        updates = {}
        if "health" in payload:
            updates["robot_health"] = self._check_basic_uint(payload["health"], "当前血量")
        if "bullets" in payload:
            value = int(payload["bullets"])
            if value != payload["bullets"] or not -2147483648 <= value <= 2147483647:
                raise ValueError("bullets 不在协议整数范围内")
            updates["robot_bullets"] = value
        if "heat" in payload:
            value = float(payload["heat"])
            if not math.isfinite(value) or not 0 <= value <= 3.4028234663852886e38:
                raise ValueError("热量必须是有限、非负的 float 数值")
            updates["robot_heat"] = value
        if "fire_rate" in payload:
            updates["robot_fire_rate"] = self._check_status_float32(payload["fire_rate"], "上一次弹丸射速")
        with self.lock:
            if "fire_rate" in payload:
                self._check_game_status_round_locked(payload["expected_round"])
                if payload["expected_generation"] != self.life_form_generation:
                    raise ValueError("局次或机器人已变化，请重新编辑射速")
            for key, value in updates.items():
                self.global_unit_status[key][index] = value
            if "robot_heat" in updates:
                self.global_unit_status["robot_heat_manual_hold"][index] = True
            self._sync_basic_robot_locked()

    def set_logistics_protocol_state(
        self,
        team="red",
        total_economy_obtained=None,
        total_damage=None,
        tech_level=None,
        encryption_level=None,
    ):
        # The migrated logistics fields have independent wire types. Validate
        # the whole request first so a later bad field cannot partly apply it.
        if total_economy_obtained is not None:
            self._check_basic_uint(total_economy_obtained, "累计总经济", 18446744073709551615)
        for name, value in (("科技等级", tech_level), ("加密等级", encryption_level)):
            if value is not None:
                self._check_basic_uint(value, name)
        with self.lock:
            team_name = self._normalize_team(team)
            updates = []
            if total_economy_obtained is not None:
                key = f"{team_name}_total_economy_obtained"
                value = int(total_economy_obtained)
                if not 0 <= value <= 18446744073709551615:
                    raise ValueError("累计总经济必须是 uint64 范围内的十进制整数")
                self.global_logistics_status[key] = value
                updates.append(f"total_economy_obtained={value}")
            if total_damage is not None:
                logistics_key = f"{team_name}_total_damage"
                unit_key = f"total_damage_{team_name}"
                value = max(0, int(total_damage))
                self.global_logistics_status[logistics_key] = value
                self.global_unit_status[unit_key] = value
                updates.append(f"total_damage={value}")
            if tech_level is not None:
                key = f"{team_name}_tech_level"
                value = max(0, int(tech_level))
                self.global_logistics_status[key] = value
                updates.append(f"tech_level={value}")
            if encryption_level is not None:
                key = f"{team_name}_encryption_level"
                value = max(0, int(encryption_level))
                self.global_logistics_status[key] = value
                updates.append(f"encryption_level={value}")
            if updates:
                self.log(
                    "Referee",
                    f"Set {team_name.upper()} logistics protocol fields: {', '.join(updates)}",
                )

    def set_stage_countdown(self, seconds):
        with self.lock:
            previous = int(self.game_status.get("stage_countdown_sec", 0))
            next_value = max(0, int(seconds))
            self.game_status["stage_countdown_sec"] = next_value

            current_stage = int(self.game_status.get("current_stage", 0))
            if current_stage == 4:
                self.game_status["stage_elapsed_sec"] = max(0, 420 - next_value)

            self._sync_rune_clock_locked()
            self.log("Referee", f"Set Stage Countdown: {previous} -> {next_value}")

    def set_base_protocol_state(self, team, status, shield, *, expected_round, expected_robot_id, notify_opened):
        """Apply the base fixture only after its opponent-open notice is accepted."""
        with self.lock:
            if team not in self.TEAM_NAMES:
                raise ValueError("请选择红方或蓝方基地")
            if type(expected_round) is not int or expected_round != self.game_status["current_round"]:
                raise ValueError("请核对当前局次后重新设置基地护甲")
            if type(expected_robot_id) is not int or expected_robot_id != self.current_robot_id:
                raise ValueError("请核对当前机器人身份后重新设置基地护甲")
            if status is not None and type(status) is not int:
                raise ValueError("基地模拟状态须为 0、1 或 2 的整数")
            if shield is not None and type(shield) is not int:
                raise ValueError("基地护盾模拟值须为整数")
            status_value = None if status is None else self._check_basic_uint(status, "基地模拟状态", 2)
            shield_value = None if shield is None else self._check_basic_uint(shield, "基地护盾模拟值")
            team_name = team
            updates = []
            result = "updated"

            if status_value == 2:
                if self.global_unit_status[f"{team_name}_base_status"] == 2:
                    result = "already_open"
                elif team_name != self._current_team_name():
                    notify_opened(expected_round)
                    result = "published"
                else:
                    result = "own_team"

            if status is not None:
                self.global_unit_status[f"{team_name}_base_status"] = status_value
                if team_name == "red":
                    self.global_unit_status["base_status"] = status_value
                updates.append(f"status={status_value}")

            if shield is not None:
                self.global_unit_status[f"{team_name}_base_shield"] = shield_value
                if team_name == "red":
                    self.global_unit_status["base_shield"] = shield_value
                updates.append(f"shield={shield_value}")

            if updates:
                self.log(
                    "Referee",
                    f"Set {team_name.upper()} base protocol fields: {', '.join(updates)}",
                )
            return result

    def start_air_support(self, team, mode="free", duration_sec=None):
        with self.lock:
            team_name = self._normalize_team(team)
            other_team = "blue" if team_name == "red" else "red"

            status_key = f"{team_name}_status"
            left_key = f"{team_name}_left_time"
            default_key = f"{team_name}_default_time"
            cost_key = f"{team_name}_cost_coins"
            mode_key = f"{team_name}_mode"
            other_status_key = f"{other_team}_status"
            other_mode_key = f"{other_team}_mode"
            mode_name = str(mode or "free").strip().lower()
            if mode_name not in ("free", "paid"):
                mode_name = "free"
            if duration_sec is not None:
                self.air_support[default_key] = max(0, int(duration_sec))
            default_time = max(0, int(self.air_support.get(default_key, 30)))

            if mode_name == "free":
                self.air_support[left_key] = default_time
            else:
                if int(self.air_support.get(status_key, 0)) == 0:
                    self.air_support[left_key] = default_time
                else:
                    self.air_support[left_key] = max(
                        0, int(self.air_support.get(left_key, 0))
                    )

            self.air_support[status_key] = 1
            self.air_support[mode_key] = mode_name
            self.air_support[other_status_key] = 0
            self.air_support[other_mode_key] = "free"
            self.air_support[f"{team_name}_is_being_targeted"] = 0
            self.air_support[f"{team_name}_shooter_status"] = 1
            self.air_support["active_team"] = team_name
            self.air_support["last_command_team"] = team_name

            self.log(
                "Referee",
                f"Air support started: team={team_name}, mode={mode_name}, "
                f"default={default_time}, left={self.air_support[left_key]}, "
                f"cost={self.air_support[cost_key]}",
            )

    def _stop_air_support_locked(self, team=None):
        active_team = str(self.air_support.get("active_team", "")).strip().lower()
        team_name = self._normalize_team(team) if team is not None else active_team
        if team_name not in ("red", "blue"):
            return None

        self.air_support[f"{team_name}_status"] = 0
        self.air_support[f"{team_name}_mode"] = "free"
        if active_team == team_name:
            self.air_support["active_team"] = ""
        self.air_support["last_command_team"] = team_name
        return team_name

    def stop_air_support(self, team=None):
        with self.lock:
            team_name = self._stop_air_support_locked(team)
            if team_name is None:
                return

            self.log("Referee", f"Air support stopped: team={team_name}")

    def set_air_support_duration(self, team="red", duration_sec=30):
        with self.lock:
            team_name = self._normalize_team(team)
            duration_value = max(0, int(duration_sec))
            self.air_support[f"{team_name}_default_time"] = duration_value
            self.air_support[f"{team_name}_left_time"] = duration_value
            self.air_support["last_command_team"] = team_name
            self.log(
                "Referee",
                f"Set air support default duration: team={team_name}, duration={duration_value}",
            )

    def set_air_support_status_sync(
        self,
        team="red",
        airsupport_status=None,
        left_time=None,
        cost_coins=None,
        is_being_targeted=None,
        shooter_status=None,
    ):
        with self.lock:
            team_name = self._normalize_team(team)
            other_team = "blue" if team_name == "red" else "red"

            status_key = f"{team_name}_status"
            left_key = f"{team_name}_left_time"
            cost_key = f"{team_name}_cost_coins"
            targeted_key = f"{team_name}_is_being_targeted"
            shooter_key = f"{team_name}_shooter_status"
            other_status_key = f"{other_team}_status"

            current_status = int(self.air_support.get(status_key, 0))
            current_left_time = int(self.air_support.get(left_key, 0))
            current_cost_coins = int(self.air_support.get(cost_key, 0))
            current_targeted = int(self.air_support.get(targeted_key, 0))
            current_shooter_status = int(self.air_support.get(shooter_key, 1))

            status_value = self._normalize_robot_status_uint(
                airsupport_status,
                default=current_status,
                minimum=0,
                maximum=2,
            )
            left_time_value = self._normalize_robot_status_uint(
                left_time,
                default=current_left_time,
                minimum=0,
                maximum=999,
            )
            cost_coins_value = self._normalize_robot_status_uint(
                cost_coins,
                default=current_cost_coins,
                minimum=0,
                maximum=9999,
            )
            targeted_value = self._normalize_robot_status_uint(
                is_being_targeted,
                default=current_targeted,
                minimum=0,
                maximum=1,
            )
            shooter_status_value = self._normalize_robot_status_uint(
                shooter_status,
                default=current_shooter_status,
                minimum=0,
                maximum=2,
            )

            self.air_support[status_key] = status_value
            self.air_support[left_key] = left_time_value
            self.air_support[cost_key] = cost_coins_value
            self.air_support[targeted_key] = targeted_value
            self.air_support[shooter_key] = shooter_status_value
            self.air_support["last_command_team"] = team_name

            if status_value > 0:
                self.air_support["active_team"] = team_name
                self.air_support[other_status_key] = 0
            elif str(self.air_support.get("active_team", "")).strip().lower() == team_name:
                self.air_support["active_team"] = ""

            self.log(
                "Referee",
                "Set AirSupportStatusSync: "
                f"team={team_name}, status={status_value}, left_time={left_time_value}, "
                f"cost_coins={cost_coins_value}, is_being_targeted={targeted_value}, "
                f"shooter_status={shooter_status_value}",
            )

    def reset_air_support_cost(self, team="red"):
        with self.lock:
            team_name = self._normalize_team(team)
            self.air_support[f"{team_name}_cost_coins"] = 0
            self.air_support["last_command_team"] = team_name
            self.log("Referee", f"Reset air support cost: team={team_name}")

    def get_air_support_status(self):
        with self.lock:
            return dict(self.air_support)

    def counter_air_support(self, team):
        with self.lock:
            team_name = self._normalize_team(team)
            if team_name not in ("red", "blue"):
                return False
            current_shooter_status = int(
                self.air_support.get(f"{team_name}_shooter_status", 1)
            )
            if current_shooter_status == 2:
                self.air_support[f"{team_name}_shooter_status"] = 1
                self.air_support[f"{team_name}_is_being_targeted"] = 0
                self.air_support["last_command_team"] = team_name
                self.log(
                    "Referee",
                    f"Air support restored: team={team_name}, shooter_status=1, is_being_targeted=0",
                )
                return False
            self._stop_air_support_locked(team_name)
            self.air_support[f"{team_name}_shooter_status"] = 2
            self.air_support[f"{team_name}_is_being_targeted"] = 1
            self.air_support["last_command_team"] = team_name
            self.log(
                "Referee",
                f"Air support countered: team={team_name}, shooter_status=2, is_being_targeted=1",
            )
            return True

    def rune_request_context(self, team):
        """等待前读取，写入时在锁内复核本次机关操作是否仍有效。"""
        return self._rune_generation, self._rune_edits[team]

    def _record_rune_action_locked(self, team):
        # Metric edits belong to the same attempt. Starts, resets and results do not.
        self._rune_edits[team] += 1
        self._rune_actions[team] = self._rune_edits[team]

    def submit_rune_sample(self, snapshot, enqueue):
        """A delayed tick may use its sampled metrics, but never cross a round or scenario."""
        with self.lock:
            scene = snapshot.get("runeScenario")
            if (snapshot["currentRobotId"] != self.current_robot_id
                    or snapshot["gameStatus"]["current_round"] != self.game_status["current_round"]
                    or not isinstance(scene, dict) or scene.get("generation") != self._rune_generation):
                return False
            team = self._current_team_name()
            if snapshot.get("_runeAction") != self._rune_actions[team]:
                return False
            if self._rune_scenario is not None:
                readings = snapshot.get("refereeInfoByTeam")
                reading = readings.get(team) if isinstance(readings, dict) else None
                # Time may have crossed a timeout or stage boundary while waiting for PUBACK.
                if (not isinstance(reading, dict) or scene.get("rune_type") != self._rune_scenario.rune_type
                        or reading.get("rune_status") != self._rune_scenario.status(team)):
                    return False
            return enqueue()

    def _clear_rune_scenario_locked(self):
        self._rune_scenario = None
        self._scenario_team = "red"
        self._rune_generation = uuid4().hex

    def _sync_rune_clock_locked(self):
        if self._rune_scenario is None:
            return
        status = self.game_status
        if status["current_stage"] != 4 or self._match_simulation_clock_active:
            self._clear_rune_scenario_locked()
            return
        elapsed = status["stage_elapsed_sec"]
        if type(elapsed) is not int or not 0 <= elapsed < 2**31:
            # Signed GameStatus fixtures may carry a negative elapsed time.
            self._rune_scenario = RuneScenario()
            return
        self._rune_scenario.advance(status["current_round"], elapsed)

    def _check_scenario_request_locked(self, expected_round, expected_generation):
        if (type(expected_round) is not int or expected_round != self.game_status["current_round"]
                or not isinstance(expected_generation, str) or expected_generation != self._rune_generation):
            raise ValueError("局次或机关场景已变化，请核对后重试")

    def begin_rune_scenario(self, *, expected_round, expected_generation):
        """Enter a fresh simulated battle. Keep manual readings separate."""
        with self.lock:
            self._check_scenario_request_locked(expected_round, expected_generation)
            if self._match_simulation_clock_active:
                raise ValueError("请先停止一键赛事演示")
            if self._rune_scenario is not None or self.game_status["current_stage"] not in (0, 1, 2, 3):
                raise ValueError("仅可在赛前开启机关场景")
            if self.pending_rune_results:
                raise ValueError("请先处理待补发的机关通知")
            self._skip_to_battle_locked()
            self._rune_scenario = RuneScenario.from_start(expected_round)
            self._rune_generation = uuid4().hex

    def start_scenario_rune(self, rune_type, team, *, expected_round, expected_generation):
        with self.lock:
            self._check_scenario_request_locked(expected_round, expected_generation)
            scene = self._rune_scenario
            if scene is None:
                raise ValueError("请先开启机关场景")
            if not scene.start(team, rune_type, expected_round):
                if scene.status(team) is None:
                    raise ValueError("机关状态未知，请退出后从新开局重新验证")
                if rune_type != scene.rune_type:
                    raise ValueError("机关时段已变化，请重新选择")
                if scene.status(team) != 1:
                    raise ValueError("该方机关正在激活或已激活")
                raise ValueError("该方本阶段的机关机会已耗尽")
            self._scenario_team = team

    def end_rune_scenario(self, *, expected_round, expected_generation):
        with self.lock:
            self._check_scenario_request_locked(expected_round, expected_generation)
            if self._rune_scenario is None:
                raise ValueError("机关场景尚未开启")
            self._clear_rune_scenario_locked()

    def _rune_scenario_snapshot_locked(self):
        scene = self._rune_scenario
        return {
            "active": scene is not None,
            "generation": self._rune_generation,
            "rune_type": scene.rune_type if scene else None,
            "remaining": {team: scene.remaining(team) if scene else None for team in self.TEAM_NAMES},
        }

    def _rune_reading_locked(self, team):
        scene = self._rune_scenario
        if scene is None:
            return dict(self.referee_info_by_team.get(team, self._create_rune_state()))
        reading = self._create_rune_state()
        reading["rune_status"] = scene.status(team)
        if reading["rune_status"] is None:
            reading.update(activated_arms=None, average_rings=None)
        elif reading["rune_status"] == 2:
            reading["last_rune_activation"] = self._rune_type_label(scene.rune_type)
        return reading

    def _check_manual_rune_locked(self, expected_round, expected_generation):
        if self._rune_scenario is not None:
            raise ValueError("请先退出隔离机关场景，再编辑手动样本")
        if expected_generation is not None and expected_generation != self._rune_generation:
            raise ValueError("机关场景已变化，请重新核对手动样本")
        if expected_round is not None and (type(expected_round) is not int
                                          or self.game_status["current_round"] != expected_round):
            raise ValueError("局次已变化，请重新填写机关数据")

    def activate_rune(self, rune_type=None, team="red", *, expected_round=None, expected_generation=None,
                      expected_request=None):
        with self.lock:
            self._check_manual_rune_locked(expected_round, expected_generation)
            team_name = self._normalize_team(team)
            if expected_request is not None and expected_request != self.rune_request_context(team_name):
                raise ValueError("局次、场景或本方样本已变化，忽略旧机关请求")
            # A new start (including the legacy MQTT sample) is not an explicit reset.
            if team_name in self.pending_rune_results:
                raise ValueError("请先按原值补发机关激活通知，或明确重置该方机关")
            rune_status = self.referee_info_by_team.setdefault(
                team_name, self._create_rune_state()
            )
            normalized_rune_type = self._normalize_rune_type(rune_type)
            rune_label = self._rune_type_label(normalized_rune_type)
            previous_status = int(rune_status.get("rune_status", 1))
            rune_status["rune_status"] = 2
            rune_status.pop("average_rings_text", None)
            rune_status["activated_arms"] = 0
            rune_status["average_rings"] = 0
            rune_status["last_rune_activation"] = rune_label
            self._record_rune_action_locked(team_name)
            self.log(
                "Referee",
                f"{team_name.upper()} rune activation requested: type={rune_label}, status {previous_status} -> 2",
            )
            self.active_rune_team = team_name
            self.referee_info = dict(rune_status)

    def _check_pending_rune_result(self, team_name, result):
        pending = self.pending_rune_results.get(team_name)
        if pending is not None and pending != result:
            raise ValueError(f"本次结果 {pending} 已提交，请按原值补发机关通知")
        return pending

    def set_rune_metrics(self, activated_arms, average_rings, team, *, expected_round=None, expected_generation=None):
        with self.lock:
            self._check_manual_rune_locked(expected_round, expected_generation)
            team_name = self._normalize_team(team)
            rune_status = self.referee_info_by_team[team_name]
            if rune_status["rune_status"] != 2 or rune_status["last_rune_activation"] != self._rune_type_label(2):
                raise ValueError("请先开始激活大能量机关")
            arms, rings = rune_metrics(activated_arms, average_rings, completed=False)
            self._check_pending_rune_result(team_name, f"{arms},{average_rings}")
            rune_status["activated_arms"] = arms
            rune_status["average_rings"] = rings
            rune_status["average_rings_text"] = str(average_rings)
            self._rune_edits[team_name] += 1
            self.log(
                "Referee",
                f"{team_name.upper()} rune metrics updated: "
                f"activated_arms={rune_status['activated_arms']}, "
                f"average_rings={rune_status['average_rings']}",
            )
            self.active_rune_team = team_name
            self.referee_info = dict(rune_status)

    def finish_activate_rune(self, rune_type, team, *, expected_round=None, expected_generation=None,
                             arms=None, rings=None, publish=None):
        with self.lock:
            self._check_manual_rune_locked(expected_round, expected_generation)
            team_name = self._normalize_team(team)
            rune_status = self.referee_info_by_team[team_name]
            raw_type = str(rune_type).strip().lower()
            param = {"small": "1", "large": "2", "big": "2"}.get(raw_type, raw_type)
            if param not in ("1", "2"):
                raise ValueError("请指定小能量机关或大能量机关")
            rune_label = self._rune_type_label(param)
            previous_status = int(rune_status.get("rune_status", 1))
            if previous_status == 3:
                raise ValueError("机关已处于已激活状态")
            if previous_status == 2 and rune_status["last_rune_activation"] != rune_label:
                raise ValueError("选择的机关与正在激活的机关不一致")
            if param == "2":
                if previous_status != 2:
                    raise ValueError("请先开始激活大能量机关")
                arm_count, average = rune_metrics(arms, rings, completed=True)
                result = f"{arm_count},{rings}"
                pending = self._check_pending_rune_result(team_name, result)
                if publish and pending is None:
                    try:
                        publish(3, result)
                    except ValueError as exc:
                        raise ValueError(f"成绩未提交（事件 3），激活通知未发送（事件 4），可修改成绩后重试：{exc}") from exc
                    # If only the second publication fails, a deliberate retry sends just Event 4.
                    self.pending_rune_results[team_name] = result
                    self._record_rune_action_locked(team_name)
                    rune_status.update(activated_arms=arm_count, average_rings=average,
                                       average_rings_text=str(rings))
                    if self.active_rune_team == team_name:
                        self.referee_info = dict(rune_status)
            if publish:
                try:
                    publish(4, param)
                except ValueError as exc:
                    if team_name in self.pending_rune_results:
                        result = self.pending_rune_results[team_name]
                        raise ValueError(f"事件 3 已提交，事件 4 未提交，请按原值重试（{result}）：{exc}") from exc
                    raise
            self.pending_rune_results.pop(team_name, None)
            rune_status["rune_status"] = 3
            rune_status.pop("average_rings_text", None)
            rune_status["activated_arms"] = 0
            rune_status["average_rings"] = 0
            rune_status["last_rune_activation"] = f"{rune_label}_finished"
            self._record_rune_action_locked(team_name)
            self.log(
                "Referee",
                f"{team_name.upper()} rune activation finished: type={rune_label}, status {previous_status} -> 3",
            )
            self.active_rune_team = team_name
            self.referee_info = dict(rune_status)

    def reset_activate_rune(self, rune_type=None, team="red", *, expected_round=None, expected_generation=None):
        with self.lock:
            self._check_manual_rune_locked(expected_round, expected_generation)
            team_name = self._normalize_team(team)
            rune_status = self.referee_info_by_team.setdefault(
                team_name, self._create_rune_state()
            )
            normalized_rune_type = self._normalize_rune_type(rune_type)
            rune_label = self._rune_type_label(normalized_rune_type)
            previous_status = int(rune_status.get("rune_status", 1))
            self.pending_rune_results.pop(team_name, None)
            rune_status["rune_status"] = 1
            rune_status.pop("average_rings_text", None)
            rune_status["activated_arms"] = 0
            rune_status["average_rings"] = 0
            rune_status["last_rune_activation"] = f"{rune_label}_reset"
            self._record_rune_action_locked(team_name)
            self.log(
                "Referee",
                f"{team_name.upper()} rune activation reset: type={rune_label}, status {previous_status} -> 1",
            )
            self.active_rune_team = team_name
            self.referee_info = dict(rune_status)

    def get_rune_status(self, team=None):
        with self.lock:
            selected = self._scenario_team if self._rune_scenario else self.active_rune_team
            return self._rune_reading_locked(self._normalize_team(team or selected))

    def get_events(self):
        with self.lock:
            events = list(self.event_queue)
            self.event_queue.clear()
            return events

    def get_warning_events(self):
        with self.lock:
            warnings = list(self.warning_queue)
            self.warning_queue.clear()
            return warnings

    def get_game_result_events(self):
        with self.lock:
            results = list(self.game_result_queue)
            self.game_result_queue.clear()
            return results

    def set_robot_detail(self, robot_index, level, heat, power, fire_rate=_NOT_PROVIDED, bullets=0, hold_heat=False):
        with self.lock:
            if 0 <= robot_index < len(self.global_unit_status["robot_health"]):
                rates = self.global_unit_status["robot_fire_rate"]
                fire_rate = (rates[robot_index] if fire_rate is _NOT_PROVIDED
                             else self._check_status_float32(fire_rate, "上一次弹丸射速"))
                power = int(power)
                bullets = self._clamp(int(bullets), -2147483648, 2147483647)
                self.global_unit_status["robot_level"][robot_index] = int(level)
                self.global_unit_status["robot_heat"][robot_index] = self._normalize_robot_status_float(heat, 0.0, 0.0)
                if robot_index < len(self.global_unit_status["robot_heat_manual_hold"]):
                    self.global_unit_status["robot_heat_manual_hold"][robot_index] = bool(hold_heat)
                self.global_unit_status["robot_power"][robot_index] = power
                rates[robot_index] = fire_rate
                # This global cumulative value is int32; Dynamic.remaining_ammo
                # is a separate uint32 field and is not silently coerced.
                self.global_unit_status["robot_bullets"][robot_index] = bullets
                self.log(
                    "Referee",
                    f"Set Robot {robot_index} Detail: Lvl{level} Heat{heat} HoldHeat{bool(hold_heat)} Pwr{power} FireRate{fire_rate} Bullets{bullets}"
                )
                current_robot_id = int(self.current_robot_id or 1)
                if robot_index < len(self.robot_ids):
                    target_robot_id = int(self.robot_ids[robot_index] or 0)
                    if target_robot_id == current_robot_id:
                        self.robot_static_status["level"] = max(0, int(level))
                        self.log(
                            "Referee",
                            "Sync RobotStaticStatus level from robot detail: "
                            f"robot_id={target_robot_id}, level={self.robot_static_status['level']}"
                        )

    def set_tech_core_motion_state(
        self,
        maximum_difficulty_level=None,
        basic_state=None,
        status=None,
        putin_state=None,
        move_state=None,
        rotate_state=None,
        enemy_core_status=None,
        remain_time_all=None,
        remain_time_step=None,
    ):
        with self.lock:
            if maximum_difficulty_level is not None:
                self.tech_core_motion_state["maximum_difficulty_level"] = max(
                    0, int(maximum_difficulty_level)
                )
            next_basic_state = basic_state if basic_state is not None else status
            if next_basic_state is not None:
                value = max(0, int(next_basic_state))
                self.tech_core_motion_state["basic_state"] = value
                self.tech_core_motion_state["status"] = value
            if putin_state is not None:
                self.tech_core_motion_state["putin_state"] = max(0, int(putin_state))
            if move_state is not None:
                self.tech_core_motion_state["move_state"] = max(0, int(move_state))
            if rotate_state is not None:
                self.tech_core_motion_state["rotate_state"] = max(0, int(rotate_state))
            if enemy_core_status is not None:
                self.tech_core_motion_state["enemy_core_status"] = max(
                    0, int(enemy_core_status)
                )
            if remain_time_all is not None:
                self.tech_core_motion_state["remain_time_all"] = max(
                    0, int(remain_time_all)
                )
            if remain_time_step is not None:
                self.tech_core_motion_state["remain_time_step"] = max(
                    0, int(remain_time_step)
                )

            self.log(
                "Referee",
                "Set TechCoreMotionStateSync: "
                f"max={self.tech_core_motion_state['maximum_difficulty_level']} "
                f"basic={self.tech_core_motion_state['basic_state']} "
                f"putin={self.tech_core_motion_state['putin_state']} "
                f"move={self.tech_core_motion_state['move_state']} "
                f"rotate={self.tech_core_motion_state['rotate_state']} "
                f"enemy={self.tech_core_motion_state['enemy_core_status']} "
                f"remain_all={self.tech_core_motion_state['remain_time_all']} "
                f"remain_step={self.tech_core_motion_state['remain_time_step']}",
            )

    def log_event_publish(self, event_id, param=""):
        self.log(
            "Referee",
            f"Publish Event: event_id={int(event_id)}, param={str(param)}",
        )

    def log_buff_publish(
        self,
        robot_id,
        buff_type,
        buff_level=1,
        buff_max_time=0,
        buff_left_time=0,
    ):
        self.log(
            "Referee",
            "Publish Buff: "
            f"robot_id={int(robot_id)}, "
            f"buff_type={int(buff_type)}, "
            f"buff_level={int(buff_level)}, "
            f"buff_max_time={int(buff_max_time)}, "
            f"buff_left_time={int(buff_left_time)}",
        )

    def get_deploy_mode_status(self, team=None):
        with self.lock:
            team_name = self._normalize_team(team or self._current_team_name())
            return int(self.deploy_mode_status_by_team.get(team_name, 0))

    def set_deploy_mode_status(self, status, team=None):
        with self.lock:
            normalized_status = 1 if int(status) == 1 else 0
            team_name = self._normalize_team(team or self._current_team_name())
            self.deploy_mode_status_by_team[team_name] = normalized_status
            self.deploy_mode_status = int(
                self.deploy_mode_status_by_team.get(self._current_team_name(), 0)
            )
            self.log(
                "Referee",
                f"Set DeployModeStatusSync: team={team_name}, status={normalized_status}",
            )

    def log_deploy_mode_publish(self, status, source="Referee", team=None):
        team_name = self._normalize_team(team or self._current_team_name())
        self.log(
            source,
            f"Publish DeployModeStatusSync: team={team_name}, status={1 if int(status) == 1 else 0}",
        )

    def get_positions(self):
        with self.lock:
            return [dict(position) for position in self.positions]

    def set_match_simulation_status(self, status):
        """将赛事演示引擎状态写入常规状态快照。"""
        with self.lock:
            normalized = dict(status or {})
            normalized["features"] = dict(normalized.get("features", {}))
            normalized["recent_events"] = [
                dict(event) for event in normalized.get("recent_events", [])
            ]
            self.match_simulation_status = normalized
            engine_state = str(normalized.get("status", normalized.get("state", "idle")))
            self._match_simulation_clock_active = engine_state in ("running", "paused")
            if engine_state == "paused":
                self.game_status["is_paused"] = True
            elif engine_state == "running" or (
                self._rune_scenario is None and engine_state in ("completed", "stopped", "idle")
            ):
                self.game_status["is_paused"] = False
            self._sync_rune_clock_locked()

    def reset_match_simulation(self):
        """开始新一轮可重复演示前重置可变比赛数据。"""
        with self.lock:
            self._reset_game_state()
            self.game_status["current_stage"] = 0
            self.game_status["stage_countdown_sec"] = self._stage_default_countdown(0)
            self.game_status["stage_elapsed_sec"] = 0
            self.game_status["is_paused"] = False
            self.positions = [dict(position) for position in self._initial_positions]
            self._match_simulation_clock_active = False

    def demo_robot_health(self, indices):
        with self.lock:
            units = self.global_unit_status
            return ([units["robot_health"][i] for i in indices],
                    [units["robot_max_hp"][i] for i in indices])

    def apply_match_simulation_frame(
        self,
        *,
        robot_indices,
        positions,
        robot_health,
        current_stage,
        stage_countdown_sec,
        stage_elapsed_sec,
        events,
        events_enabled,
        structure_health=None,
        simulation_status=None,
    ):
        """原子应用演示帧，返回局次与本帧实际触发的 RM27 通知。"""
        with self.lock:
            if self._rune_scenario is not None:
                raise ValueError("请先退出隔离机关场景，再应用赛事演示帧")
            if positions is not None:
                if len(positions) != len(robot_indices):
                    raise ValueError("simulation position count does not match robot count")
                for index, position in zip(robot_indices, positions):
                    self.positions[index] = {
                        "x": max(0.0, min(28.0, float(position.get("x", 0.0)))),
                        "y": max(0.0, min(15.0, float(position.get("y", 0.0)))),
                        "angle": float(position.get("angle", 0.0)) % 360.0,
                    }

            if robot_health is not None:
                current_health = self.global_unit_status.get("robot_health", [])
                if len(robot_health) != len(robot_indices):
                    raise ValueError("simulation HP count does not match robot count")
                maximum_health = self.global_unit_status.get("robot_max_hp", [])
                for index, value in zip(robot_indices, robot_health):
                    maximum = (
                        int(maximum_health[index])
                        if index < len(maximum_health)
                        else self._default_robot_max_hp
                    )
                    hp = max(0, min(maximum, int(value)))
                    current_health[index] = hp

            notifications = []
            stopped_before_frame = self.stopped_outposts.copy()
            pending_stop = None
            destroyed_outposts = []
            structure = dict(structure_health or {})
            if structure:
                red_outpost = max(0, int(structure.get("red_outpost_health", self.OUTPOST_HP_MAX)))
                blue_outpost = max(0, int(structure.get("blue_outpost_health", self.OUTPOST_HP_MAX)))
                red_base = self._clamp_base_hp(structure.get("red_base_health", self.BASE_HP_MAX))
                blue_base = self._clamp_base_hp(structure.get("blue_base_health", self.BASE_HP_MAX))
                red_outpost_status = max(
                    0,
                    int(
                        structure.get(
                            "red_outpost_status",
                            3 if red_outpost <= 0 else 1,
                        )
                    ),
                )
                blue_outpost_status = max(
                    0,
                    int(
                        structure.get(
                            "blue_outpost_status",
                            3 if blue_outpost <= 0 else 1,
                        )
                    ),
                )
                for team, hp in (("red", red_outpost), ("blue", blue_outpost)):
                    if self.global_unit_status[f"{team}_outpost_health"] > 0 and hp == 0:
                        destroyed_outposts.append(team)
                if red_outpost <= 0:
                    red_outpost_status = 3
                elif red_outpost_status == 2 or "red" in self.stopped_outposts:
                    red_outpost_status = 2
                    self.stopped_outposts.add("red")
                if blue_outpost <= 0:
                    blue_outpost_status = 3
                elif blue_outpost_status == 2 or "blue" in self.stopped_outposts:
                    blue_outpost_status = 2
                    self.stopped_outposts.add("blue")
                self.global_unit_status.update(
                    {
                        "red_outpost_health": red_outpost,
                        "blue_outpost_health": blue_outpost,
                        "red_outpost_destroyed": red_outpost <= 0,
                        "blue_outpost_destroyed": blue_outpost <= 0,
                        "red_outpost_status": red_outpost_status,
                        "blue_outpost_status": blue_outpost_status,
                        "red_base_health": red_base,
                        "blue_base_health": blue_base,
                        # 保留旧字段别名，兼容现有红方视角的 UDP 链路。
                        "outpost_health": red_outpost,
                        "outpost_status": red_outpost_status,
                        "base_health": red_base,
                    }
                )

            previous_stage = int(self.game_status.get("current_stage", 0))
            next_stage = max(0, min(5, int(current_stage)))
            self.game_status["current_stage"] = next_stage
            self.game_status["stage_countdown_sec"] = max(0, int(stage_countdown_sec))
            self.game_status["stage_elapsed_sec"] = max(0, int(stage_elapsed_sec))

            for event in events or []:
                event_team_value = str(event.get("team", "")).strip()
                if event.get("key") == "air_support":
                    # 旧演示只更新本地空中支援状态。RM27 的 7、8 号事件专用于基地。
                    team = self._normalize_team(event_team_value) if event_team_value else self._current_team_name()
                    self.air_support[f"{team}_status"] = 1
                    self.air_support[f"{team}_left_time"] = 30
                    self.air_support["active_team"] = team
                    continue
                target_team_value = str(event.get("target_team", "")).strip()
                queued_event = {
                    "id": max(
                        0,
                        int(event.get("event_id", event.get("id", 0))),
                    ),
                    "param": str(event.get("param", "")),
                    "type": "match_simulation",
                    "key": str(event.get("key", "")),
                    "team": (
                        self._normalize_team(event_team_value)
                        if event_team_value
                        else ""
                    ),
                    "target_team": (
                        self._normalize_team(target_team_value)
                        if target_team_value
                        else ""
                    ),
                }
                if queued_event["id"] == 1 or queued_event["key"] == "rune_activated":
                    notifications.append((queued_event["id"], queued_event["param"]))
                event_key = queued_event["key"]
                if event_key != "outpost_stopped":
                    self.event_queue.append(queued_event)
                event_team = queued_event["team"] or self._current_team_name()
                target_team = queued_event["target_team"] or event_team
                if event_key == "rune_activated":
                    self.active_rune_team = event_team
                    rune_state = self.referee_info_by_team[event_team]
                    self.pending_rune_results.pop(event_team, None)
                    rune_state.pop("average_rings_text", None)
                    rune_state["activated_arms"] = 0
                    rune_state["average_rings"] = 0
                    rune_state["rune_status"] = 3
                    rune_state["last_rune_activation"] = f"{self._rune_type_label(queued_event['param'])}_finished"
                    self._record_rune_action_locked(event_team)
                    self.referee_info = dict(rune_state)
                elif event_key == "dart_hit":
                    self.active_dart_team = event_team
                    self.dart_status_by_team[event_team]["target_id"] = 1
                    self.dart_status_by_team[event_team]["open"] = 0
                    self.dart_status = dict(self.dart_status_by_team[event_team])
                elif event_key == "outpost_stopped":
                    target_health = int(
                        self.global_unit_status.get(
                            f"{target_team}_outpost_health",
                            0,
                        )
                    )
                    if target_health > 0 and self.global_unit_status[f"{target_team}_outpost_status"] < 3:
                        self.stopped_outposts.add(target_team)
                        self.global_unit_status[f"{target_team}_outpost_status"] = 2
                        if target_team == "red":
                            self.global_unit_status["outpost_status"] = 2

            if events_enabled:
                for team in self.stopped_outposts - stopped_before_frame:
                    if team != self._current_team_name():
                        # Unique to this transition even if a demo resets to the same round number.
                        ticket = object()
                        self.pending_outpost_stops[team] = ticket
                        pending_stop = (team, ticket)
                        self.event_queue.append({"id": 12, "param": "", "type": "match_simulation",
                                                 "key": "outpost_stopped", "team": team, "target_team": team})
                # A manual restore between frames can produce another positive-to-zero transition.
                for team in destroyed_outposts:
                    param = "11" if team == "red" else "111"
                    notifications.append((2, param))
                    self.event_queue.append({"id": 2, "param": param, "type": "match_simulation",
                                             "key": "outpost_destroyed", "team": team, "target_team": team})
            self.stopped_outposts.update(destroyed_outposts)
            for team in destroyed_outposts:
                self.pending_outpost_stops.pop(team, None)

            if simulation_status is not None:
                normalized_status = dict(simulation_status)
                normalized_status["features"] = dict(
                    normalized_status.get("features", {})
                )
                normalized_status["recent_events"] = [
                    dict(event)
                    for event in normalized_status.get("recent_events", [])
                ]
                self.match_simulation_status = normalized_status
                engine_state = str(
                    normalized_status.get("status", normalized_status.get("state", "idle"))
                )
                self._match_simulation_clock_active = engine_state in (
                    "running",
                    "paused",
                )
                self.game_status["is_paused"] = engine_state == "paused"

            if next_stage == 5 and previous_stage != 5:
                self.pending_game_result_reason = "一键赛事演示完成"
                self.pending_game_result_end_reason = 1
                self._enqueue_game_result()
            return self.game_status["current_round"], notifications, pending_stop

    def set_robot_position(self, robot_index, x, y, angle=None):
        with self.lock:
            if 0 <= robot_index < len(self.positions):
                self.positions[robot_index]["x"] = x
                self.positions[robot_index]["y"] = y
                if angle is not None:
                    self.positions[robot_index]["angle"] = float(angle)

    def apply_penalty(self, robot_index, damage):
        with self.lock:
            if 0 <= robot_index < len(self.global_unit_status["robot_health"]):
                current = self.global_unit_status["robot_health"][robot_index]
                new_hp = max(0, current - damage)
                self.global_unit_status["robot_health"][robot_index] = new_hp
                self.log("Referee", f"Penalty Robot {robot_index}: -{damage} HP")
                if current > 0 and new_hp <= 0:
                    try:
                        rid = self.robot_ids[robot_index]
                    except Exception:
                        rid = None
                    if rid is not None and not self.respawn_info.get(rid, {}).get("is_pending", False):
                        self._start_respawn(robot_index)

    def _apply_yellow_penalty_locked(self, robot_id):
        """执行单方黄牌扣血。"""
        try:
            offending_robot_id = int(robot_id)
        except Exception:
            return False
        if offending_robot_id not in self.robot_ids:
            return False

        try:
            offending_index = self.robot_ids.index(offending_robot_id)
        except ValueError:
            return False

        now = time.time()
        last_ts = float(self.last_yellow_ts.get(offending_robot_id, 0.0))
        if last_ts > 0 and (now - last_ts) <= 30.0:
            offender_multiplier = 2
            self.yellow_streak[offending_robot_id] = int(self.yellow_streak.get(offending_robot_id, 0)) + 1
        else:
            offender_multiplier = 1
            self.yellow_streak[offending_robot_id] = 1
        self.last_yellow_ts[offending_robot_id] = now
        self.yellow_count[offending_robot_id] = int(self.yellow_count.get(offending_robot_id, 0)) + 1

        is_red_team = offending_robot_id < 100
        robot_health = self.global_unit_status.get("robot_health", [])
        robot_max_hp = self.global_unit_status.get("robot_max_hp", [])

        for idx, rid in enumerate(self.robot_ids):
            if idx >= len(robot_health):
                continue
            hp = int(robot_health[idx])
            if hp <= 0:
                continue

            same_team = (rid < 100) == is_red_team
            if not same_team:
                continue

            max_hp = int(robot_max_hp[idx]) if idx < len(robot_max_hp) else self._default_robot_max_hp
            if rid == offending_robot_id:
                penalty = max(1, int(max_hp * 0.15 * offender_multiplier))
            else:
                penalty = max(1, int(max_hp * 0.05))

            new_hp = max(1, hp - penalty)
            robot_health[idx] = new_hp

        self.log(
            "Referee",
            f"Yellow penalty applied: robot_id={offending_robot_id}, yellow_count={self.yellow_count.get(offending_robot_id, 0)}, streak={self.yellow_streak.get(offending_robot_id, 0)}"
        )
        return True

    def apply_yellow_penalty(self, robot_id):
        with self.lock:
            return self._apply_yellow_penalty_locked(robot_id)

    def _apply_double_yellow_penalty_locked(self):
        """执行双方黄牌扣血。"""
        robot_health = self.global_unit_status.get("robot_health", [])
        robot_max_hp = self.global_unit_status.get("robot_max_hp", [])

        for idx in range(len(robot_health)):
            hp = int(robot_health[idx])
            if hp <= 0:
                continue
            max_hp = int(robot_max_hp[idx]) if idx < len(robot_max_hp) else self._default_robot_max_hp
            penalty = max(1, int(max_hp * 0.05))
            robot_health[idx] = max(1, hp - penalty)

        self.double_yellow_count = int(self.double_yellow_count) + 1
        self.log("Referee", f"Double yellow penalty applied: count={self.double_yellow_count}")
        return True

    def apply_double_yellow_penalty(self):
        with self.lock:
            return self._apply_double_yellow_penalty_locked()

    def issue_referee_warning(self, level, robot_id=None):
        with self.lock:
            # 等级：1=双方黄牌，2=黄牌，3=红牌，4=判负
            try:
                level_value = int(level)
            except Exception:
                level_value = 2
            if level_value < 1 or level_value > 4:
                level_value = 2

            valid_robot_ids = set(self.robot_ids)
            offending_robot_id = 0

            if level_value in (2, 3):
                try:
                    rid = int(robot_id)
                except Exception:
                    rid = 0
                if rid in valid_robot_ids:
                    offending_robot_id = rid
            # 判罚（等级，机器人id）
            penalty_key = (level_value, offending_robot_id)
            # 判罚次数
            count = int(self.penalty_counts.get(penalty_key, 0)) + 1
            self.penalty_counts[penalty_key] = count

            self.warning_queue.append({
                "type": "referee_warning",
                "level": level_value,
                "offending_robot_id": offending_robot_id,
                "count": count
            })

            if level_value == 1:
                # 双方黄牌 给所有机器人扣血5%
                self._apply_double_yellow_penalty_locked()
            elif level_value == 2 and offending_robot_id != 0:
                # 黄牌惩罚
                self._apply_yellow_penalty_locked(offending_robot_id)
                yellow_total = int(self.yellow_count.get(offending_robot_id, 0))
                if yellow_total >= 3:
                    auto_level = 3
                    auto_penalty_key = (auto_level, offending_robot_id)
                    auto_count = int(self.penalty_counts.get(auto_penalty_key, 0)) + 1
                    self.penalty_counts[auto_penalty_key] = auto_count
                    self.warning_queue.append({
                        "type": "referee_warning",
                        "level": auto_level,
                        "offending_robot_id": offending_robot_id,
                        "count": auto_count
                    })
                    self.log(
                        "Referee",
                        f"Auto escalate warning: level=3, offending_robot_id={offending_robot_id}, yellow_count={yellow_total}, count={auto_count}"
                    )

            self.log(
                "Referee",
                f"Referee warning issued: level={level_value}, offending_robot_id={offending_robot_id}, count={count}"
            )

    def _start_respawn(self, robot_index):
        """启动机器人复活计时器并记录 respawn_info"""
        if not (0 <= robot_index < len(self.robot_ids)):
            return
        rid = self.robot_ids[robot_index]
        info = self.respawn_info.get(rid)
        if info is None:
            return
        now = time.time()
        # 仅在比赛阶段（current_stage == 4）触发复活，避免准备或结算阶段发送 pending 状态
        current_stage = int(self.game_status.get("current_stage", 0))
        if current_stage != 4:
            self.log("Referee", f"Ignored respawn trigger for Robot {rid} in non-battle stage {current_stage}")
            return
        remaining_sec = int(self.game_status.get("stage_countdown_sec", 0))
        imm = int(info.get("immediate_exchange_count", 0))
        # total_progress 计算公式：round(10 + (420 - remaining_sec)/10 + 20 * immediate_exchange_count)
        try:
            total = int(round(10 + (420 - remaining_sec) / 10.0 + 20 * imm))
        except Exception:
            total = 10
        info["is_pending"] = True
        info["start_ts"] = now
        info["current_progress"] = 0
        info["total_progress"] = max(1, total)
        info["gold_cost"] = info.get("gold_cost", self._default_respawn_gold_cost)
        info["is_dead"] = True
        info["can_free"] = False
        info["can_pay"] = self.can_pay_for_respawn(rid, info.get("gold_cost", self._default_respawn_gold_cost))
        info["notified_complete"] = False
        self.log("Referee", f"Robot {rid} entered respawn: total={info['total_progress']} start_ts={now}")
        # 发布 respawn 状态（pending=true），包含 robot_id 与索引
        self.event_queue.append({"id": 201, "robot_id": rid, "robot_index": robot_index, "is_pending": True, "type": "robot_respawn_status"})

    def exchange_immediate_respawn(self, robot_index):
        """外部调用：用于客户端支付立即复活（cmd_type=4）后调用。
        返回 True 表示成功，False 表示失败。
        仅当队伍金币足够且机器人处于待复活状态时生效。
        """
        with self.lock:
            if not (0 <= robot_index < len(self.robot_ids)):
                return False
            rid = self.robot_ids[robot_index]
            info = self.respawn_info.get(rid)
            if info is None:
                return False
            if not info.get("is_pending") and not info.get("is_dead"):
                return False
            gold_cost = int(info.get("gold_cost", self._default_respawn_gold_cost))
            is_blue = int(rid) >= 100
            econ_key = "blue_economy" if is_blue else "red_economy"
            current_econ = int(self.game_status.get(econ_key, 0))
            if current_econ < gold_cost:
                self.log("Referee", f"Robot {rid} coin respawn FAILED: need {gold_cost} gold, have {current_econ}")
                return False
            # 扣除金币
            self.game_status[econ_key] = current_econ - gold_cost
            self.log("Referee", f"Robot {rid} coin respawn: deducted {gold_cost} gold, remaining {self.game_status[econ_key]}")
            # 增加立即复活计数
            info["immediate_exchange_count"] = int(info.get("immediate_exchange_count", 0)) + 1
            info["last_immediate_ts"] = time.time()
            # 立即复活：恢复满血，取消 pending
            self.global_unit_status["robot_health"][robot_index] = self.global_unit_status["robot_max_hp"][robot_index]
            info["is_dead"] = False
            info["is_pending"] = False
            info["current_progress"] = info.get("total_progress", 0)
            info["notified_complete"] = False
            info["can_free"] = False
            info["can_pay"] = False
            # 记录短期无敌窗口时间
            info.setdefault("invulnerable_until", time.time() + 3.0)
            # 发布一次 respawn 状态更新（is_pending=false）
            self.event_queue.append({"id": 201, "robot_id": rid, "robot_index": robot_index, "is_pending": False, "type": "robot_respawn_status", "immediate": True})
            return True

    def log(self, source, message, type="info"):
        entry = {
            "timestamp": datetime.now().isoformat(),
            "source": source,
            "message": message,
            "type": type
        }
        self.logs.append(entry)
        if len(self.logs) > 100:
            self.logs.pop(0)
        print(f"[{entry['timestamp']}] [{source}] [{type.upper()}] {message}")

    def get_state(self, *, include_rune_action=False):
        with self.lock:
            self._sync_basic_robot_locked()
            performance = self._performance_samples.get(self.current_robot_id)
            logistics_payload = self.global_logistics_status.copy()
            # JSON numbers above 2**53 are lossy in browsers; preserve uint64.
            for team_name in self.TEAM_NAMES:
                key = f"{team_name}_total_economy_obtained"
                logistics_payload[key] = str(logistics_payload[key])
            game_status_payload = self.game_status.copy()
            # Web 管理端仍消费 gameStatus.red_economy/blue_economy，先保留兼容导出。
            game_status_payload.update(logistics_payload)
            mechanism = self.mechanism_samples_by_team.get(self._current_team_name())
            selected_rune = self._scenario_team if self._rune_scenario else self.active_rune_team
            return {
                "gameStatus": game_status_payload,
                "globalLogisticsStatus": logistics_payload,
                # Detach per-robot arrays before releasing the lock. A later edit
                # must not change the team HP in a snapshot awaiting publication.
                "globalUnitStatus": {key: value.copy() if isinstance(value, list) else value
                                     for key, value in self.global_unit_status.items()},
                "runeScenario": self._rune_scenario_snapshot_locked(),
                # Keep the in-process publication guard out of HTTP and Socket.IO snapshots.
                **({"_runeAction": self._rune_actions[self._current_team_name()]} if include_rune_action else {}),
                "refereeInfo": (self._rune_reading_locked(selected_rune) if self._rune_scenario
                                else dict(self.referee_info)),
                "refereeInfoByTeam": {
                    # The same lock protects the retry value and its pending flag.
                    team: dict(self._rune_reading_locked(team), result_pending=team in self.pending_rune_results)
                    for team in self.referee_info_by_team
                },
                "selectedRuneTeam": selected_rune,
                "airSupport": dict(self.air_support),
                "techCoreMotionState": self.tech_core_motion_state.copy(),
                "deployModeStatus": int(
                    self.deploy_mode_status_by_team.get(self._current_team_name(), 0)
                ),
                "deployModeStatusByTeam": dict(self.deploy_mode_status_by_team),
                "globalSpecialMechanism": None if mechanism is None else {
                    field: values.copy() for field, values in mechanism.items()
                },
                "globalSpecialMechanismPublishing": self.mechanism_publishing,
                "mechanismFormGeneration": self.mechanism_form_generation,
                "robotRespawnPublishing": self.robot_respawn_publishing,
                "robotRespawnStatuses": {
                    rid: dict(sample) for rid, sample in self.robot_respawn_statuses.items()
                },
                "robotInjuryPublishing": self.robot_injury_publishing,
                "injuryFormGeneration": self.life_form_generation,
                "robotInjuryStats": {
                    rid: dict(stats) for rid, stats in self.robot_injury_stats.items()
                },
                "performanceSample": None if performance is None else performance.copy(),
                "performanceGeneration": self._performance_generation,
                **self._sentry_samples.snapshot(self.current_robot_id),
                **self._dart_samples.snapshot(self.current_robot_id),
                **self._tech_core_samples.snapshot(self.current_robot_id),
                "robotPerformanceSelectionSync": dict(
                    self.robot_performance_selection_sync
                ),
                "robotStaticStatus": dict(self.robot_static_status),
                "robotDynamicStatus": dict(self.robot_dynamic_status),
                "robotDynamicStatusGeneration": self.life_form_generation,
                "robotModuleStatus": dict(self.robot_module_status),
                "robotModulePublishing": self.robot_module_publishing,
                "sentryStatusSync": dict(self.sentry_status_sync),
                "sentryCtrlGeneration": self._request_epoch,
                "lastSentryCtrlResult": dict(self.last_sentry_ctrl_result),
                "robotPathPlanInfo": {
                    "intention": int(self.robot_path_plan_info["intention"]),
                    "start_pos_x": int(self.robot_path_plan_info["start_pos_x"]),
                    "start_pos_y": int(self.robot_path_plan_info["start_pos_y"]),
                    "offset_x": list(self.robot_path_plan_info["offset_x"]),
                    "offset_y": list(self.robot_path_plan_info["offset_y"]),
                    "sender_id": int(self.robot_path_plan_info["sender_id"]),
                },
                "positions": [dict(position) for position in self.positions],
                "simulationStatus": {
                    **dict(self.match_simulation_status),
                    "features": dict(
                        self.match_simulation_status.get("features", {})
                    ),
                    "recent_events": [
                        dict(event)
                        for event in self.match_simulation_status.get(
                            "recent_events", []
                        )
                    ],
                },
                "logs": list(self.logs),
                "robotIds": list(self.robot_ids),
                "respawnInfo": {rid: dict(info) for rid, info in self.respawn_info.items()},
                "kicked_all": self.kicked_all,
                "lastGameResult": dict(self.last_game_result),
                "dartStatus": {
                    "target_id": int(self.dart_status.get("target_id", 2)),
                    "open": int(self.dart_status.get("open", 0)),
                },
                "dartStatusByTeam": {
                    team_name: {
                        "target_id": int(info.get("target_id", 2)),
                        "open": int(info.get("open", 0)),
                    }
                    for team_name, info in self.dart_status_by_team.items()
                },
                "selectedDartTeam": str(self.active_dart_team),
                "lastBuffStatus": dict(self.last_buff_status),
                "lastEventCommand": dict(self.last_event_command),
                "customByteBlockForm": dict(self.custom_byte_block_form),
                "customByteBlockHex": str(self.custom_byte_block_hex),
                "currentRobotId": int(self.current_robot_id),
            }

    def _determine_winner(self):
        """返回 0 平局 / 1 红方 / 2 蓝方，遵循官方判定优先级"""
        gs = self.game_status
        gu = self.global_unit_status

        # --- 基地血量优先 ---
        red_base = int(gu.get("red_base_health", gu.get("base_health", 0)))
        blue_base = int(gu.get("blue_base_health", gu.get("base_health", 0)))
        if red_base != blue_base:
            return 1 if red_base > blue_base else 2

        # --- 前哨站判定 ---
        red_outpost_hp = int(gu.get("red_outpost_health", gu.get("outpost_health", 0)))
        blue_outpost_hp = int(gu.get("blue_outpost_health", gu.get("outpost_health", 0)))
        red_outpost_dead = bool(gu.get("red_outpost_destroyed", red_outpost_hp <= 0))
        blue_outpost_dead = bool(gu.get("blue_outpost_destroyed", blue_outpost_hp <= 0))

        # 规则2：双方前哨未被击毁，比较前哨剩余血量
        if not red_outpost_dead and not blue_outpost_dead and red_outpost_hp != blue_outpost_hp:
            return 1 if red_outpost_hp > blue_outpost_hp else 2

        # 规则3：仅一方前哨被击毁
        if red_outpost_dead != blue_outpost_dead:
            return 2 if red_outpost_dead else 1

        # --- 总伤害判定 ---
        total_dmg_red = int(gu.get("total_damage_red", 0))
        total_dmg_blue = int(gu.get("total_damage_blue", 0))
        if total_dmg_red != total_dmg_blue:
            return 1 if total_dmg_red > total_dmg_blue else 2

        # --- 全队总剩余血量 ---
        robot_hp = list(gu.get("robot_health", []))
        if len(robot_hp) >= 6:
            red_hp_sum = sum(robot_hp[:3])
            blue_hp_sum = sum(robot_hp[3:6])
        else:
            half = len(robot_hp) // 2
            red_hp_sum = sum(robot_hp[:half])
            blue_hp_sum = sum(robot_hp[half:])
        if red_hp_sum != blue_hp_sum:
            return 1 if red_hp_sum > blue_hp_sum else 2

        # --- 平局 ---
        return 0

    def _enqueue_game_result(self):
        if self._game_result_enqueued:
            return
        winner = self._determine_winner()
        if winner == 1:
            self.game_status["red_score"] = self._clamp(
                self.game_status.get("red_score", 0) + 1,
                self.SCORE_MIN,
                self.SCORE_MAX,
            )
        elif winner == 2:
            self.game_status["blue_score"] = self._clamp(
                self.game_status.get("blue_score", 0) + 1,
                self.SCORE_MIN,
                self.SCORE_MAX,
            )

        self.game_result_queue.append({
            "type": "game_result",
            "winner": winner,
            "red_score": int(self.game_status.get("red_score", 0)),
            "blue_score": int(self.game_status.get("blue_score", 0)),
        })
        self.last_game_result = {
            "winner": int(winner),
            "winner_label": self._winner_label(winner),
            "reason": str(self.pending_game_result_reason or "结算完成"),
            "end_reason": int(self.pending_game_result_end_reason),
            "red_score": int(self.game_status.get("red_score", 0)),
            "blue_score": int(self.game_status.get("blue_score", 0)),
        }
        self.log("Referee", f"0x0002 enqueue game_result: winner={winner}, queue_size={len(self.game_result_queue)}")
        self._game_result_enqueued = True
        self.log("Referee", f"比赛结果入队 winner={winner}")
