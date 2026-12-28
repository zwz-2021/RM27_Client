#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""RM27 模拟器共享状态。原 RM26 状态管理器由复旦大学星云 EGA 机器人战队提供。"""

import threading
import time
from datetime import datetime
from uuid import uuid4

from . import legacy_role_state, match_result, resource_commands, respawn_tool, robot_opening, robot_readings
from . import simulation_frame, simulation_tick
from .ammo_exchange import AmmoLedger
from .remote_supply import RemoteSupply
from ..protocol.sentry_ctrl import checked_sentry_ctrl_command_id, encode_sentry_ctrl_result
from .commander_samples import COMMANDER_IDS, CommanderSamples
from .dart_clock import DartClock, battle_seconds
from .dart_orders import advance_gate_locked
from .robot_path_plan import copy_path, empty_preview, path_fields
from .radar_info import copy_radar, radar_order
from .robot_position import check_position_value
from .custom_byte_block import parse_console_block
from .map_click_info import copy_map_click
from .dart_status_sample import checked_dart_status_sample
from .performance_sync import INFANTRY_IDS, checked_performance_sample
from .rune_result import LARGE_RUNE, rune_metrics
from .rune_opportunities import BATTLE_DURATION_SECONDS
from .rune_scenario import ACTIVATING, ACTIVE, INACTIVE, RuneScenario
from .roster import BASIC_ROBOT_IDS as ROSTER_IDS, team_for_robot
from .seat_samples import SeatSamples
from .sentry_status_sample import checked_sentry_status_sample, console_command_effect
from .tech_core_motion_state_sample import HEAVY_IDS, checked_tech_core_motion_state_sample


_NOT_PROVIDED = object()


class StateManager:
    """按局次和机器人保存读数。公开读写入口自行加锁，带 locked 的方法仅供持锁或初始化时调用。"""

    # 重装、步兵收到自身位置，指挥席按 P-007 收到同方哨兵位置。
    SEAT_POSITION_OWNERS = {**{robot_id: robot_id for robot_id in INFANTRY_IDS}, 1: 1, 101: 101, 6: 7, 106: 107}
    RESULT_PENDING = match_result.PENDING
    MANUAL_SETTLEMENT = match_result.MANUAL
    CONSOLE_MAX_ROUNDS = 9
    BATTLE_STAGE = 4
    SETTLEMENT_REASONS = match_result.REASONS
    SETTLEMENT_TOTALS = {
        "total_CP_red": "红方累计控制度",
        "total_CP_blue": "蓝方累计控制度",
        "total_damage_red": "红方全队攻击伤害",
        "total_damage_blue": "蓝方全队攻击伤害",
    }
    SETTLEMENT_STAGE = match_result.SETTLEMENT_STAGE
    # 旧工具的未开始阶段预置 300 秒。准备、自检、倒计时和比赛时长按 RM27。
    STAGE_SECONDS = {
        0: 300, 1: 180, 2: 15, 3: 5,
        BATTLE_STAGE: BATTLE_DURATION_SECONDS,
        SETTLEMENT_STAGE: 0,
    }
    GAME_SECONDS_MIN = -2147483648
    GAME_SECONDS_MAX = 2147483647

    # 旧控制台的判罚等级。与 MQTT PenaltyInfo 的编号不同。
    BOTH_YELLOW = 1
    SINGLE_YELLOW = 2
    RED_CARD = 3
    # 控制台沿用旧等级。通信 §2.2.15 前两项顺序相反，判负不属于该报文。
    REFEREE_LEVEL_TO_PENALTY_TYPE = {BOTH_YELLOW: 2, SINGLE_YELLOW: 1, RED_CARD: 3}
    MATCH_FORFEIT = 4
    YELLOW_WINDOW_SECONDS = 30
    YELLOW_RED_THRESHOLD = 3
    YELLOW_OFFENDER_RATE = 0.15
    YELLOW_FULL_DAMAGE_STREAK = 4
    YELLOW_TEAM_RATE = 0.05

    OUTPOST_IDS = {"red": "11", "blue": "111"}  # 事件 2 的参数是前哨编号。
    OUTPOST_HP_MAX = 1000  # RM27 比赛规则 §5.6.1
    BASE_HP_MAX = 10000  # §5.6.1，远程回血也按此上限计算。
    BASE_ATTACK_COOLDOWN_SEC = 5
    BASE_ARMOR_OPEN = 2
    SCORE_MIN = 0
    SCORE_MAX = 999
    ECONOMY_MIN = 0
    ECONOMY_MAX = robot_readings.UINT32_MAX
    TOTAL_ECONOMY_MAX = (1 << 64) - 1
    # 附录 2 的完整编号。MQTT 的八项血量另按协议顺序提取。
    BASIC_ROBOT_IDS = ROSTER_IDS
    # 保留既有工具使用的表名，数值和单位统一在 robot_opening 维护。
    OPENING_MAX_HEALTH = robot_opening.MAX_HEALTH
    OPENING_HEAT = robot_opening.HEAT_LIMIT_AND_COOLING_PER_SECOND
    OPENING_MAX_POWER = robot_opening.MAX_POWER_WATTS
    OPENING_BUFFER_ENERGY = robot_opening.BUFFER_ENERGY_JOULES
    OPENING_REMAINING_AMMO = robot_opening.REMAINING_AMMO
    LEGACY_MAX_HP = 65535  # 旧 UDP 工具按 uint16 保存血量上限。
    _default_robot_max_hp = 600  # 仅旧面板占位，不作为空中机器人协议上限。
    TEAM_NAMES = ("red", "blue")
    ROBOT_STATIC_STATE_FIELDS = {
        "connection_state": "机器人连接状态",
        "field_state": "上场状态",
        "alive_state": "存活状态",
        "performance_system_shooter": "发射性能",
        "performance_system_chassis": "底盘性能",
        "level": "当前等级",
        "max_health": "血量上限",
        "max_heat": "热量上限",
        "max_power": "最大功率（W）",
        "max_buffer_energy": "最大缓冲能量（J）",
        "max_chassis_energy": "最大底盘能量",
    }
    LEGACY_ROBOT_LEVEL_MAX = 255  # 旧 UDP 工具按无符号单字节保存等级。
    # 通信 §2.2.12 只有一个可选装甲状态，不区分每块装甲。
    MODULE_STATUS_FIELDS = (
        "power_manager", "rfid", "light_strip", "small_shooter", "big_shooter",
        "uwb", "armor", "video_transmission", "capacitor", "main_controller",
        "modular_42mm",
    )

    # 通信 §2.2.8 单次存活期间的独立累计量，击杀者编号 0 也需保留。
    INJURY_FIELDS = (
        "total_damage", "collision_damage", "small_projectile_damage",
        "large_projectile_damage", "dart_splash_damage", "module_offline_damage",
        "offline_damage", "penalty_damage", "server_kill_damage", "killer_id",
    )

    # 通信 §2.2.9 的资格标志与进度、费用分开校验。
    RESPAWN_BOOL_FIELDS = {"is_pending_respawn", "can_free_respawn", "can_pay_for_respawn"}
    RESPAWN_UINT_FIELDS = {"total_respawn_progress", "current_respawn_progress", "gold_cost_for_respawn"}

    def __init__(self, *, enable_udp_warnings=True):
        self.lock = threading.Lock()
        self.running = False
        self._worker = None
        self._stop_event = threading.Event()

        self.logs = []
        self.robot_ids = list(self.BASIC_ROBOT_IDS)
        self.current_robot_id = self.robot_ids[0]
        self._init_match_state()
        self._init_role_samples()
        self._init_robot_readings()
        self._init_referee_queues(enable_udp_warnings)
        self._init_demo_state()
        self._init_console_state()
        self.log("System", "Server Initialized")

    def _init_match_state(self) -> None:
        # 内部按红蓝保存，在报文边界再转换成己方和敌方。
        self.game_status = self._create_game_status_state()
        self.global_logistics_status = self._create_global_logistics_status_state()
        self.global_unit_status = self._create_global_unit_status_state()
        self.stopped_outposts = set()
        self.event_context_generation = 0  # 仅供控制台防止旧请求跨席、跨局。
        self.last_base_attack_by_team = {}
        self.pending_outpost_stops = {}

    def _init_role_samples(self) -> None:
        self._reset_rune_states()
        self._reset_request_context_locked()
        self._reset_performance_samples_locked()
        self._reset_seat_samples_locked()
        self.air_support = legacy_role_state.new_support(self.TEAM_NAMES)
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
        self.mechanism_samples_by_team = {}
        self.mechanism_publishing = True
        self.mechanism_form_generation = 0
        self.robot_performance_selection_sync = {
            "shooter": 1,
            "chassis": 1,
            "sentry_control": 0,
        }
        self.sentry_status_sync = {
            "posture_id": 0,
            "is_weakened": False,
            "is_powered": False,
        }
        self.robot_path_preview = empty_preview()

    def _init_robot_readings(self) -> None:
        self.robot_static_by_id = {}
        self.robot_dynamic_by_id = {}
        self._restore_robot_readings_locked()
        self.robot_module_by_id = {
            robot_id: self._create_robot_module_status_state() for robot_id in self.robot_ids
        }
        self.robot_module_publishing = True
        self.robot_static_status = self.robot_static_by_id[self.current_robot_id]
        self.robot_dynamic_status = self.robot_dynamic_by_id[self.current_robot_id]
        self.robot_module_status = self.robot_module_by_id[self.current_robot_id]

        # 样本表里没有编号表示未提供，显式保存的空字典仍表示一条空报文。
        self.robot_respawn_statuses = {}
        self.robot_respawn_publishing = True
        self.robot_injury_stats = {}
        self.robot_injury_publishing = True
        self.dead_fixture_robots = set()
        self.life_form_generation = 0
        self._default_respawn_gold_cost = 100
        self.respawn_info = {robot_id: self._new_respawn_info() for robot_id in self.robot_ids}
        self._last_respawn_tick = time.monotonic()
        self.respawn_ticks: dict[int, float] = {}
        self.heavy_field_points: dict[int, str] = {}
        self.ammo_ledger = AmmoLedger()
        self.remote_supply = RemoteSupply()

    def _restore_robot_readings_locked(self) -> None:
        # 逐个编号生成独立字典，换局时无须临时切换当前席位。
        for robot_id in self.robot_ids:
            self.robot_static_by_id[robot_id] = self._create_robot_static_status_state(robot_id)
            self.robot_dynamic_by_id[robot_id] = self._create_robot_dynamic_status_state(robot_id)

    def _init_referee_queues(self, enable_udp_warnings) -> None:
        self.event_queue = []  # 0x0101
        self.warning_queue = []  # 0x0104
        self._enable_udp_warnings = enable_udp_warnings
        self.penalty_events = []  # MQTT 和兼容 UDP 独立消费。
        self.game_result_queue = []  # 0x0002
        self.kicked_all = False
        self._reset_penalties_locked()

    def _init_demo_state(self) -> None:
        # 固定场地坐标以米计，未随选席旋转。两个阵营各自从第一个槽位开始。
        slots_per_team = len(self.robot_ids) // len(self.TEAM_NAMES)
        self._initial_positions = [
            {
                "x": 2.0 + (index % slots_per_team) * 2.0,
                "y": 2.0 if robot_id < 100 else 10.0,
                "angle": 0.0 if robot_id < 100 else 180.0,
            }
            for index, robot_id in enumerate(self.robot_ids)
        ]
        self._reset_positions_locked()
        self._next_game_tick_seconds = None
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

    def _init_console_state(self) -> None:
        self.dart_status_by_team = {team: self._create_dart_status() for team in self.TEAM_NAMES}
        self.active_dart_team = "red"
        self.dart_status = dict(self.dart_status_by_team[self.active_dart_team])
        self.last_event_command = self._create_event_command_state()
        self._reset_console_samples_locked()

    @classmethod
    def _create_game_status_state(cls):
        return {
            "current_round": 1,
            "total_rounds": 3,
            "red_score": 0,
            "blue_score": 0,
            "current_stage": 0,
            "stage_countdown_sec": cls._stage_default_countdown(0),
            "stage_elapsed_sec": 0,
            "is_paused": False,
            "game_result": cls.RESULT_PENDING,
            "end_reason": cls.RESULT_PENDING,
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
        except (TypeError, ValueError, OverflowError):
            text = str(rune_type or "").strip().lower()
            return 2 if text in {"large", "big", "2"} else 1
        return 2 if value == 2 else 1

    @classmethod
    def _rune_type_label(cls, rune_type):
        return LARGE_RUNE if cls._normalize_rune_type(rune_type) == 2 else "小能量机关"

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

    @classmethod
    def _opening_hp(cls, robot_id):
        return cls.OPENING_MAX_HEALTH.get(robot_id % 100, cls._default_robot_max_hp)

    def _create_robot_static_status_state(self, robot_id=None) -> dict:
        selected = int(self.current_robot_id or 1) if robot_id is None else robot_id
        role = selected % 100  # 静态类型遵循 P-003，蓝方去掉百位偏移。
        state = {
            "connection_state": 1,
            "field_state": 0,
            "alive_state": 1,
            "robot_id": selected,
            "robot_type": role,
            "level": 1,
        }
        state.update(robot_opening.static_limits(role))
        if selected in INFANTRY_IDS:
            state.update(performance_system_shooter=1, performance_system_chassis=1)
        return state

    def _create_robot_dynamic_status_state(self, robot_id=None) -> dict:
        selected = self.current_robot_id if robot_id is None else robot_id
        return robot_opening.dynamic_readings(selected)

    @classmethod
    def _create_robot_module_status_state(cls):
        # None 表示未提供，模拟器不能据此宣布模块在线。
        return dict.fromkeys(cls.MODULE_STATUS_FIELDS)

    @staticmethod
    def _normalize_sentry_posture_id(posture_id):
        try:
            value = int(posture_id)
        except (TypeError, ValueError, OverflowError):
            value = 1
        return value if value in (1, 2, 3) else 1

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

    def _create_base_opening_state(self):
        return {
            "base_max_health": self.BASE_HP_MAX,
            # 规则第 97 页，开局双方各自完全控制己方基地阵地。
            "red_base_control": 1,
            "blue_base_control": 1,
            "base_health": self.BASE_HP_MAX,  # 旧控制台单值沿用红方。
            "red_base_health": self.BASE_HP_MAX,
            "blue_base_health": self.BASE_HP_MAX,
        }

    def _create_outpost_opening_state(self):
        return {
            "outpost_max_health": self.OUTPOST_HP_MAX,
            "outpost_health": self.OUTPOST_HP_MAX,
            "outpost_status": 1,
            "red_outpost_health": self.OUTPOST_HP_MAX,
            "blue_outpost_health": self.OUTPOST_HP_MAX,
            # 按物理位置保存阵营和控制程度，切换席位只影响发送时的编号。
            "red_outpost_control": "red_full",
            "blue_outpost_control": "blue_full",
            "red_outpost_status": 1,
            "blue_outpost_status": 1,
            "red_outpost_destroyed": False,
            "blue_outpost_destroyed": False,
        }

    def _reset_outposts_locked(self):
        self.global_unit_status.update(self._create_outpost_opening_state())
        self.stopped_outposts.clear()
        self.pending_outpost_stops.clear()

    def _create_global_unit_status_state(self):
        opening_hp = [self._opening_hp(robot_id) for robot_id in self.robot_ids]
        return {
            **self._create_base_opening_state(),
            "base_status": 0,
            "base_shield": 1,
            **self._create_outpost_opening_state(),
            "red_base_status": 0,
            "blue_base_status": 0,
            "red_base_shield": 1,
            "blue_base_shield": 1,
            **robot_opening.console_columns(opening_hp),
            "total_damage_red": 0,
            "total_damage_blue": 0,
            "total_CP_red": 0,
            "total_CP_blue": 0,
        }

    def _get_robot_fire_rate_limit(self, robot_id):
        """旧演示的弹丸初速阈值，单位为米每秒。"""
        try:
            role = int(robot_id) % 100
        except (TypeError, ValueError, OverflowError):
            role = 0
        return simulation_tick.DEMO_SPEED_LIMIT_MPS.get(role, simulation_tick.DEMO_DEFAULT_SPEED_MPS)

    def _get_robot_power_limit(self, robot_id):
        return simulation_tick.DEMO_POWER_LIMIT_WATTS

    @classmethod
    def _stage_default_countdown(cls, stage) -> int:
        try:
            return cls.STAGE_SECONDS.get(int(stage), 0)
        except (TypeError, ValueError, OverflowError):
            return 0

    @staticmethod
    def _normalize_robot_status_uint(value, default=0, minimum=0, maximum=robot_readings.UINT32_MAX):
        try:
            normalized = int(value)
        except (TypeError, ValueError, OverflowError):
            normalized = int(default)
        return max(int(minimum), min(int(maximum), normalized))

    def can_pay_for_respawn(self, robot_id, cost) -> bool:
        """旧工具只按后勤余额预览能否付费，不在这里扣款。"""
        try:
            required = int(cost)
        except (TypeError, ValueError, OverflowError):
            return False
        key = respawn_tool.economy_key(robot_id)
        try:
            balance = int(self.global_logistics_status.get(key, 0))
        except (TypeError, ValueError, OverflowError):
            balance = 0
        return balance >= required

    @staticmethod
    def _clamp(value, minimum, maximum):
        return max(minimum, min(maximum, int(value)))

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
            return team_for_robot(int(self.current_robot_id or 1))
        except (TypeError, ValueError, OverflowError):
            return "red"

    def start(self) -> None:
        """启动本实例的计时线程，重复调用不会创建第二个线程。"""
        if self.running:
            return
        self._stop_event.clear()
        with self.lock:
            self._restart_game_clock_locked()
        self.running = True
        self.log("System", "Simulation Started")
        self._worker = threading.Thread(target=self._update_loop, daemon=True)
        self._worker.start()

    def stop(self) -> None:
        """唤醒并等待计时线程退出，随后清理隔离场景。"""
        self.running = False
        self._stop_event.set()
        if self._worker is not None and self._worker is not threading.current_thread():
            self._worker.join(timeout=simulation_tick.JOIN_TIMEOUT_SECONDS)
        with self.lock:
            self._clear_rune_scenario_locked()
        self.log("System", "Simulation Stopped")

    def _restart_game_clock_locked(self) -> None:
        """暂停或演示接管时撤销下一秒计时，恢复和更正时从当前单调时间重新起算。"""
        self._sync_rune_clock_locked()
        if (
            self._match_simulation_clock_active
            or self.game_status["is_paused"]
            or self.game_status["current_stage"] not in (1, 2, 3, 4)
        ):
            self._next_game_tick_seconds = None
        else:
            self._next_game_tick_seconds = time.monotonic() + simulation_tick.PERIOD_SECONDS

    def _advance_game_clock_locked(self, now_seconds: float) -> None:
        deadline = self._next_game_tick_seconds
        if deadline is None or now_seconds < deadline:
            return

        status = self.game_status
        if status["stage_countdown_sec"] > 1:
            status["stage_countdown_sec"] -= 1
            status["stage_elapsed_sec"] = min(status["stage_elapsed_sec"] + 1, self.GAME_SECONDS_MAX)
            self._sync_rune_clock_locked()
            # 正常唤醒保留当前节拍，线程阻塞时也只推进一秒，不连续追赶。
            next_deadline = deadline + simulation_tick.PERIOD_SECONDS
            if now_seconds >= next_deadline:
                next_deadline = now_seconds + simulation_tick.PERIOD_SECONDS
            self._next_game_tick_seconds = next_deadline
            return

        stage = status["current_stage"]
        if stage == self.BATTLE_STAGE:
            self._settle_from_state_locked()
            return

        next_stage = stage + 1
        self._enter_stage_locked(next_stage)
        self._sync_rune_clock_locked()
        self._next_game_tick_seconds = now_seconds + simulation_tick.PERIOD_SECONDS
        label = {2: "自检阶段", 3: "五秒倒计时", 4: "比赛阶段"}[next_stage]
        self.log("Referee", f"自动进入{label} (Stage {next_stage})")

    def _update_loop(self) -> None:
        maintenance_seconds = time.monotonic() + simulation_tick.PERIOD_SECONDS
        while self.running:
            with self.lock:
                game_seconds = self._next_game_tick_seconds
            # 比赛倒计时能独立暂停或重置，后台仍按一秒唤醒。
            deadline_seconds = maintenance_seconds
            if game_seconds is not None:
                deadline_seconds = min(deadline_seconds, game_seconds)
            if self._stop_event.wait(max(0, deadline_seconds - time.monotonic())) or not self.running:
                break
            with self.lock:
                if not self.running:
                    break
                now_seconds = time.monotonic()
                self._advance_game_clock_locked(now_seconds)
                if now_seconds < maintenance_seconds:
                    continue
                maintenance_seconds = now_seconds + simulation_tick.PERIOD_SECONDS
                self._maintain_state_locked(now_seconds)

    def _maintain_state_locked(self, now_seconds: float) -> None:
        self.remote_supply.advance(self, now_seconds)
        if self.game_status["is_paused"]:
            self._pause_respawn_locked(now_seconds)
            return
        self._update_demo_limits_locked()
        self._advance_respawn_locked(now_seconds)
        finished_team = simulation_tick.advance_air_support(self.air_support)
        if finished_team:
            self.log("Referee", f"Air support finished automatically for {finished_team}")

    def _pause_respawn_locked(self, now_seconds: float) -> None:
        self._last_respawn_tick = now_seconds
        for robot_id in self.respawn_ticks:
            self.respawn_ticks[robot_id] = now_seconds

    def _advance_respawn_locked(self, now_seconds: float) -> None:
        if self.game_status["current_stage"] != self.BATTLE_STAGE:
            self._pause_respawn_locked(now_seconds)
            return
        elapsed_seconds = max(0, int(now_seconds - self._last_respawn_tick))
        self._last_respawn_tick += elapsed_seconds
        for index, robot_id in enumerate(self.robot_ids):
            info = self.respawn_info[robot_id]
            if not info["is_pending"]:
                continue
            if robot_id in self.respawn_ticks:
                seconds = max(0, int(now_seconds - self.respawn_ticks[robot_id]))
                self.respawn_ticks[robot_id] += seconds
                rate = respawn_tool.progress_per_second(self, robot_id)
                complete = simulation_tick.finish_respawn_bar(info, seconds, rate)
                respawn_tool.refresh_locked(self, robot_id)
            else:
                complete = simulation_tick.finish_respawn_bar(info, elapsed_seconds)
            if complete:
                self.event_queue.append(respawn_tool.progress_event(robot_id, index, pending=True))
                info["notified_complete"] = True

    DEMO_OVER_POWER = 4
    DEMO_OVER_HEAT = 5
    DEMO_OVER_SPEED = 6

    def _update_demo_limits_locked(self) -> None:
        units = self.global_unit_status
        heat = units.get("robot_heat", [])
        manual_hold = units.get("robot_heat_manual_hold", [])
        try:
            for index, current in enumerate(heat):
                value = int(current)
                held = index < len(manual_hold) and manual_hold[index]
                if value > 0 and not held:
                    heat[index] = max(0, value - simulation_tick.DEMO_COOLING_PER_SECOND)
                if index >= len(self.robot_ids):
                    continue
                robot_id = self.robot_ids[index]
                # 旧演示中热量持续超限每秒提示，射速和功率只在首次超限时提示。
                if heat[index] > simulation_tick.DEMO_HEAT_LIMIT:
                    self._queue_demo_limit_locked(
                        robot_id, self.DEMO_OVER_HEAT, f"热量 {heat[index]} > {simulation_tick.DEMO_HEAT_LIMIT}"
                    )
                self._check_demo_limit_locked(index, robot_id, "robot_fire_rate", "robot_speed_over_limit", self.DEMO_OVER_SPEED)
                self._check_demo_limit_locked(index, robot_id, "robot_power", "robot_power_over_limit", self.DEMO_OVER_POWER)
        except (IndexError, KeyError, TypeError, ValueError, OverflowError) as error:
            self.log("Referee", f"Heat cooldown error: {error}")

    def _check_demo_limit_locked(self, index, robot_id, value_key, flag_key, penalty_type) -> None:
        try:
            if penalty_type == self.DEMO_OVER_SPEED:
                limit = self._get_robot_fire_rate_limit(robot_id)
                label = "弹丸初速（m/s）"
            else:
                limit = self._get_robot_power_limit(robot_id)
                label = "功率（W）"
            units = self.global_unit_status
            value = simulation_tick.first_over_limit(units.get(value_key, []), units.get(flag_key, []), index, limit)
            if value is not None:
                self._queue_demo_limit_locked(robot_id, penalty_type, f"{label}: {value} > {limit}")
        except (TypeError, ValueError, OverflowError, IndexError) as error:
            self.log("Referee", f"跳过机器人 {robot_id} 的 {value_key} 演示判定，{error}")

    def _queue_demo_limit_locked(self, robot_id: int, penalty_type: int, detail: str) -> None:
        # 演示越界只知道判罚类型，不捏造次数或持续时间，也不写兼容 UDP 裁判警告。
        self.penalty_events.append({"penalty_type": penalty_type})
        self.log("Referee", f"机器人 {robot_id} 演示超限，判罚类型 {penalty_type}，{detail}")

    def start_match(self, *, expected_round=None) -> None:
        """控制台推进一个阶段。比赛中忽略，结算时另按总局数处理。"""
        with self.lock:
            self._check_game_status_round_locked(expected_round)
            stage = self.game_status["current_stage"]
            if stage == 5:
                self._start_next_round_locked()
            elif stage in (0, 1, 2, 3):
                next_stage = stage + 1
                self._enter_stage_locked(next_stage)
                if stage == 0:
                    self.game_status["is_paused"] = False
                messages = {
                    1: "进入准备阶段 (Stage 1)",
                    2: "进入自检阶段 (Stage 2)",
                    3: "进入五秒倒计时 (Stage 3)",
                    4: "比赛开始! (Stage 4)",
                }
                self.log("Referee", messages[next_stage])
            else:
                return
            self._restart_game_clock_locked()

    def _enter_stage_locked(self, stage: int) -> None:
        self.game_status.update(
            current_stage=stage,
            stage_countdown_sec=self._stage_default_countdown(stage),
            stage_elapsed_sec=0,
        )

    def _start_next_round_locked(self) -> None:
        current = int(self.game_status.get("current_round", 1))
        total = max(1, int(self.game_status.get("total_rounds", 1)))
        if current < total:
            self.game_status["current_round"] = current + 1
            self._reset_game_state(reset_series_score=False)
            self._enter_stage_locked(1)
            self.log("Referee", f"进入第 {current + 1} 轮准备阶段 (Stage 1)")
            return

        # 末局后回到未开始，沿用控制台当前局号设置。
        self._reset_game_state()
        self._enter_stage_locked(0)
        self.log("Referee", "已是最后一轮结算，点击开始比赛回到未开始状态")

    def skip_to_battle(self, *, expected_round=None):
        with self.lock:
            self._check_game_status_round_locked(expected_round)
            self._skip_to_battle_locked()

    def _skip_to_battle_locked(self):
        previous_stage = int(self.game_status.get("current_stage", 0))
        self._enter_stage_locked(4)
        self.game_status["is_paused"] = False
        self._restart_game_clock_locked()
        self.log("Referee", f"Skip to battle stage: {previous_stage} -> 4")

    def _new_respawn_info(self) -> dict:
        """后台读条与兑换次数。仅重装自动读条生成 RobotRespawnStatus，时间戳单位为秒。"""
        return {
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
            "notified_complete": False,
        }

    def _reset_game_state(self, reset_series_score=True) -> None:
        """持有状态锁时调用。换局保留系列比分，整场重置清除比分。"""
        self.event_context_generation += 1
        self._reset_positions_locked()
        self.last_base_attack_by_team.clear()
        if reset_series_score:
            self.game_status.update(red_score=0, blue_score=0)
        self.global_logistics_status = self._create_global_logistics_status_state()
        self.game_status.update(
            stage_countdown_sec=self._stage_default_countdown(self.game_status.get("current_stage", 0)),
            stage_elapsed_sec=0,
            is_paused=False,
        )
        self.event_queue.clear()
        self._reset_game_settlement_locked()
        self._reset_penalties_locked()
        self._reset_round_units_locked()
        self._reset_round_samples_locked()
        self._reset_round_robots_locked()
        self.log("Referee", "比赛状态已重置")

    def _reset_penalties_locked(self) -> None:
        self.penalty_counts = {}
        self.warning_queue.clear()
        self.penalty_events.clear()
        self.last_yellow_ts = {}
        self.yellow_streak = dict.fromkeys(self.robot_ids, 0)
        self.yellow_count = dict.fromkeys(self.robot_ids, 0)
        self.double_yellow_count = 0

    def _reset_round_units_locked(self) -> None:
        units = self.global_unit_status
        opening_hp = [self._opening_hp(robot_id) for robot_id in self.robot_ids]
        units["robot_max_hp"] = opening_hp
        # 原地更新旧工具持有的名单数组，保留其他独立设置。
        defaults = robot_opening.console_defaults(reset=True)
        for index in range(len(units["robot_health"])):
            units["robot_health"][index] = int(opening_hp[index])
            for field, default in defaults.items():
                units[field][index] = default
        units.update(self._create_base_opening_state())
        self._reset_outposts_locked()
        units.update(base_status=0, base_shield=1)
        for team in self.TEAM_NAMES:
            units[f"{team}_base_status"] = 0
            units[f"{team}_base_shield"] = 1

    def _reset_round_samples_locked(self) -> None:
        # 重置同一编号的局次也要更换请求与样本代次，避免旧表单继续生效。
        self._reset_rune_states()
        self._reset_request_context_locked()
        self._reset_performance_samples_locked()
        self._reset_seat_samples_locked()
        self.air_support.update(legacy_role_state.new_support(self.TEAM_NAMES))
        self.deploy_mode_status_by_team = self._create_deploy_mode_status_by_team()
        self.deploy_mode_status = 0
        self._clear_mechanism_samples_locked()
        self.robot_performance_selection_sync.update(shooter=1, chassis=1, sentry_control=0)
        self.sentry_status_sync.update(posture_id=0, is_weakened=False)
        self.robot_path_preview = empty_preview()
        self._reset_life_fixtures_locked()
        self.dart_status_by_team = {
            team_name: self._create_dart_status() for team_name in self.TEAM_NAMES
        }
        self.active_dart_team = "red"
        self.dart_status = dict(self.dart_status_by_team[self.active_dart_team])
        self.last_event_command = self._create_event_command_state()
        self._reset_console_samples_locked()

    def _reset_round_robots_locked(self) -> None:
        self._restore_robot_readings_locked()
        self._sync_basic_robot_locked()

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
            self._enter_stage_locked(0)
            self._restart_game_clock_locked()
            self.kicked_all = False
            self.event_queue.append({"id": 3002, "type": "reset_all"})
            self.log("Referee", "全局重置，阶段回到未开始")

    def _check_dart_notice_locked(self, team, expected_round, expected_robot_id, expected_generation):
        if type(team) is not str or team not in self.TEAM_NAMES:
            raise ValueError("请明确飞镖阵营 red 或 blue")
        for supplied, current in (
            (expected_round, self.game_status["current_round"]),
            (expected_robot_id, self.current_robot_id),
            (expected_generation, self.event_context_generation),
        ):
            if type(supplied) is not int or supplied != current:
                raise ValueError("飞镖通知的局次或席位已变化，请重新核对")

    def notify_dart_hit(
        self, team, target_id, *, expected_round, expected_robot_id, expected_generation, notify_hit,
        opened_at_seconds=None,
    ):
        """§2.2.7 事件 9 的阵营是命中方。提交期间保持局次和接收席位不变。"""
        if type(target_id) is not int or target_id not in range(1, 6):
            raise ValueError("命中目标应为 1～5 的整数")
        with self.lock:
            self._check_dart_notice_locked(team, expected_round, expected_robot_id, expected_generation)
            # 普通事件和演示帧没有关联时刻，不能据此把命中算到当前开闸。
            clock = self.dart_clocks.get(expected_robot_id)
            if opened_at_seconds is not None:
                elapsed = battle_seconds(self.game_status)
                if (team != self._current_team_name() or target_id != 1 or not clock
                        or type(opened_at_seconds) is not int or opened_at_seconds != clock.opened_at
                        or not clock.can_record_hit(elapsed)):
                    raise ValueError("请核对本次开闸的己方前哨发射记录和检测窗口")
            team_id = 1 if team == "red" else 2
            notify_hit(expected_round, f"{team_id},{target_id}")
            if opened_at_seconds is not None:
                clock.outpost_hit = True
            return "published"

    def notify_dart_gate_opened(
        self, team, *, expected_round, expected_robot_id, expected_generation, notify_opened,
    ):
        """事件 10 不带参数，只给开闸一方的对手发送。"""
        with self.lock:
            self._check_dart_notice_locked(team, expected_round, expected_robot_id, expected_generation)
            if team == self._current_team_name():
                return "own_team"
            notify_opened(expected_round)
            return "published"

    def get_dart_status(self, team=None) -> dict:
        """返回旧面板中指定阵营的独立副本。省略阵营时使用当前演示方。"""
        with self.lock:
            team_name = self._normalize_team(team or self.active_dart_team)
            return self._dart_snapshot(self.dart_status_by_team.get(team_name, {}))

    def set_dart_status_sync(self, target_id, open_state, team="red") -> None:
        """只编辑旧面板，保留五个目标和三种闸门状态的工具范围。"""
        with self.lock:
            team_name = self._normalize_team(team)
            status = self.dart_status_by_team.setdefault(team_name, self._create_dart_status())
            status["target_id"] = max(1, min(5, int(target_id or 2)))
            status["open"] = max(0, min(2, int(open_state or 0)))
            self.log(
                "Referee",
                f"Set {team_name.upper()} DartSelectTargetStatusSync: "
                f"target_id={status['target_id']}, open={status['open']}",
            )
            self.active_dart_team = team_name
            self.dart_status = dict(status)

    def _clear_mechanism_samples_locked(self):
        self.mechanism_samples_by_team.clear()
        self.mechanism_form_generation += 1

    def _check_mechanism_context_locked(self, generation):
        if generation is not None and generation != self.mechanism_form_generation:
            raise ValueError("阵营或局次已变化，请重新填写机制计时")

    @staticmethod
    def _mechanism_fields(ids, times_seconds) -> dict:
        if not isinstance(ids, list) or not isinstance(times_seconds, list):
            raise ValueError("机制编号和对应秒数必须各为一个整数列表")
        if len(ids) != len(times_seconds):
            raise ValueError("机制编号与对应秒数的个数必须相同")
        if any(type(value) is not int or not 0 <= value <= robot_readings.UINT32_MAX for value in ids):
            raise ValueError("机制编号必须是 0 到 4294967295 的整数")
        if any(type(value) is not int or not -(1 << 31) <= value < (1 << 31) for value in times_seconds):
            raise ValueError("机制秒数必须是 -2147483648 到 2147483647 的整数")
        # 两列逐项对应。阵地读数的正负表示推进方，不能截到零，也不能按编号去重。
        return {"mechanism_id": ids.copy(), "mechanism_time_sec": times_seconds.copy()}

    def set_global_special_mechanism(self, mechanism_id, mechanism_time_sec, expected_generation=None) -> None:
        """替换当前阵营的独立样本。换局或切席前的表单不可覆盖新读数。"""
        sample = self._mechanism_fields(mechanism_id, mechanism_time_sec)
        with self.lock:
            self._check_mechanism_context_locked(expected_generation)
            self.mechanism_samples_by_team[self._current_team_name()] = sample

    def set_global_special_mechanism_publishing(self, enabled, expected_generation=None):
        if not isinstance(enabled, bool):
            raise ValueError("机制计时周期发布开关必须是布尔值")
        with self.lock:
            self._check_mechanism_context_locked(expected_generation)
            self.mechanism_publishing = enabled

    def _reset_life_fixtures_locked(self, robot_id=None):
        if robot_id is None:
            self.respawn_ticks.clear()
            self.heavy_field_points.clear()
            self.ammo_ledger = AmmoLedger()
            self.remote_supply = RemoteSupply()
            for info in self.respawn_info.values():
                info.update(self._new_respawn_info())
            self.robot_respawn_statuses.clear()
            self.robot_injury_stats.clear()
            self.dead_fixture_robots.clear()
        else:
            if self.respawn_ticks.pop(robot_id, None) is not None:
                self.respawn_info[robot_id].update(is_pending=False, is_dead=False, can_pay=False, can_free=False)
            self.robot_respawn_statuses.pop(robot_id, None)
            self.robot_injury_stats.pop(robot_id, None)
            self.dead_fixture_robots.discard(robot_id)
        if robot_id is None or robot_id == self.current_robot_id:
            self.life_form_generation += 1

    def set_robot_injury_stat(self, robot_ref, *, expected_generation=None, **fields) -> None:
        """整份替换一次存活的伤害样本。漏填不补零，服务器总量不从分项求和。"""
        self._save_life_fixture(
            robot_ref, expected_generation, self.robot_injury_stats,
            "RobotInjuryStat", fields, self.INJURY_FIELDS,
        )

    def set_robot_respawn_status(self, robot_ref, *, expected_generation=None, **fields) -> None:
        """只设置复活状态下行样本，不执行复活、不扣款。"""
        self._save_life_fixture(
            robot_ref, expected_generation, self.robot_respawn_statuses,
            "RobotRespawnStatus", fields, self.RESPAWN_UINT_FIELDS, self.RESPAWN_BOOL_FIELDS,
        )

    def _save_life_fixture(self, robot_ref, generation, fixtures, topic, fields, integers, flags=()) -> None:
        robot_id = self._check_basic_uint(robot_ref, "robot_id")
        unknown = fields.keys() - set(integers) - set(flags)
        if unknown:
            raise ValueError(f"{topic} 未定义字段：{', '.join(sorted(unknown))}")
        sample = {}
        for key, value in fields.items():
            if value is None:
                continue
            if key in flags:
                if not isinstance(value, bool):
                    raise ValueError(f"{key} 必须是布尔值")
                sample[key] = value
            else:
                sample[key] = self._check_basic_uint(value, key)

        with self.lock:
            if robot_id != self.current_robot_id:
                raise ValueError("当前机器人已切换，请重新填写")
            if generation is not None and generation != self.life_form_generation:
                raise ValueError("机器人、存活状态或局次已变化，请重新填写")
            if fixtures is self.robot_respawn_statuses and self.respawn_ticks.pop(robot_id, None) is not None:
                self.respawn_info[robot_id].update(is_pending=False, can_free=False, can_pay=False)
            fixtures[robot_id] = sample
            self.log("Referee", f"Set {topic}: robot_id={robot_id}, fields={sample}")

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

    def set_robot_path_preview(self, form) -> None:
        """预览使用分米起点和增量，仅保存在本机，不写入已确认的路径样本。"""
        preview = path_fields(form, preview=True)
        with self.lock:
            self.robot_path_preview = preview
            self.log("Referee", "已保存本机四点预览，未发布 MQTT 路径")

    def record_path_plan(self, form, sample) -> dict:
        """收到服务器确认后才保存，返回值和存储各自持有独立增量列。"""
        with self.lock:
            self._check_sample_context_locked(form, "路径样本")
            self.robot_path_plan_info = copy_path(sample)
            self.log("Referee", "MQTT 服务器已确认接收路径样本，共 49 对增量")
            return {"sample": copy_path(sample)}

    def get_robot_path_plan_info(self):
        with self.lock:
            return copy_path(self.robot_path_plan_info)

    def _reset_request_context_locked(self):
        self._request_epoch = uuid4().hex
        self.last_sentry_ctrl_result = {}

    def _reset_console_samples_locked(self):
        # 回执属于当时的局次和机器人，切席后不能继续标作当前确认。
        self.map_click_info = None
        self.custom_byte_block_form = self._create_custom_byte_block_form_state()
        self.custom_byte_block_last = None
        self.last_buff_status = None
        self.radar_info = None
        self.robot_path_plan_info = None

    def _reset_seat_samples_locked(self):
        self._sentry_samples = CommanderSamples("sentryStatus", "哨兵姿态", checked_sentry_status_sample)
        self.dart_clocks = {robot_id: DartClock() for robot_id in COMMANDER_IDS}
        self._dart_samples = CommanderSamples("dartStatus", "飞镖状态", checked_dart_status_sample)
        self._tech_core_samples = SeatSamples(
            "techCoreMotionState", "科技核心运动状态", checked_tech_core_motion_state_sample,
            robot_ids=HEAVY_IDS, seat="重装")

    def set_tech_core_motion_state_sample(
        self, sample, *, expected_robot_id, expected_round, expected_generation,
    ) -> str:
        """仅写入当前重装的下行样本。None 停发，空字典保留为空报文。"""
        with self.lock:
            return self._tech_core_samples.replace(
                sample,
                self.current_robot_id,
                self.game_status["current_round"],
                expected_robot_id=expected_robot_id,
                expected_round=expected_round,
                expected_generation=expected_generation,
            )

    def submit_tech_core_motion_state_sample(self, snapshot, enqueue):
        """先核对会话，再由样本表复核局次、席位与内容。锁内只允许非阻塞入队。"""
        with self.lock:
            # sentryCtrlGeneration 是历史快照键，这里代表整个请求上下文的版本。
            if type(snapshot) is not dict or snapshot.get("sentryCtrlGeneration") != self._request_epoch:
                raise ValueError("席位或局次已变化，等待下一周期")
            return self._tech_core_samples.submit(
                snapshot, self.current_robot_id, self.game_status["current_round"], enqueue,
            )

    def _replace_commander_sample_locked(self, samples, sample, robot_id, current_round, generation) -> str:
        return samples.replace(
            sample,
            self.current_robot_id,
            self.game_status["current_round"],
            expected_robot_id=robot_id,
            expected_round=current_round,
            expected_generation=generation,
        )

    def _submit_commander_sample_locked(self, samples, snapshot, enqueue):
        # 样本表随局次重建，必须在持锁后才读取当前表并复核快照。
        return samples.submit(snapshot, self.current_robot_id, self.game_status["current_round"], enqueue)

    def set_sentry_status_sample(self, sample, *, expected_robot_id, expected_round, expected_generation) -> str:
        """替换指挥席的哨兵姿态下行样本并返回新版本，None 表示停发。"""
        with self.lock:
            return self._replace_commander_sample_locked(
                self._sentry_samples, sample, expected_robot_id, expected_round, expected_generation,
            )

    def submit_sentry_status_sample(self, snapshot, enqueue):
        with self.lock:
            return self._submit_commander_sample_locked(self._sentry_samples, snapshot, enqueue)

    def set_dart_status_sample(self, sample, *, expected_robot_id, expected_round, expected_generation) -> str:
        """替换指挥席的飞镖下行样本并返回新版本，None 表示停发。"""
        with self.lock:
            generation = self._replace_commander_sample_locked(
                self._dart_samples, sample, expected_robot_id, expected_round, expected_generation,
            )
            clock = self.dart_clocks[self.current_robot_id]
            clock.observe_edit(sample.get("open") if sample else None, battle_seconds(self.game_status))
            return generation

    def submit_dart_status_sample(self, snapshot, enqueue):
        with self.lock:
            return self._submit_commander_sample_locked(self._dart_samples, snapshot, enqueue)

    def _position_sample_locked(self, snapshot, owner):
        ids = snapshot.get("robotIds")
        positions = snapshot.get("positions")
        if ids != self.robot_ids or ids.count(owner) != 1:
            return None
        if not isinstance(positions, list) or len(positions) != len(ids) or len(self.positions) != len(ids):
            return None
        index = ids.index(owner)
        pose = positions[index]
        return pose if isinstance(pose, dict) and pose == self.positions[index] else None

    def submit_seat_position(self, snapshot, enqueue) -> None:
        """在锁内核对席位、局次和场地坐标。回调只入队，过期或无归属的样本跳过。"""
        with self.lock:
            owner = self.SEAT_POSITION_OWNERS.get(self.current_robot_id)
            if owner is None or snapshot.get("currentRobotId") != self.current_robot_id:
                return
            if snapshot.get("sentryCtrlGeneration") != self._request_epoch:
                return
            if snapshot.get("gameStatus", {}).get("current_round") != self.game_status["current_round"]:
                return
            # P-007 的 6/106 是指挥席连接编号，位置仍属于 7/107。
            pose = self._position_sample_locked(snapshot, owner)
            if pose is not None:
                enqueue(owner, pose)

    def _reset_performance_samples_locked(self):
        self._performance_samples = {}
        self._performance_generation = uuid4().hex

    def _check_performance_target_locked(self, robot_id, current_round, generation) -> None:
        if type(robot_id) is not int or robot_id not in INFANTRY_IDS + COMMANDER_IDS:
            raise ValueError("性能与方式同步只支持步兵和指挥席编号")
        if (
            robot_id != self.current_robot_id
            or type(current_round) is not int or current_round != self.game_status["current_round"]
            or type(generation) is not str or generation != self._performance_generation
        ):
            raise ValueError("席位、局次或性能样本已变更，请核对后重试")

    def set_performance_sample(self, sample, *, expected_robot_id, expected_round, expected_generation) -> str:
        """独立设置步兵性能或指挥席方式。None 停发，空字典下发空包，返回新版本。"""
        fields = None if sample is None else checked_performance_sample(sample)
        with self.lock:
            self._check_performance_target_locked(expected_robot_id, expected_round, expected_generation)
            # P-007 使用空中编号。方式样本不从上行请求推导，也不替地面席填写性能。
            if expected_robot_id in COMMANDER_IDS and fields and fields.keys() - {"sentry_control"}:
                raise ValueError("指挥席方式同步只允许填写 sentry_control")
            if fields is None:
                self._performance_samples.pop(expected_robot_id, None)
            else:
                self._performance_samples[expected_robot_id] = fields
            self._performance_generation = uuid4().hex
            return self._performance_generation

    def submit_performance_sample(self, snapshot, enqueue):
        """锁内复核取样版本，只调用非阻塞入队函数并返回其结果。"""
        with self.lock:
            if (
                snapshot.get("performanceGeneration") != self._performance_generation
                or snapshot["currentRobotId"] != self.current_robot_id
                or snapshot["gameStatus"]["current_round"] != self.game_status["current_round"]
                or snapshot["performanceSample"] != self._performance_samples.get(self.current_robot_id)
            ):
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
        """§2.2.23 的上行仅更新旧工具记录，不能改写下行步兵性能样本。"""
        with self.lock:
            self._check_request_context_locked(robot_id, expected_context)
            self.robot_performance_selection_sync = dict(fields)
            self.log("MQTT", f"收到 RobotPerformanceSelectionCommand {fields}")

    def set_robot_performance_selection_sync(self, shooter=1, chassis=1, sentry_control=0) -> None:
        """兼容旧工具的三项观察值。此处的范围裁剪不用于协议解码。"""
        with self.lock:
            fields = {
                "shooter": self._normalize_robot_status_uint(shooter, maximum=4),
                "chassis": self._normalize_robot_status_uint(chassis, maximum=4),
                "sentry_control": self._normalize_robot_status_uint(sentry_control, maximum=1),
            }
            self.robot_performance_selection_sync = fields
            details = ", ".join(f"{name}={value}" for name, value in fields.items())
            self.log("Referee", f"Set RobotPerformanceSelectionSync: {details}")

    def get_robot_performance_selection_sync(self):
        with self.lock:
            return dict(self.robot_performance_selection_sync)

    def _sync_basic_robot_locked(self) -> None:
        """按当前编号关联读数字典。全队表中有数值不表示该机器人的可选字段已提供。"""
        robot_id = int(self.current_robot_id)
        index = self.robot_ids.index(robot_id)
        self.robot_static_status = self.robot_static_by_id[robot_id]
        self.robot_dynamic_status = self.robot_dynamic_by_id[robot_id]
        self.robot_static_status.update(robot_id=robot_id, robot_type=robot_id % 100)
        for field, column in robot_readings.DYNAMIC_COLUMNS.items():
            if field in self.robot_dynamic_status:
                self.robot_dynamic_status[field] = self.global_unit_status[column][index]
        self.robot_dynamic_status["reserved"] = 0

    def select_robot(self, robot_id) -> None:
        """切换后旧表单和未提交样本失效。重复选择相同编号仍刷新显示。"""
        rid = int(robot_id)
        if rid not in self.robot_ids:
            raise ValueError("当前基础数据支持的机器人编号中不存在此编号")
        with self.lock:
            if self.current_robot_id != rid:
                self._performance_generation = uuid4().hex
                self._sentry_samples.invalidate()
                self._dart_samples.invalidate()
                self._tech_core_samples.invalidate()
                self.event_context_generation += 1
                self._reset_console_samples_locked()
                self._reset_request_context_locked()
                self.life_form_generation += 1
                self.pending_outpost_stops.clear()
            if team_for_robot(self.current_robot_id) != team_for_robot(rid):
                self.mechanism_form_generation += 1
            self.current_robot_id = rid
            self.robot_module_status = self.robot_module_by_id[rid]
            self._sync_basic_robot_locked()

    # 调试入口仍使用原方法名，基础校验与报文表单共用一处实现。
    _check_basic_uint = staticmethod(robot_readings.checked_uint)
    _check_status_float32 = staticmethod(robot_readings.checked_float32)

    def set_robot_static_status(self, payload=None) -> dict:
        """保存当前编号的静态读数并返回副本。身份过期或输入无效时抛出 ValueError。"""
        source = dict(payload or {})
        updates = robot_readings.optional_integers(source, self.ROBOT_STATIC_STATE_FIELDS)
        for key in ("robot_id", "robot_type"):
            if key in source:
                self._check_basic_uint(source[key], key)
        self._update_cooling_rate(source, updates)
        with self.lock:
            robot_id = self._check_static_context_locked(source)
            self._sync_basic_robot_locked()
            readings = dict(self.robot_static_status)
            robot_readings.apply_updates(readings, updates)
            readings.update(robot_id=robot_id, robot_type=robot_id % 100)
            self._save_static_readings_locked(robot_id, readings, source)
            self.log("Referee", f"Set RobotStaticStatus: {readings}")
            return dict(readings)

    def _update_cooling_rate(self, source: dict, updates: dict) -> None:
        if "heat_cooldown_rate" in source:
            rate = source["heat_cooldown_rate"]
            updates["heat_cooldown_rate"] = None if rate is None else self._check_status_float32(rate, "每秒冷却")

    def _check_static_context_locked(self, source: dict) -> int:
        self._check_game_status_round_locked(source.get("expected_round"))
        if "expected_generation" in source:
            generation = source["expected_generation"]
            if type(generation) is not int or generation != self.event_context_generation:
                raise ValueError("当前局次或机器人已变化，请重新编辑静态状态")
        robot_id = self.current_robot_id
        if "robot_id" in source and int(source["robot_id"]) != robot_id:
            raise ValueError(f"机器人编号与当前选择不匹配：当前编号为 {robot_id}")
        expected_type = robot_id % 100
        if "robot_type" in source and int(source["robot_type"]) != expected_type:
            raise ValueError(f"机器人类型与当前编号不匹配：{robot_id} 的类型应为 {expected_type}")
        return robot_id

    def _save_static_readings_locked(self, robot_id: int, readings: dict, source: dict) -> None:
        if readings.get("alive_state") == 2:
            self.remote_supply.cancel_heal_on_death(self, robot_id)
            self.dead_fixture_robots.add(robot_id)
        elif readings.get("alive_state") == 1 and robot_id in self.dead_fixture_robots:
            self._reset_life_fixtures_locked(robot_id)
        self.robot_static_status = readings
        self.robot_static_by_id[robot_id] = readings
        index = self.robot_ids.index(robot_id)
        # 旧 UDP 只接收能表示的值。编辑上限不改当前血量。
        level = readings.get("level")
        if "level" in source and level is not None and level <= self.LEGACY_ROBOT_LEVEL_MAX:
            self.global_unit_status["robot_level"][index] = level
        maximum = readings.get("max_health")
        if "max_health" in source and maximum is not None and 0 < maximum <= self.LEGACY_MAX_HP:
            self.global_unit_status["robot_max_hp"][index] = maximum

    def get_robot_static_status(self):
        with self.lock:
            self._sync_basic_robot_locked()
            return dict(self.robot_static_status)

    def set_robot_dynamic_status(self, payload=None) -> dict:
        """先校验全部编辑项，锁内复核局次和编号再写入。失败抛出 ValueError。"""
        source = dict(payload or {})
        updates = robot_readings.dynamic_updates(source)
        with self.lock:
            context = {
                "expected_round": self.game_status["current_round"],
                "expected_generation": self.event_context_generation,
                "robot_id": self.current_robot_id,
            }
            for key, expected in context.items():
                if key in source and (type(source[key]) is not int or source[key] != expected):
                    raise ValueError("局次或机器人已变化，请重新编辑动态状态")
            self._sync_basic_robot_locked()
            robot_readings.apply_updates(self.robot_dynamic_status, updates)
            index = self.robot_ids.index(self.current_robot_id)
            for key, column in robot_readings.DYNAMIC_COLUMNS.items():
                if updates.get(key) is not None:
                    self.global_unit_status[column][index] = updates[key]
            if updates.get("current_heat") is not None:
                self.global_unit_status["robot_heat_manual_hold"][index] = True
            self.log("Referee", f"Set RobotDynamicStatus: {self.robot_dynamic_status}")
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

    def set_robot_module_status(self, payload=None) -> dict:
        """模块表单整份替换，未填项保持未知。返回已保存副本。"""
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
            if "expected_robot_id" in source:
                expected_id = self._check_basic_uint(source["expected_robot_id"], "expected_robot_id")
                if expected_id != self.current_robot_id:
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

    def set_sentry_status_sync(self, posture_id=0, is_weakened=False, is_powered=False) -> None:
        """编辑演示姿态，不替换指挥席的独立下行样本。"""
        with self.lock:
            fields = {
                "posture_id": self._normalize_sentry_posture_id(posture_id),
                "is_weakened": bool(is_weakened),
                "is_powered": bool(is_powered),
            }
            self.sentry_status_sync = fields
            details = ", ".join(f"{key}={value}" for key, value in fields.items())
            self.log("Referee", f"Set SentryStatusSync: {details}")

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
            # Paho 回调线程不等回执。只有结果成功入队后才更新本地演示。
            enqueue(payload)
            self.last_sentry_ctrl_result = {"command_id": command_id, "result_code": result_code}
            self.log("Referee", f"已提交哨兵演示结果 command_id={command_id} result_code={result_code}")
            if result_code == 0:
                return self._apply_sentry_command_locked(command_id)

    def apply_sentry_command(self, command_id) -> dict:
        """按已定义的命令更新旧演示，返回本地效果，不代表裁判结果。"""
        with self.lock:
            return self._apply_sentry_command_locked(checked_sentry_ctrl_command_id(command_id))

    def _apply_sentry_command_locked(self, command_id: int) -> dict:
        effect = console_command_effect(command_id)
        posture_id = effect["posture_id"]
        message = f"Apply SentryCtrlCommand: command_id={command_id} name={effect['command_name']} "
        if posture_id is None:
            message += f"result_code={effect['result_code']}"
        else:
            # 旧演示只切换基础姿态，不能从请求推断实际强化或弱化。
            self.sentry_status_sync = {"posture_id": posture_id, "is_weakened": False, "is_powered": False}
            message += f"-> posture_id={posture_id}, is_weakened=False, is_powered=False"
        self.log("Referee", message)
        return effect

    def set_last_event_command(self, event_id=0, param="") -> None:
        """只保存事件草稿，发布结果由对应的通道记录。"""
        with self.lock:
            number = max(0, int(event_id or 0))
            text = str(param or "")
            self.last_event_command = {"event_id": number, "param": text}
            self.log("Referee", f"Set Event command draft: event_id={number}, param={text!r}")

    def submit_custom_byte_block(self, form, publish):
        """仅在发布成功后保存编辑内容。返回原始字节，None 表示省略字段，空字节表示显式空值。"""
        payload, saved = parse_console_block(form)
        with self.lock:
            self._check_sample_context_locked(form, "自定义数据")
            if not publish(payload):
                raise ValueError("MQTT 未连接或发布失败，未提交自定义字节块")
            size = len(payload) if payload is not None else None
            self.custom_byte_block_form = saved
            self.custom_byte_block_last = {"size": size, "hex": payload.hex(" ") if payload else ""}
            detail = "省略数据字段" if size is None else f"{size} 字节"
            self.log("Referee", f"CustomByteBlock 已提交给本机 MQTT，{detail}")
            return payload

    def pause_match(self, *, expected_round=None) -> None:
        self._set_paused(True, expected_round)

    def resume_match(self, *, expected_round=None) -> None:
        self._set_paused(False, expected_round)

    def _set_paused(self, paused: bool, expected_round) -> None:
        with self.lock:
            self._check_game_status_round_locked(expected_round)
            # 重复恢复不应重置下一次计时，暂停则始终停止本局时钟。
            if paused or self.game_status["is_paused"]:
                self.game_status["is_paused"] = paused
                self._restart_game_clock_locked()
            self.log("Referee", "比赛暂停" if paused else "比赛恢复")

    def end_match(self, winner, *, expected_round=None) -> None:
        """按主裁判明确给出的胜者结束本局。拒绝旧局次、重复结算和正在演示的时钟。"""
        if type(winner) is not int or winner not in (match_result.DRAW, match_result.RED, match_result.BLUE):
            raise ValueError("请选择平局、红方胜利或蓝方胜利")
        with self.lock:
            self._check_game_status_round_locked(expected_round)
            if self._match_simulation_clock_active:
                raise ValueError("请先停止一键赛事演示，再手动判定胜负")
            if self.game_status["game_result"] != self.RESULT_PENDING:
                raise ValueError("本局已有结算结果")
            self._settle_game_locked(winner, self.MANUAL_SETTLEMENT)

    def _robot_max_hp_locked(self, index) -> int:
        limits = self.global_unit_status.get("robot_max_hp", [])
        return int(limits[index]) if index < len(limits) else self._default_robot_max_hp

    def _edit_robot_hp_locked(self, index, value, *, relative=False, penalty=False) -> None:
        health = self.global_unit_status["robot_health"]
        if not 0 <= index < len(health):
            return
        before = health[index]
        if penalty:
            # 兼容旧工具的直接扣血，不按编辑框的血量上限重新裁剪。
            after = max(0, before - value)
            message = f"Penalty Robot {index}: -{value} HP"
        else:
            requested = int(before) + int(value) if relative else int(value)
            after = max(0, min(self._robot_max_hp_locked(index), requested))
            message = (
                f"Adjust Robot {index} HP: {before} -> {after} (delta={value})"
                if relative else f"Set Robot {index} HP: {before} -> {value}"
            )
        health[index] = after
        self.log("Referee", message)
        if before <= 0 < after and index < len(self.robot_ids):
            robot_id = self.robot_ids[index]
            if robot_id in self.respawn_ticks:
                self.robot_static_by_id[robot_id]["alive_state"] = 1
                self.robot_dynamic_by_id[robot_id]["current_health"] = after
                self._reset_life_fixtures_locked(robot_id)

        # 只有从存活变为零血才尝试读条。缺少击杀者身份，不能据此生成 Event 1。
        if before <= 0 or after > 0 or index >= len(self.robot_ids):
            return
        robot_id = self.robot_ids[index]
        if robot_id is not None and not self.respawn_info.get(robot_id, {}).get("is_pending", False):
            self._start_respawn(index)

    def set_robot_hp(self, robot_index, hp) -> None:
        """按数组下标设置血量，超出范围的下标不生效。"""
        with self.lock:
            self._edit_robot_hp_locked(robot_index, hp)

    def adjust_robot_hp(self, robot_index, delta) -> None:
        """按数组下标增加或扣减血量，限制到零和当前上限之间。"""
        with self.lock:
            self._edit_robot_hp_locked(robot_index, delta, relative=True)

    def apply_penalty(self, robot_index, damage) -> None:
        """仅执行旧工具的直接扣血。判罚计数由裁判警告入口处理。"""
        with self.lock:
            self._edit_robot_hp_locked(robot_index, damage, penalty=True)

    def _check_structure_context(self, team, expected_round, expected_robot_id, expected_generation, target="基地"):
        if team not in self.TEAM_NAMES:
            raise ValueError(f"请选择红方或蓝方{target}")
        if type(expected_round) is not int or expected_round != self.game_status["current_round"]:
            raise ValueError(f"请核对当前局次后重新提交{target}操作")
        if type(expected_robot_id) is not int or expected_robot_id != self.current_robot_id:
            raise ValueError(f"请核对当前机器人身份后重新提交{target}操作")
        if type(expected_generation) is not int or expected_generation != self.event_context_generation:
            raise ValueError(f"局次或机器人身份已变化，请核对后重新提交{target}操作")

    def clear_outpost_control(self, team, *, expected_round, expected_robot_id, expected_generation):
        """省略固定位置的阵地状态，不改前哨血量或停转状态。"""
        with self.lock:
            self._check_structure_context(team, expected_round, expected_robot_id, expected_generation, "前哨阵地")
            self.global_unit_status[f"{team}_outpost_control"] = None

    def set_outpost_control(self, team, control, *, expected_round, expected_robot_id, expected_generation):
        with self.lock:
            self._check_structure_context(team, expected_round, expected_robot_id, expected_generation, "前哨阵地")
            if control not in ("red_full", "red_temporary", "blue_temporary", "blue_full"):
                raise ValueError("请选择红方或蓝方对前哨阵地的完全控制或临时控制")
            self.global_unit_status[f"{team}_outpost_control"] = control

    def clear_base_control(self, team, *, expected_round, expected_robot_id, expected_generation):
        """只省略该阵地的周期字段。显式零仍属于未知编号。"""
        with self.lock:
            self._check_structure_context(team, expected_round, expected_robot_id, expected_generation)
            self.global_unit_status[f"{team}_base_control"] = None

    def set_base_control(self, team, control, *, expected_round, expected_robot_id, expected_generation):
        """基地阵地控制是独立周期读数，不产生护甲或受击事件。"""
        with self.lock:
            self._check_structure_context(team, expected_round, expected_robot_id, expected_generation)
            if type(control) is not int or control not in (1, 2):
                raise ValueError("基地阵地控制状态须为整数 1 或 2")
            self.global_unit_status[f"{team}_base_control"] = control

    def _notify_base_attacked_locked(self, team, notify_attacked) -> str:
        """事件 11 只通知己方，回调成功才开始冷却。"""
        if team != self._current_team_name():
            return "enemy_team"
        if notify_attacked is None:
            return "health_only"
        previous = self.last_base_attack_by_team.get(team)
        if previous is not None and time.monotonic() - previous < self.BASE_ATTACK_COOLDOWN_SEC:
            return "cooldown"
        notify_attacked(self.game_status["current_round"])
        self.last_base_attack_by_team[team] = time.monotonic()
        self.log_event_publish(11)
        return "published"

    def notify_base_attacked(self, team, *, expected_round, expected_robot_id, expected_generation, notify_attacked):
        with self.lock:
            self._check_structure_context(team, expected_round, expected_robot_id, expected_generation)
            return self._notify_base_attacked_locked(team, notify_attacked)

    def update_base_health(
        self, team, value, *, relative, expected_round, expected_robot_id, expected_generation, notify_attacked=None,
    ) -> str:
        """提交基地血量并返回通知结果。拒绝发布时不扣血，冷却期间仍允许编辑。"""
        with self.lock:
            self._check_structure_context(team, expected_round, expected_robot_id, expected_generation)
            if type(value) is not int:
                raise ValueError("基地血量和增减值须为整数")
            key = f"{team}_base_health"
            previous_hp = self.global_unit_status[key]
            hp = self._clamp(previous_hp + value if relative else value, 0, self.BASE_HP_MAX)
            destroyed_in_battle = previous_hp > 0 and hp == 0 and self.game_status["current_stage"] == self.BATTLE_STAGE
            if destroyed_in_battle and self._match_simulation_clock_active:
                raise ValueError("请先停止一键赛事演示，再提交基地摧毁")
            outcome = "unchanged"
            if hp < previous_hp:
                outcome = self._notify_base_attacked_locked(team, notify_attacked)
            self._write_base_field_locked(team, "health", hp)
            self.log("Referee", f"Base HP ({team}): {previous_hp} -> {hp}")
            if destroyed_in_battle:
                self._settle_from_state_locked()
            return outcome

    def _check_outpost_edit_locked(self, team, expected_round, expected_generation) -> int:
        if team not in self.TEAM_NAMES:
            raise ValueError("请选择红方或蓝方前哨站")
        current_round = self.game_status["current_round"]
        if expected_round is not None and (type(expected_round) is not int or expected_round != current_round):
            raise ValueError("局次已变化，请核对后重新修改前哨站血量")
        if expected_generation is not None and (
            type(expected_generation) is not int or expected_generation != self.event_context_generation
        ):
            raise ValueError("局次或机器人身份已变化，请重新修改前哨站血量")
        return current_round

    def _outpost_hp(self, previous_hp, value, relative) -> int:
        if not relative:
            return self._check_basic_uint(value, "前哨站血量", self.OUTPOST_HP_MAX)
        if type(value) is not int:
            raise ValueError("前哨站血量增减值须为整数")
        return max(0, min(self.OUTPOST_HP_MAX, previous_hp + value))

    def _write_outpost_hp_locked(self, team, previous_hp, hp, destroyed) -> None:
        units = self.global_unit_status
        status_key = f"{team}_outpost_status"
        if destroyed:
            units[status_key] = simulation_frame.OUTPOST_DESTROYED
            self.stopped_outposts.add(team)
            self.pending_outpost_stops.pop(team, None)
        elif previous_hp == 0 and hp > 0:
            # 编辑恢复血量不能撤销本局已发生的停转。
            units[status_key] = (
                simulation_frame.OUTPOST_STOPPED if team in self.stopped_outposts else simulation_frame.OUTPOST_ACTIVE
            )
        units[f"{team}_outpost_health"] = hp
        units[f"{team}_outpost_destroyed"] = hp == 0
        if team == "red":
            units["outpost_health"] = hp
            units["outpost_status"] = units[status_key]

    def update_outpost_health(
        self, team, value, *, relative, expected_round, notify_destroyed, expected_generation=None,
    ) -> bool:
        """返回本次是否从存活转为摧毁。仅在通知成功后写入状态，保留失败时重试的条件。"""
        with self.lock:
            current_round = self._check_outpost_edit_locked(team, expected_round, expected_generation)
            previous_hp = self.global_unit_status[f"{team}_outpost_health"]
            hp = self._outpost_hp(previous_hp, value, relative)
            destroyed = previous_hp > 0 and hp == 0
            if destroyed:
                param = self.OUTPOST_IDS[team]
                notify_destroyed(param, current_round)
                self.event_queue.append({"id": 2, "param": param})  # 旧 UDP 工具队列。
            self._write_outpost_hp_locked(team, previous_hp, hp, destroyed)
            self.log("Referee", f"Outpost HP ({team}): {previous_hp} -> {hp}")
            return destroyed

    def _apply_outpost_stop_locked(self, team, expected_round, notify_stopped):
        """返回通知结果和是否需要写回状态。已有待发通知对应的停转已由演示帧写入。"""
        opponent = team != self._current_team_name()
        if opponent and team in self.pending_outpost_stops:
            self._send_pending_stop_locked(team, expected_round, notify_stopped)
            return "published", False
        units = self.global_unit_status
        if (
            units[f"{team}_outpost_health"] == 0
            or units[f"{team}_outpost_status"] >= simulation_frame.OUTPOST_DESTROYED
        ):
            raise ValueError("前哨站已被摧毁，无法设置停转")
        if team in self.stopped_outposts:
            return "already_stopped", False
        if opponent:
            notify_stopped(expected_round)
        self.stopped_outposts.add(team)
        return ("published" if opponent else "own_team"), True

    def update_outpost_status(
        self, team, status, *, expected_round, expected_robot_id, notify_stopped,
    ) -> str:
        """编辑装甲状态，事件 12 仅通知对方前哨站停转，不改阵地控制。"""
        with self.lock:
            if team not in self.TEAM_NAMES:
                raise ValueError("请选择红方或蓝方前哨站")
            if type(expected_round) is not int or expected_round != self.game_status["current_round"]:
                raise ValueError("请核对当前局次后重新设置前哨站")
            if type(expected_robot_id) is not int or expected_robot_id != self.current_robot_id:
                raise ValueError("请核对当前机器人身份后重新设置前哨站")
            status = self._check_basic_uint(status, "前哨站模拟状态", 5)
            result = "updated"
            if status == simulation_frame.OUTPOST_STOPPED:
                result, write_status = self._apply_outpost_stop_locked(team, expected_round, notify_stopped)
                if not write_status:
                    return result
            elif status <= simulation_frame.OUTPOST_ACTIVE and team in self.stopped_outposts:
                raise ValueError("前哨站已停转，当局不能恢复旋转")
            self.global_unit_status[f"{team}_outpost_status"] = status
            if team == "red":
                self.global_unit_status["outpost_status"] = status
            self.log("Referee", f"Set Outpost Status ({team}): {status} ({result})")
            return result

    def _send_pending_stop_locked(self, team, current_round, notify_stopped) -> None:
        notify_stopped(current_round)
        del self.pending_outpost_stops[team]

    def publish_pending_outpost_stop(self, team, ticket, notify_stopped) -> bool:
        """换局或手动提交后旧凭据失效，只有成功发送本次对方停转才返回 True。"""
        with self.lock:
            if self.pending_outpost_stops.get(team) is not ticket or team == self._current_team_name():
                return False
            self._send_pending_stop_locked(team, self.game_status["current_round"], notify_stopped)
            return True

    def set_score(self, team, score, *, expected_round=None) -> None:
        score = self._check_basic_uint(score, "比分", self.SCORE_MAX)
        self._edit_score(team, score, relative=False, expected_round=expected_round)

    def adjust_score(self, team, delta, *, expected_round=None) -> None:
        if type(delta) is not int:
            raise ValueError("比分增减值必须是整数")
        self._edit_score(team, delta, relative=True, expected_round=expected_round)

    def _edit_score(self, team, value, *, relative, expected_round) -> None:
        with self.lock:
            self._check_game_status_round_locked(expected_round)
            team_name = self._normalize_team(team)
            key = f"{team_name}_score"
            before = self.game_status.get(key, 0)
            requested = before + int(value) if relative else value
            after = self._clamp(requested, self.SCORE_MIN, self.SCORE_MAX)
            self.game_status[key] = after
            action = "Adjust" if relative else "Set"
            detail = f" (delta={value})" if relative else ""
            self.log("Referee", f"{action} {team_name.capitalize()} Score: {before} -> {after}{detail}")

    def set_economy(self, team, economy) -> None:
        """只设置当前金币，不通过累计金币推算消费，也不回写累计值。"""
        value = int(economy)
        if value != economy or not self.ECONOMY_MIN <= value <= self.ECONOMY_MAX:
            raise ValueError("当前经济必须是 uint32 范围内的整数")
        self._edit_economy(team, value, relative=False)

    def adjust_economy(self, team, delta) -> None:
        """按整数增减当前金币，结果限制在 uint32 范围内。"""
        self._edit_economy(team, delta, relative=True)

    def _edit_economy(self, team, value, *, relative) -> None:
        with self.lock:
            team_name = self._normalize_team(team)
            key = f"{team_name}_economy"
            before = self.global_logistics_status.get(key, 0)
            if relative:
                value = self._clamp(before + int(value), self.ECONOMY_MIN, self.ECONOMY_MAX)
            self.global_logistics_status[key] = value
            if not relative:
                self.log("Referee", f"Set {team_name.capitalize()} Economy: {before} -> {value}")

    def _clear_edited_round_locked(self) -> None:
        """手动改局只清本局样本，保留比分和经济。旧装甲开启状态不能抑制下局首条通知。"""
        self.event_context_generation += 1
        self._reset_positions_locked()
        self.robot_path_preview = empty_preview()
        self._reset_console_samples_locked()
        self.last_base_attack_by_team.clear()
        self._reset_penalties_locked()
        self._reset_game_settlement_locked()
        self.global_unit_status.update(self._create_base_opening_state())
        for team in self.TEAM_NAMES:
            self.global_logistics_status[f"{team}_total_damage"] = 0
            self.global_unit_status[f"{team}_base_status"] = 0
        self.global_unit_status["base_status"] = 0
        self._reset_outposts_locked()
        self._reset_life_fixtures_locked()
        self._clear_mechanism_samples_locked()
        self._reset_rune_states()
        self._reset_request_context_locked()
        self._reset_performance_samples_locked()
        self._reset_seat_samples_locked()

    def set_round_config(self, total_rounds=None, current_round=None) -> None:
        """调整模拟器赛制。只改总局数时，将当前局限制在新的范围内。"""
        with self.lock:
            previous_round = int(self.game_status.get("current_round", 1))
            previous_total = int(self.game_status.get("total_rounds", 3))
            next_total = previous_total
            if total_rounds is not None:
                next_total = max(1, min(self.CONSOLE_MAX_ROUNDS, int(total_rounds)))
                self.game_status["total_rounds"] = next_total

            requested = previous_round if current_round is None else int(current_round)
            next_round = max(1, min(requested, next_total))
            if next_round != previous_round:
                self._clear_edited_round_locked()
            self.game_status["current_round"] = next_round
            self.log(
                "Referee",
                f"Set RoundConfig: current_round {previous_round} -> {next_round}, "
                f"total_rounds {previous_total} -> {next_total}",
            )

    def _set_console_countdown_locked(self, remaining_seconds: int) -> None:
        # 仅手动调比赛时钟才反推已过秒数。直接编辑 GameStatus 时两个字段互相独立。
        self.game_status["stage_countdown_sec"] = remaining_seconds
        if int(self.game_status.get("current_stage", 0)) == self.BATTLE_STAGE:
            duration_seconds = self.STAGE_SECONDS[self.BATTLE_STAGE]
            self.game_status["stage_elapsed_sec"] = max(0, duration_seconds - remaining_seconds)

    def set_match_stage(self, stage, countdown_sec=None, *, expected_round=None) -> None:
        next_stage = self._check_basic_uint(stage, "比赛阶段", self.SETTLEMENT_STAGE)
        remaining_seconds = (
            self._stage_default_countdown(next_stage)
            if countdown_sec is None
            else self._check_basic_uint(countdown_sec, "阶段剩余秒数", self.GAME_SECONDS_MAX)
        )
        with self.lock:
            self._check_game_status_round_locked(expected_round)
            previous_stage = int(self.game_status.get("current_stage", 0))
            self.game_status.update(current_stage=next_stage, is_paused=False, stage_elapsed_sec=0)
            self._set_console_countdown_locked(remaining_seconds)
            self._restart_game_clock_locked()

            self.log(
                "Referee",
                f"Set MatchStage: {previous_stage} -> {next_stage}, countdown={remaining_seconds}",
            )

    def _check_game_status_round_locked(self, expected_round):
        if expected_round is not None and (
            type(expected_round) is not int or expected_round != self.game_status["current_round"]
        ):
            raise ValueError("比赛局次已变化，请核对后重新设置")

    def _game_status_fields(self, payload) -> dict:
        """协议样本允许有符号秒数。缺少字段保留原值，显式零值照常写入。"""
        updates = {}
        if "current_stage" in payload:
            updates["current_stage"] = self._check_basic_uint(payload["current_stage"], "比赛阶段", self.SETTLEMENT_STAGE)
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
        return updates

    def set_base_game_status(self, payload) -> None:
        """先校验完整输入，再在状态锁内核对局次并覆盖指定字段。"""
        updates = self._game_status_fields(payload)
        with self.lock:
            if "expected_generation" in payload:
                self._check_scenario_request_locked(payload.get("expected_round"), payload["expected_generation"])
            else:
                self._check_game_status_round_locked(payload.get("expected_round"))
            if any(self.game_status[key] != value for key, value in updates.items()):
                self.game_status.update(updates)
                self._restart_game_clock_locked()
            self.log("Referee", "Set RM27 base GameStatus fixture")

    @staticmethod
    def _check_team_count(value):
        if type(value) is not int or not -2147483648 <= value <= 2147483647:
            raise ValueError("全局剩余累计发弹量必须是 -2147483648 到 2147483647 的整数")
        return value

    def _basic_robot_fields(self, payload) -> dict:
        # 全队累计弹量是 int32，和机器人动态读数中的 uint32 剩余允许发弹量分开。
        updates = {}
        if "health" in payload:
            updates["robot_health"] = self._check_basic_uint(payload["health"], "当前血量")
        if "bullets" in payload:
            updates["robot_bullets"] = self._check_team_count(payload["bullets"])
        if "heat" in payload:
            updates["robot_heat"] = self._check_status_float32(payload["heat"], "当前热量")
        if "fire_rate" in payload:
            updates["robot_fire_rate"] = self._check_status_float32(payload["fire_rate"], "上一次弹丸射速")
        return updates

    def set_basic_robot_values(self, robot_index, payload) -> None:
        """只编辑指定下标的协议读数，不触发工具的阵亡、复活或自动散热。"""
        if "fire_rate" in payload and (
            type(robot_index) is not int
            or type(payload.get("expected_round")) is not int
            or type(payload.get("expected_generation")) is not int
        ):
            raise ValueError("请核对机器人和局次后重新编辑射速")
        index = int(robot_index)
        if not 0 <= index < len(self.robot_ids):
            raise ValueError("机器人索引不存在")
        updates = self._basic_robot_fields(payload)
        with self.lock:
            self._check_game_status_round_locked(payload.get("expected_round"))
            generation = payload.get("expected_generation", self.event_context_generation)
            if type(generation) is not int or generation != self.event_context_generation:
                raise ValueError("局次或机器人已变化，请重新编辑全队数据")
            for key, value in updates.items():
                self.global_unit_status[key][index] = value
            if "robot_heat" in updates:
                self.global_unit_status["robot_heat_manual_hold"][index] = True
            self._sync_basic_robot_locked()

    def set_settlement_totals(self, payload):
        """面板读数独立于累计总伤害，结算后冻结本局判定依据。"""
        updates = {
            key: self._check_basic_uint(payload[key], label)
            for key, label in self.SETTLEMENT_TOTALS.items() if key in payload
        }
        with self.lock:
            self._check_game_status_round_locked(payload.get("expected_round"))
            generation = payload.get("expected_generation", self.event_context_generation)
            if type(generation) is not int or generation != self.event_context_generation:
                raise ValueError("局次或机器人已变化，请重新编辑判定数据")
            if self.game_status["current_stage"] == self.SETTLEMENT_STAGE:
                raise ValueError("结算阶段不能修改本局判定数据")
            self.global_unit_status.update(updates)

    def _checked_total_economy(self, value) -> int:
        # 网页可传十进制文本。直接解析整数，避免超过 2^53 后丢失个位。
        try:
            if type(value) not in (int, str):
                raise ValueError
            return self._check_basic_uint(value, "累计总经济", self.TOTAL_ECONOMY_MAX)
        except ValueError as error:
            raise ValueError(f"累计总经济必须是 0～{self.TOTAL_ECONOMY_MAX} 的十进制整数") from error

    def _checked_total_damage(self, team, value):
        if team not in self.TEAM_NAMES:
            raise ValueError("累计总伤害须指定红方或蓝方")
        if type(value) not in (int, str):
            raise ValueError("累计总伤害必须是 0～4294967295 的整数，留空表示省略")
        # 空文本主动省略，调用方没有提供字段时才沿用原值。
        return None if value == "" else self._check_basic_uint(value, "累计总伤害")

    def _logistics_fields(self, team, total_economy_obtained, total_damage, tech_level, encryption_level) -> dict:
        updates = {}
        if total_economy_obtained is not None:
            updates["total_economy_obtained"] = self._checked_total_economy(total_economy_obtained)
        for key, name, value in (
            ("tech_level", "科技等级", tech_level),
            ("encryption_level", "加密等级", encryption_level),
        ):
            if value is not None:
                updates[key] = self._check_basic_uint(value, name)
        if total_damage is not None:
            updates["total_damage"] = self._checked_total_damage(team, total_damage)
        return updates

    def set_logistics_protocol_state(
        self,
        team="red",
        total_economy_obtained=None,
        total_damage=None,
        tech_level=None,
        encryption_level=None,
        *,
        expected_round=None,
        expected_generation=None,
    ) -> None:
        """先校验所有输入再按阵营写入。未指定的后勤读数保持原值。"""
        updates = self._logistics_fields(team, total_economy_obtained, total_damage, tech_level, encryption_level)
        with self.lock:
            self._check_game_status_round_locked(expected_round)
            if expected_generation is not None and (
                type(expected_generation) is not int or expected_generation != self.event_context_generation
            ):
                raise ValueError("局次或机器人已变化，请重新编辑协议字段")
            team_name = self._normalize_team(team)
            for key, value in updates.items():
                self.global_logistics_status[f"{team_name}_{key}"] = value
            if updates:
                details = ", ".join(f"{key}={value}" for key, value in updates.items())
                self.log("Referee", f"Set {team_name.upper()} logistics protocol fields: {details}")

    def set_stage_countdown(self, seconds, *, expected_round=None) -> None:
        next_value = self._check_basic_uint(seconds, "阶段剩余秒数", self.GAME_SECONDS_MAX)
        with self.lock:
            self._check_game_status_round_locked(expected_round)
            previous = int(self.game_status.get("stage_countdown_sec", 0))
            self._set_console_countdown_locked(next_value)
            self._restart_game_clock_locked()

            self.log("Referee", f"Set Stage Countdown: {previous} -> {next_value}")

    def _write_base_field_locked(self, team, field, value) -> None:
        self.global_unit_status[f"{team}_base_{field}"] = value
        if team == "red":
            # 旧工具的无阵营字段固定镜像红方，不随当前席位切换。
            self.global_unit_status[f"base_{field}"] = value

    def _base_open_notice_locked(self, team, status, expected_round, notify_opened) -> str:
        if status != self.BASE_ARMOR_OPEN:
            return "updated"
        if self.global_unit_status[f"{team}_base_status"] == self.BASE_ARMOR_OPEN:
            return "already_open"
        if team == self._current_team_name():
            return "own_team"
        # 事件 13 仅针对对方基地首次切入展开状态，回调失败时保留旧读数。
        notify_opened(expected_round)
        return "published"

    def set_base_protocol_state(
        self, team, status, shield, *, expected_round, expected_robot_id, notify_opened, expected_generation,
    ) -> str:
        """更新基地护甲。旧工具的护盾数值只留在网页，不覆盖阵地控制方。"""
        with self.lock:
            self._check_structure_context(team, expected_round, expected_robot_id, expected_generation)
            if status is not None and type(status) is not int:
                raise ValueError("基地模拟状态须为 0、1 或 2 的整数")
            if shield is not None and type(shield) is not int:
                raise ValueError("基地护盾模拟值须为整数")
            status_value = None if status is None else self._check_basic_uint(status, "基地模拟状态", self.BASE_ARMOR_OPEN)
            shield_value = None if shield is None else self._check_basic_uint(shield, "基地护盾模拟值")
            result = self._base_open_notice_locked(team, status_value, expected_round, notify_opened)
            updates = []
            for field, value in (("status", status_value), ("shield", shield_value)):
                if value is not None:
                    self._write_base_field_locked(team, field, value)
                    updates.append(f"{field}={value}")
            if updates:
                self.log("Referee", f"Set {team.upper()} base protocol fields: {', '.join(updates)}")
            return result

    def start_air_support(self, team, mode="free", duration_sec=None) -> None:
        """旧面板开启支援。duration_sec 为缺省时长，省略则沿用上一设置。"""
        with self.lock:
            team = self._normalize_team(team)
            support = self.air_support
            legacy_role_state.start(support, team, mode, duration_sec)
            self.log(
                "Referee",
                f"Air support started: team={team}, mode={support[f'{team}_mode']}, "
                f"default={support[f'{team}_default_time']}, left={support[f'{team}_left_time']}, "
                f"cost={support[f'{team}_cost_coins']}",
            )

    def stop_air_support(self, team=None) -> None:
        with self.lock:
            target = None if team is None else self._normalize_team(team)
            stopped = legacy_role_state.stop(self.air_support, target)
            if stopped is not None:
                self.log("Referee", f"Air support stopped: team={stopped}")

    def set_air_support_duration(self, team="red", duration_sec=simulation_frame.DEMO_SUPPORT_SECONDS) -> None:
        """同时更新旧工具的缺省秒数和剩余秒数。"""
        with self.lock:
            team = self._normalize_team(team)
            seconds = max(0, int(duration_sec))
            self.air_support[f"{team}_default_time"] = seconds
            self.air_support[f"{team}_left_time"] = seconds
            self.air_support["last_command_team"] = team
            self.log("Referee", f"Set air support default duration: team={team}, duration={seconds}")

    def set_air_support_status_sync(
        self, team="red", airsupport_status=None, left_time=None, cost_coins=None,
        is_being_targeted=None, shooter_status=None,
    ) -> None:
        """只填写旧面板读数。left_time 单位为秒，cost_coins 是演示累计金币。"""
        inputs = {
            "status": airsupport_status,
            "left_time": left_time,
            "cost_coins": cost_coins,
            "is_being_targeted": is_being_targeted,
            "shooter_status": shooter_status,
        }
        with self.lock:
            team = self._normalize_team(team)
            fields = legacy_role_state.edit(self.air_support, team, inputs)
            details = ", ".join(f"{name}={value}" for name, value in fields.items())
            self.log("Referee", f"Set AirSupportStatusSync: team={team}, {details}")

    def reset_air_support_cost(self, team="red") -> None:
        with self.lock:
            team = self._normalize_team(team)
            self.air_support[f"{team}_cost_coins"] = 0
            self.air_support["last_command_team"] = team
            self.log("Referee", f"Reset air support cost: team={team}")

    def get_air_support_status(self) -> dict:
        with self.lock:
            return dict(self.air_support)

    def counter_air_support(self, team) -> bool:
        """返回操作后发射机构是否仍被反制。"""
        with self.lock:
            team = self._normalize_team(team)
            disabled = legacy_role_state.counter(self.air_support, team)
            action = "countered" if disabled else "restored"
            shooter = self.air_support[f"{team}_shooter_status"]
            self.log(
                "Referee",
                f"Air support {action}: team={team}, shooter_status={shooter}, is_being_targeted={int(disabled)}",
            )
            return disabled

    def rune_request_context(self, team):
        """等待前读取，写入时在锁内复核本次机关操作是否仍有效。"""
        return self._rune_generation, self._rune_edits[team]

    def _record_rune_action_locked(self, team):
        # 修改灯臂或环数仍是同一次尝试。开始、重置或提交结果才使旧尝试失效。
        self._rune_edits[team] += 1
        self._rune_actions[team] = self._rune_edits[team]

    def _matches_rune_clock_locked(self, team, snapshot, scene) -> bool:
        if self._rune_scenario is None:
            return True
        # 等待回执时可能已经超时或切换了机关类别。
        readings = snapshot.get("refereeInfoByTeam")
        reading = readings.get(team) if isinstance(readings, dict) else None
        return (
            isinstance(reading, dict)
            and scene.get("rune_type") == self._rune_scenario.rune_type
            and reading.get("rune_status") == self._rune_scenario.status(team)
        )

    def submit_rune_sample(self, snapshot, enqueue):
        """允许同次尝试的过程读数稍有延迟。旧局次、席位、场景或尝试返回 False。"""
        with self.lock:
            scene = snapshot.get("runeScenario")
            if (
                snapshot["currentRobotId"] != self.current_robot_id
                or snapshot["gameStatus"]["current_round"] != self.game_status["current_round"]
                or not isinstance(scene, dict)
                or scene.get("generation") != self._rune_generation
            ):
                return False
            team = self._current_team_name()
            if snapshot.get("_runeAction") != self._rune_actions[team]:
                return False
            if not self._matches_rune_clock_locked(team, snapshot, scene):
                return False
            return enqueue()

    def _clear_rune_scenario_locked(self):
        self._rune_scenario = None
        self._scenario_team = "red"
        self._rune_generation = uuid4().hex

    def _sync_rune_clock_locked(self) -> None:
        if self._rune_scenario is None:
            return
        status = self.game_status
        if status["current_stage"] != self.BATTLE_STAGE or self._match_simulation_clock_active:
            self._clear_rune_scenario_locked()
            return
        elapsed_seconds = status["stage_elapsed_sec"]
        if type(elapsed_seconds) is not int or not 0 <= elapsed_seconds <= self.GAME_SECONDS_MAX:
            # GameStatus 允许负秒。原报文照常保留，隔离场景不能再推算机会。
            self._rune_scenario = RuneScenario()
            return
        self._rune_scenario.advance(status["current_round"], elapsed_seconds)

    def _check_scenario_request_locked(self, expected_round, expected_generation) -> None:
        if (
            type(expected_round) is not int or expected_round != self.game_status["current_round"]
            or not isinstance(expected_generation, str) or expected_generation != self._rune_generation
        ):
            raise ValueError("局次或机关场景已变化，请核对后重试")

    def begin_rune_scenario(self, *, expected_round, expected_generation):
        """从明确开局建立隔离场景，不覆盖手动读数。"""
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

    @staticmethod
    def _rune_start_error(scene, team, rune_type) -> str:
        status = scene.status(team)
        if status is None:
            return "机关状态未知，请退出后从新开局重新验证"
        if rune_type != scene.rune_type:
            return "机关时段已变化，请重新选择"
        if status != INACTIVE:
            return "该方机关正在激活或已激活"
        return "该方本阶段的机关机会已耗尽"

    def start_scenario_rune(self, rune_type, team, *, expected_round, expected_generation) -> None:
        """核对场景后开始一次激活。失败时保留当前操作方并报告原因。"""
        with self.lock:
            self._check_scenario_request_locked(expected_round, expected_generation)
            scene = self._rune_scenario
            if scene is None:
                raise ValueError("请先开启机关场景")
            if not scene.start(team, rune_type, expected_round):
                raise ValueError(self._rune_start_error(scene, team, rune_type))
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
        elif reading["rune_status"] == ACTIVATING:
            reading["last_rune_activation"] = self._rune_type_label(scene.rune_type)
        return reading

    def _check_manual_rune_locked(self, expected_round, expected_generation):
        if self._rune_scenario is not None:
            raise ValueError("请先退出隔离机关场景，再编辑手动样本")
        if expected_generation is not None and expected_generation != self._rune_generation:
            raise ValueError("机关场景已变化，请重新核对手动样本")
        if expected_round is not None and (
            type(expected_round) is not int or self.game_status["current_round"] != expected_round
        ):
            raise ValueError("局次已变化，请重新填写机关数据")

    def _change_manual_rune_locked(self, team, label, status) -> None:
        """切换状态清理过程读数，成功成绩单独通过事件 3 提交。"""
        action, suffix = {
            INACTIVE: ("reset", "_reset"),
            ACTIVATING: ("requested", ""),
            ACTIVE: ("finished", "_finished"),
        }[status]
        reading = self.referee_info_by_team.setdefault(team, self._create_rune_state())
        previous = int(reading.get("rune_status", INACTIVE))
        reading.pop("average_rings_text", None)
        reading.update(
            rune_status=status,
            activated_arms=0,
            average_rings=0,
            last_rune_activation=label + suffix,
        )
        self._record_rune_action_locked(team)
        self.log("Referee", f"{team.upper()} rune activation {action}: type={label}, status {previous} -> {status}")
        self.active_rune_team = team
        self.referee_info = dict(reading)

    def activate_rune(
        self, rune_type=None, team="red", *, expected_round=None, expected_generation=None, expected_request=None,
    ) -> None:
        """手动样本进入正在激活。新请求不能代替显式重置，也不能丢弃待补发通知。"""
        with self.lock:
            self._check_manual_rune_locked(expected_round, expected_generation)
            team = self._normalize_team(team)
            if expected_request is not None and expected_request != self.rune_request_context(team):
                raise ValueError("局次、场景或本方样本已变化，忽略旧机关请求")
            if team in self.pending_rune_results:
                raise ValueError("请先按原值补发机关激活通知，或明确重置该方机关")
            self._change_manual_rune_locked(team, self._rune_type_label(rune_type), ACTIVATING)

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
            if rune_status["rune_status"] != ACTIVATING or rune_status["last_rune_activation"] != LARGE_RUNE:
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

    def _checked_rune_finish(self, reading, rune_type) -> str:
        raw_type = str(rune_type).strip().lower()
        param = {"small": "1", "large": "2", "big": "2"}.get(raw_type, raw_type)
        if param not in ("1", "2"):
            raise ValueError("请指定小能量机关或大能量机关")
        previous = int(reading.get("rune_status", INACTIVE))
        if previous == ACTIVE:
            raise ValueError("机关已处于已激活状态")
        if previous == ACTIVATING and reading["last_rune_activation"] != self._rune_type_label(param):
            raise ValueError("选择的机关与正在激活的机关不一致")
        if param == "2" and previous != ACTIVATING:
            raise ValueError("请先开始激活大能量机关")
        return param

    def _submit_rune_result_locked(self, team, arms, rings, publish) -> None:
        arm_count, average = rune_metrics(arms, rings, completed=True)
        result = f"{arm_count},{rings}"
        pending = self._check_pending_rune_result(team, result)
        if not publish or pending is not None:
            return
        try:
            publish(3, result)
        except ValueError as error:
            raise ValueError(f"成绩未提交（事件 3），激活通知未发送（事件 4），可修改成绩后重试：{error}") from error

        # 先保存原始环数字符串。若下一条失败，只允许按相同成绩补发事件 4。
        self.pending_rune_results[team] = result
        self._record_rune_action_locked(team)
        reading = self.referee_info_by_team[team]
        reading.update(activated_arms=arm_count, average_rings=average, average_rings_text=str(rings))
        if self.active_rune_team == team:
            self.referee_info = dict(reading)

    def _notify_rune_activation_locked(self, team, param, publish) -> None:
        if not publish:
            return
        try:
            publish(4, param)
        except ValueError as error:
            pending = self.pending_rune_results.get(team)
            if pending is None:
                raise
            raise ValueError(f"事件 3 已提交，事件 4 未提交，请按原值重试（{pending}）：{error}") from error

    def finish_activate_rune(
        self, rune_type, team, *, expected_round=None, expected_generation=None, arms=None, rings=None, publish=None,
    ) -> None:
        """大机关先提交成绩，再通知激活。回调抛出 ValueError 时保留已成功的步骤。"""
        with self.lock:
            self._check_manual_rune_locked(expected_round, expected_generation)
            team = self._normalize_team(team)
            param = self._checked_rune_finish(self.referee_info_by_team[team], rune_type)
            if param == "2":
                self._submit_rune_result_locked(team, arms, rings, publish)
            self._notify_rune_activation_locked(team, param, publish)
            self.pending_rune_results.pop(team, None)
            self._change_manual_rune_locked(team, self._rune_type_label(param), ACTIVE)

    def reset_activate_rune(self, rune_type=None, team="red", *, expected_round=None, expected_generation=None) -> None:
        """明确重置一方机关，同时放弃该方待补发通知。"""
        with self.lock:
            self._check_manual_rune_locked(expected_round, expected_generation)
            team = self._normalize_team(team)
            self.pending_rune_results.pop(team, None)
            self._change_manual_rune_locked(team, self._rune_type_label(rune_type), INACTIVE)

    def get_rune_status(self, team=None):
        with self.lock:
            selected = self._scenario_team if self._rune_scenario else self.active_rune_team
            return self._rune_reading_locked(self._normalize_team(team or selected))

    def get_events(self):
        with self.lock:
            events = list(self.event_queue)
            self.event_queue.clear()
            return events

    def get_penalty_events(self):
        with self.lock:
            penalties = self.penalty_events
            self.penalty_events = []
            return penalties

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

    def _write_detail_level_locked(self, index, level) -> None:
        levels = self.global_unit_status["robot_level"]
        if level == levels[index]:
            return
        levels[index] = level
        if index < len(self.robot_ids):
            self.robot_static_by_id[self.robot_ids[index]]["level"] = level

    def set_robot_detail(
        self, robot_index, level, heat, power, fire_rate=_NOT_PROVIDED, bullets=_NOT_PROVIDED, hold_heat=False,
    ) -> None:
        """按工具下标编辑详情。功率单位 W，最近一次弹丸射速单位 m/s，未传射速保留原值。"""
        with self.lock:
            units = self.global_unit_status
            if not 0 <= robot_index < len(units["robot_health"]):
                return
            if fire_rate is _NOT_PROVIDED:
                fire_rate = units["robot_fire_rate"][robot_index]
            else:
                fire_rate = self._check_status_float32(fire_rate, "上一次弹丸射速")
            power = int(power)
            level = self._check_basic_uint(level, "当前等级", self.LEGACY_ROBOT_LEVEL_MAX)
            heat = self._check_status_float32(heat, "当前热量")
            if bullets is not _NOT_PROVIDED:
                self._check_team_count(bullets)
            self._write_detail_level_locked(robot_index, level)
            units["robot_heat"][robot_index] = heat
            if robot_index < len(units["robot_heat_manual_hold"]):
                units["robot_heat_manual_hold"][robot_index] = bool(hold_heat)
            units["robot_power"][robot_index] = power
            units["robot_fire_rate"][robot_index] = fire_rate
            # P-002 全队读数未传时保留原值。
            if bullets is not _NOT_PROVIDED:
                units["robot_bullets"][robot_index] = bullets
            self.log(
                "Referee",
                f"Set Robot {robot_index} Detail: Lvl{level} Heat{heat} HoldHeat{bool(hold_heat)} "
                f"Pwr{power} FireRate{fire_rate} Bullets{units['robot_bullets'][robot_index]}",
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
    ) -> None:
        """编辑旧面板读数，两个剩余时间均为秒。保留旧 status 别名，不写入重装下行样本。"""
        fields = {
            "maximum_difficulty_level": maximum_difficulty_level,
            "basic_state": basic_state if basic_state is not None else status,
            "putin_state": putin_state,
            "move_state": move_state,
            "rotate_state": rotate_state,
            "enemy_core_status": enemy_core_status,
            "remain_time_all": remain_time_all,
            "remain_time_step": remain_time_step,
        }
        with self.lock:
            readings = self.tech_core_motion_state
            for key, value in fields.items():
                if value is None:
                    continue
                readings[key] = max(0, int(value))
                if key == "basic_state":
                    readings["status"] = readings[key]
            self.log(
                "Referee",
                f"Set TechCoreMotionStateSync: max={readings['maximum_difficulty_level']} "
                f"basic={readings['basic_state']} putin={readings['putin_state']} "
                f"move={readings['move_state']} rotate={readings['rotate_state']} "
                f"enemy={readings['enemy_core_status']} remain_all={readings['remain_time_all']} "
                f"remain_step={readings['remain_time_step']}",
            )

    def log_event_publish(self, event_id, param=""):
        self.log(
            "Referee",
            f"Publish Event: event_id={int(event_id)}, param={str(param)}",
        )

    def get_deploy_mode_status(self, team=None):
        with self.lock:
            team_name = self._normalize_team(team or self._current_team_name())
            return int(self.deploy_mode_status_by_team.get(team_name, 0))

    def set_deploy_mode_status(self, status, team=None) -> None:
        """旧英雄面板按队保存展开状态，单值栏始终跟随本机阵营。"""
        with self.lock:
            mode = legacy_role_state.deploy_mode(status)
            current = self._current_team_name()
            team = self._normalize_team(team or current)
            self.deploy_mode_status_by_team[team] = mode
            self.deploy_mode_status = int(self.deploy_mode_status_by_team.get(current, 0))
            self.log("Referee", f"Set DeployModeStatusSync: team={team}, status={mode}")

    def log_deploy_mode_publish(self, status, source="Referee", team=None) -> None:
        team = self._normalize_team(team or self._current_team_name())
        mode = legacy_role_state.deploy_mode(status)
        self.log(source, f"Publish DeployModeStatusSync: team={team}, status={mode}")

    def _reset_positions_locked(self) -> None:
        # 换局和同局重置恢复整场坐标。切席只清回执，场上的机器人不动。
        self.positions = [dict(position) for position in self._initial_positions]

    def get_positions(self):
        with self.lock:
            return [dict(position) for position in self.positions]

    def set_match_simulation_status(self, status):
        """将赛事演示引擎状态写入常规状态快照。"""
        with self.lock:
            normalized = simulation_frame.copy_status(status or {})
            self.match_simulation_status = normalized
            engine_state = str(normalized.get("status", normalized.get("state", "idle")))
            previous_clock = self._match_simulation_clock_active
            was_paused = self.game_status["is_paused"]
            self._match_simulation_clock_active = engine_state in ("running", "paused")
            if engine_state == "paused":
                self.game_status["is_paused"] = True
            elif engine_state == "running" or (
                self._rune_scenario is None and engine_state in ("completed", "stopped", "idle")
            ):
                self.game_status["is_paused"] = False
            if self._match_simulation_clock_active != previous_clock or self.game_status["is_paused"] != was_paused:
                self._restart_game_clock_locked()

    def reset_match_simulation(self):
        """开始新一轮可重复演示前重置可变比赛数据。"""
        with self.lock:
            self._reset_game_state()
            self.game_status["current_stage"] = 0
            self.game_status["stage_countdown_sec"] = self._stage_default_countdown(0)
            self.game_status["stage_elapsed_sec"] = 0
            self.game_status["is_paused"] = False
            self._match_simulation_clock_active = False
            self._restart_game_clock_locked()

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
        """同一状态锁内写入演示帧。时间单位为秒，None 表示不更新对应数据组。

        返回本帧局号、可发通知和停转凭据。
        """
        with self.lock:
            if self._rune_scenario is not None:
                raise ValueError("请先退出隔离机关场景，再应用赛事演示帧")
            self._apply_frame_robots_locked(robot_indices, positions, robot_health)
            previous_stops = self.stopped_outposts.copy()
            destroyed = self._apply_frame_structures_locked(dict(structure_health or {}))

            previous_stage = int(self.game_status.get("current_stage", 0))
            stage = self._clamp(current_stage, 0, 5)
            self.game_status["current_stage"] = stage
            self.game_status["stage_countdown_sec"] = max(0, int(stage_countdown_sec))
            self.game_status["stage_elapsed_sec"] = max(0, int(stage_elapsed_sec))

            notifications = self._apply_frame_events_locked(events or [])
            pending_stop = self._frame_outpost_events_locked(previous_stops, destroyed, events_enabled, notifications)
            if simulation_status is not None:
                self._apply_frame_clock_locked(simulation_status)
            if stage == self.SETTLEMENT_STAGE and previous_stage != self.SETTLEMENT_STAGE:
                self._settle_from_state_locked()
            return self.game_status["current_round"], notifications, pending_stop

    def _apply_frame_robots_locked(self, indices, positions, health) -> None:
        if positions is not None:
            if len(positions) != len(indices):
                raise ValueError("simulation position count does not match robot count")
            for index, pose in zip(indices, positions):
                self.positions[index] = simulation_frame.position(pose)
        if health is None:
            return
        if len(health) != len(indices):
            raise ValueError("simulation HP count does not match robot count")
        current = self.global_unit_status.get("robot_health", [])
        for index, value in zip(indices, health):
            maximum = self._robot_max_hp_locked(index)
            current[index] = self._clamp(value, 0, maximum)

    def _apply_frame_structures_locked(self, frame: dict) -> list[str]:
        if not frame:
            return []
        updates = {}
        destroyed = []
        for team in self.TEAM_NAMES:
            updates.update(simulation_frame.structures(
                frame, team, team in self.stopped_outposts, self.OUTPOST_HP_MAX, self.BASE_HP_MAX
            ))
            hp_key = f"{team}_outpost_health"
            if self.global_unit_status[hp_key] > 0 and updates[hp_key] == 0:
                destroyed.append(team)
        for team in self.TEAM_NAMES:
            if updates[f"{team}_outpost_status"] == simulation_frame.OUTPOST_STOPPED:
                self.stopped_outposts.add(team)

        # 保留旧 UDP 工具的红方视角别名。
        for key in ("outpost_health", "outpost_status", "base_health"):
            updates[key] = updates[f"red_{key}"]
        self.global_unit_status.update(updates)
        return destroyed

    def _apply_frame_events_locked(self, events):
        notifications = []
        for event in events:
            raw_team = str(event.get("team", "")).strip()
            team = self._normalize_team(raw_team) if raw_team else ""
            event_team = team or self._current_team_name()
            if event.get("key") == "air_support":
                # 旧演示只更新本地空中支援。RM27 的事件 7、8 专用于基地。
                self.air_support[f"{event_team}_status"] = 1
                self.air_support[f"{event_team}_left_time"] = simulation_frame.DEMO_SUPPORT_SECONDS
                self.air_support["active_team"] = event_team
                continue

            raw_target = str(event.get("target_team", "")).strip()
            target = self._normalize_team(raw_target) if raw_target else ""
            event_id = max(0, int(event.get("event_id", event.get("id", 0))))
            param = str(event.get("param", ""))
            key = str(event.get("key", ""))
            if event_id == 1 or key == "rune_activated":
                notifications.append((event_id, param))
            if key == "dart_hit":
                # 时间轴的通知按帧携带接收上下文。命中不会关闸，也不走通用事件队列。
                notice = self._frame_notice_locked(event_team)
                notice["target_id"] = event["target_id"]
                notifications.append((event_id, notice))
                continue
            if key == "base_under_attack":
                # 演示与手动扣血共享当前接收方和冷却，不再走通用队列。
                notifications.append((event_id, self._frame_notice_locked(target or event_team)))
                continue
            if key != "outpost_stopped":
                self.event_queue.append({
                    "id": event_id, "param": param, "type": "match_simulation",
                    "key": key, "team": team, "target_team": target,
                })
            if key == "rune_activated":
                self._apply_frame_rune_locked(event_team, param)
            elif key == "outpost_stopped":
                self._stop_frame_outpost_locked(target or event_team)
        return notifications

    def _frame_notice_locked(self, team: str) -> dict:
        return {
            "team": team,
            "expected_round": self.game_status["current_round"],
            "expected_robot_id": self.current_robot_id,
            "expected_generation": self.event_context_generation,
        }

    def _apply_frame_rune_locked(self, team: str, param: str) -> None:
        self.active_rune_team = team
        rune = self.referee_info_by_team[team]
        self.pending_rune_results.pop(team, None)
        rune.pop("average_rings_text", None)
        rune.update(activated_arms=0, average_rings=0, rune_status=3)
        rune["last_rune_activation"] = f"{self._rune_type_label(param)}_finished"
        self._record_rune_action_locked(team)
        self.referee_info = dict(rune)

    def _stop_frame_outpost_locked(self, team: str) -> None:
        units = self.global_unit_status
        if int(units.get(f"{team}_outpost_health", 0)) <= 0:
            return
        if units[f"{team}_outpost_status"] >= simulation_frame.OUTPOST_DESTROYED:
            return
        self.stopped_outposts.add(team)
        units[f"{team}_outpost_status"] = simulation_frame.OUTPOST_STOPPED
        if team == "red":
            units["outpost_status"] = simulation_frame.OUTPOST_STOPPED

    def _frame_outpost_events_locked(self, previous_stops, destroyed, enabled, notifications):
        pending_stop = None
        if enabled:
            for team in self.stopped_outposts - previous_stops:
                if team == self._current_team_name():
                    continue
                # 每次停转使用独立凭据，防止重置到同一个局号时重复提交。
                ticket = object()
                self.pending_outpost_stops[team] = ticket
                pending_stop = team, ticket
                self.event_queue.append(simulation_frame.outpost_event(12, "", "outpost_stopped", team))
            for team in destroyed:
                param = self.OUTPOST_IDS[team]
                notifications.append((2, param))
                self.event_queue.append(simulation_frame.outpost_event(2, param, "outpost_destroyed", team))
        self.stopped_outposts.update(destroyed)
        for team in destroyed:
            self.pending_outpost_stops.pop(team, None)
        return pending_stop

    def _apply_frame_clock_locked(self, status: dict) -> None:
        normalized = simulation_frame.copy_status(status)
        self.match_simulation_status = normalized
        engine_state = str(normalized.get("status", normalized.get("state", "idle")))
        previous_clock = self._match_simulation_clock_active
        self._match_simulation_clock_active = engine_state in ("running", "paused")
        self.game_status["is_paused"] = engine_state == "paused"
        if self._match_simulation_clock_active != previous_clock:
            self._restart_game_clock_locked()

    def set_robot_position(self, robot_index, x, y, angle=None):
        return self.edit_robot_position(dict(robot_id=robot_index, x=x, y=y, angle=angle))

    @staticmethod
    def _position_changes(form: dict) -> dict:
        changes = {}
        if "x" in form or "y" in form:
            for name in ("x", "y"):
                changes[name] = check_position_value(form.get(name), name)
        if form.get("angle") is not None:
            changes["angle"] = check_position_value(form["angle"], "朝向")
        if not changes:
            raise ValueError("请提供坐标或朝向")
        return changes

    def _check_position_target_locked(self, form, index) -> None:
        if type(index) is not int or not 0 <= index < min(len(self.positions), len(self.robot_ids)):
            raise ValueError("机器人位置索引无效，请刷新页面后重试")
        # 兼容只传下标的旧工具。新版表单须同时核对操作席位与编辑目标。
        context = ("expected_round", "expected_robot_id", "expected_generation", "target_robot_id")
        if not any(key in form for key in context):
            return
        self._check_sample_context_locked(form, "位置")
        target = form.get("target_robot_id")
        if type(target) is not int or target != self.robot_ids[index]:
            raise ValueError("编辑的机器人编号已变化，请刷新页面后重试")

    def _position_edit_snapshot_locked(self, index: int) -> dict:
        return {
            "robot_index": index,
            "robot_ids": tuple(self.robot_ids),
            "positions": [pose.copy() if isinstance(pose, dict) else pose for pose in self.positions],
            "expected_round": self.game_status["current_round"],
            "expected_generation": self.event_context_generation,
            "expected_robot_id": self.current_robot_id,
        }

    def edit_robot_position(self, form, *, validate_only=False, snapshot=False):
        """位置单位米，朝向单位度。只校验时返回 None，否则返回单点副本或同一时刻的整图副本。"""
        index = form.get("robot_id")  # 旧表单字段实际是下标。
        changes = self._position_changes(form)
        with self.lock:
            self._check_position_target_locked(form, index)
            if validate_only:
                return None
            self.positions[index].update(changes)
            if snapshot:
                return self._position_edit_snapshot_locked(index)
            return dict(self.positions[index])

    def _record_yellow_locked(self, robot_id) -> float:
        """登记单方黄牌，返回本次应扣的上限血量比例。连续计时和单局累计互相独立。"""
        now_seconds = time.monotonic()
        previous_seconds = self.last_yellow_ts.get(robot_id)
        repeated = previous_seconds is not None and now_seconds - previous_seconds <= self.YELLOW_WINDOW_SECONDS
        previous_count = self.yellow_streak[robot_id] if repeated else 0
        self.last_yellow_ts[robot_id] = now_seconds
        self.yellow_streak[robot_id] = previous_count + 1
        self.yellow_count[robot_id] += 1

        # 表 7-2 每次按上次比例翻倍。第四次已超过 100%，扣血仍保留至少 1 点。
        if self.yellow_streak[robot_id] >= self.YELLOW_FULL_DAMAGE_STREAK:
            return 1.0
        return self.YELLOW_OFFENDER_RATE * (2 ** previous_count)

    def _deduct_yellow_hp_locked(self, index, rate) -> None:
        health = self.global_unit_status.get("robot_health", [])
        if index >= len(health) or int(health[index]) <= 0:
            return
        damage = max(1, int(self._robot_max_hp_locked(index) * rate))
        health[index] = max(1, int(health[index]) - damage)

    def _apply_yellow_penalty_locked(self, robot_id) -> bool:
        try:
            robot_id = int(robot_id)
        except (TypeError, ValueError, OverflowError):
            return False
        if robot_id not in self.robot_ids:
            return False
        offender_rate = self._record_yellow_locked(robot_id)
        for index, target_id in enumerate(self.robot_ids):
            if (target_id < 100) != (robot_id < 100):
                continue
            rate = offender_rate if target_id == robot_id else self.YELLOW_TEAM_RATE
            self._deduct_yellow_hp_locked(index, rate)
        self.log(
            "Referee",
            f"Yellow penalty applied: robot_id={robot_id}, yellow_count={self.yellow_count[robot_id]}, "
            f"streak={self.yellow_streak[robot_id]}",
        )
        return True

    def apply_yellow_penalty(self, robot_id) -> bool:
        """按场上编号演示单方黄牌，编号无效返回 False。"""
        with self.lock:
            return self._apply_yellow_penalty_locked(robot_id)

    def _apply_double_yellow_penalty_locked(self) -> bool:
        # 双方黄牌不计入单台机器人的累计次数。
        for index in range(len(self.global_unit_status.get("robot_health", []))):
            self._deduct_yellow_hp_locked(index, self.YELLOW_TEAM_RATE)
        self.double_yellow_count = int(self.double_yellow_count) + 1
        self.log("Referee", f"Double yellow penalty applied: count={self.double_yellow_count}")
        return True

    def apply_double_yellow_penalty(self) -> bool:
        """演示双方黄牌，扣血和累计完成后返回 True。"""
        with self.lock:
            return self._apply_double_yellow_penalty_locked()

    def _warning_target_locked(self, level, robot_id):
        level = self._check_basic_uint(level, "判罚等级", self.MATCH_FORFEIT)
        if level == 0:
            raise ValueError("判罚等级须为 1～4")
        if level not in (self.SINGLE_YELLOW, self.RED_CARD):
            return level, 0
        robot_id = self._check_basic_uint(robot_id, "违规机器人编号")
        if robot_id not in self.robot_ids:
            raise ValueError("需指定在场的违规机器人")
        return level, robot_id

    def _record_warning_locked(self, level, robot_id) -> int:
        key = (level, robot_id)
        count = int(self.penalty_counts.get(key, 0)) + 1
        self.penalty_counts[key] = count
        self._enqueue_referee_warning_locked(level, robot_id, count)
        return count

    def _check_red_card_locked(self, robot_id) -> None:
        yellow_total = int(self.yellow_count.get(robot_id, 0))
        # 单局第 3 张单方黄牌同时罚下，追加记录不重复触发升级。
        if yellow_total != self.YELLOW_RED_THRESHOLD:
            return
        count = self._record_warning_locked(self.RED_CARD, robot_id)
        self.log(
            "Referee",
            f"Auto escalate warning: level=3, offending_robot_id={robot_id}, "
            f"yellow_count={yellow_total}, count={count}",
        )

    def issue_referee_warning(self, level, robot_id=None) -> None:
        """先入队本次警告，再处理黄牌扣血和可能追加的红牌。"""
        with self.lock:
            level, robot_id = self._warning_target_locked(level, robot_id)
            count = self._record_warning_locked(level, robot_id)
            if level == self.BOTH_YELLOW:
                self._apply_double_yellow_penalty_locked()
            elif level == self.SINGLE_YELLOW and robot_id != 0:
                self._apply_yellow_penalty_locked(robot_id)
                self._check_red_card_locked(robot_id)
            self.log(
                "Referee",
                f"Referee warning issued: level={level}, offending_robot_id={robot_id}, count={count}",
            )

    def _enqueue_referee_warning_locked(self, level, robot_id, count):
        if self._enable_udp_warnings:
            self.warning_queue.append({"level": level, "offending_robot_id": robot_id, "count": count})

        penalty_type = self.REFEREE_LEVEL_TO_PENALTY_TYPE.get(level)
        if penalty_type is not None:
            fields = {"penalty_type": penalty_type, "total_penalty_num": count}
            if level == self.BOTH_YELLOW:
                fields["penalty_effect_sec"] = 2  # 双方黄牌对所有操作界面的时长相同。
            self.penalty_events.append(fields)

    def _start_respawn(self, robot_index) -> None:
        """仅在比赛阶段启动，重装自动生成下行，其他编号保留演示读条。调用方持状态锁。"""
        if not 0 <= robot_index < len(self.robot_ids):
            return
        robot_id = self.robot_ids[robot_index]
        self.remote_supply.cancel_heal_on_death(self, robot_id)
        info = self.respawn_info.get(robot_id)
        if info is None:
            return
        now_seconds = time.time()
        stage = int(self.game_status.get("current_stage", 0))
        if stage != self.BATTLE_STAGE:
            self.log("Referee", f"Ignored respawn trigger for Robot {robot_id} in non-battle stage {stage}")
            return
        remaining_seconds = int(self.game_status.get("stage_countdown_sec", 0))
        paid_count = int(info.get("immediate_exchange_count", 0))
        if robot_id in HEAVY_IDS:
            # 手动编辑可能使倒计时或基地读数无效。仍同步战亡，不生成虚构的读条。
            respawn_tool.mark_heavy_dead_locked(self, robot_id, robot_index)
            try:
                total = respawn_tool.heavy_progress(self, robot_id, remaining_seconds, paid_count)
            except ValueError as error:
                self.log("Referee", str(error), "error")
                return
        else:
            total = respawn_tool.demo_progress(remaining_seconds, paid_count)
        cost = info.get("gold_cost", self._default_respawn_gold_cost)
        info.update(
            is_pending=True,
            start_ts=now_seconds,
            current_progress=0,
            total_progress=total,
            gold_cost=cost,
            is_dead=True,
            can_free=False,
            can_pay=self.can_pay_for_respawn(robot_id, cost),
            notified_complete=False,
        )
        if robot_id in HEAVY_IDS:
            respawn_tool.begin_progress_locked(self, robot_id)
        self.log("Referee", f"Robot {robot_id} entered respawn: total={total} start_ts={now_seconds}")
        self.event_queue.append(respawn_tool.progress_event(robot_id, robot_index, pending=True))

    def exchange_immediate_respawn(self, robot_index) -> bool:
        """兼容控制台数组下标，不能以指定其他下标绕过当前选席。"""
        with self.lock:
            if type(robot_index) is not int or not 0 <= robot_index < len(self.robot_ids):
                return False
            robot_id = self.robot_ids[robot_index]
            try:
                resource_commands.check_heavy_locked(self, robot_id)
                respawn_tool.respawn_locked(self, robot_id, immediate=True)
            except ValueError:
                return False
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

    def get_state(self, *, include_rune_action=False) -> dict:
        """在同一次状态锁内取样，返回 MQTT 和控制台共用的快照。

        可编辑的数组、坐标和样本需要独立副本。机关动作标识只供进程内提交前复核，
        网页和 Socket.IO 保持默认关闭。
        """
        with self.lock:
            self.remote_supply.advance(self, time.monotonic())
            self._sync_basic_robot_locked()
            snapshot = self._match_snapshot_locked()
            snapshot.update(self._rune_snapshot_locked(include_rune_action))
            snapshot.update(self._mechanism_snapshot_locked())
            snapshot.update(self._life_snapshot_locked())
            snapshot.update(self._seat_snapshot_locked())
            snapshot.update(self._map_snapshot_locked())
            snapshot.update(self._console_snapshot_locked(snapshot["gameStatus"]))
            return snapshot

    def _match_snapshot_locked(self) -> dict:
        logistics = self.global_logistics_status.copy()
        for team in self.TEAM_NAMES:
            # JavaScript 无法精确表示所有 uint64，累计金币以十进制串交给网页。
            key = f"{team}_total_economy_obtained"
            if logistics.get(key) is not None:
                logistics[key] = str(logistics[key])

        game = self.game_status.copy()
        if game["current_stage"] != self.SETTLEMENT_STAGE:
            game.update(game_result=self.RESULT_PENDING, end_reason=self.RESULT_PENDING)
        # 旧控制台还从 gameStatus 读取双方经济。
        game.update(logistics)
        units = {
            key: value.copy() if isinstance(value, list) else value
            for key, value in self.global_unit_status.items()
        }
        return {"gameStatus": game, "globalLogisticsStatus": logistics, "globalUnitStatus": units}

    def _rune_snapshot_locked(self, include_action: bool) -> dict:
        selected = self._scenario_team if self._rune_scenario else self.active_rune_team
        snapshot = {"runeScenario": self._rune_scenario_snapshot_locked()}
        if include_action:
            snapshot["_runeAction"] = self._rune_actions[self._current_team_name()]
        snapshot["refereeInfo"] = (
            self._rune_reading_locked(selected) if self._rune_scenario else dict(self.referee_info)
        )
        # 成绩与待提交标志同锁读取，重试时才能对应同一次动作。
        snapshot["refereeInfoByTeam"] = {
            team: dict(self._rune_reading_locked(team), result_pending=team in self.pending_rune_results)
            for team in self.referee_info_by_team
        }
        snapshot["selectedRuneTeam"] = selected
        return snapshot

    def _mechanism_snapshot_locked(self) -> dict:
        team = self._current_team_name()
        mechanism = self.mechanism_samples_by_team.get(team)
        if mechanism is not None:
            mechanism = {field: values.copy() for field, values in mechanism.items()}
        return {
            "airSupport": dict(self.air_support),
            "techCoreMotionState": self.tech_core_motion_state.copy(),
            "deployModeStatus": int(self.deploy_mode_status_by_team.get(team, 0)),
            "deployModeStatusByTeam": dict(self.deploy_mode_status_by_team),
            "globalSpecialMechanism": mechanism,
            "globalSpecialMechanismPublishing": self.mechanism_publishing,
            "mechanismFormGeneration": self.mechanism_form_generation,
        }

    def _life_snapshot_locked(self) -> dict:
        return {
            "robotRespawnPublishing": self.robot_respawn_publishing,
            "robotRespawnStatuses": {
                rid: dict(sample) for rid, sample in self.robot_respawn_statuses.items()
            },
            "robotInjuryPublishing": self.robot_injury_publishing,
            "injuryFormGeneration": self.life_form_generation,
            "heavyAmmoQuota": self.ammo_ledger.snapshot(self.current_robot_id),
            "heavyFieldPoint": self.heavy_field_points.get(self.current_robot_id, "none"),
            "robotInjuryStats": {
                rid: dict(stats) for rid, stats in self.robot_injury_stats.items()
            },
        }

    def _seat_snapshot_locked(self) -> dict:
        advance_gate_locked(self)
        robot_id = self.current_robot_id
        clock = self.dart_clocks.get(robot_id)
        performance = self._performance_samples.get(robot_id)
        return {
            "performanceSample": None if performance is None else performance.copy(),
            "performanceGeneration": self._performance_generation,
            **self._sentry_samples.snapshot(robot_id),
            **self._dart_samples.snapshot(robot_id),
            "dartClock": clock.snapshot(battle_seconds(self.game_status)) if clock else None,
            **self._tech_core_samples.snapshot(robot_id),
            "robotPerformanceSelectionSync": dict(self.robot_performance_selection_sync),
            "robotStaticStatusGeneration": self.event_context_generation,
            "robotStaticStatus": dict(self.robot_static_status),
            "robotDynamicStatus": dict(self.robot_dynamic_status),
            "robotDynamicStatusGeneration": self.event_context_generation,
            "robotModuleStatus": dict(self.robot_module_status),
            "robotModulePublishing": self.robot_module_publishing,
            "sentryStatusSync": dict(self.sentry_status_sync),
            "sentryCtrlGeneration": self._request_epoch,
            "lastSentryCtrlResult": dict(self.last_sentry_ctrl_result),
        }

    def check_sample_context(self, form, label, submit=None):
        """在与切席、换局共用的状态锁内检查表单，可选回调只提交一次。"""
        with self.lock:
            self._check_sample_context_locked(form, label)
            if submit is not None:
                return submit()

    def _check_sample_context_locked(self, form, label):
        for key, current in (
            ("expected_round", self.game_status["current_round"]),
            ("expected_generation", self.event_context_generation),
            ("expected_robot_id", self.current_robot_id),
        ):
            expected = form.get(key)
            if type(expected) is not int:
                raise ValueError(f"提交信息不完整或格式有误，请刷新页面后重新输入{label}")
            if expected != current:
                raise ValueError(f"局次或机器人已变化，请重新输入{label}")

    @staticmethod
    def _buff_edit(form: dict):
        context = {"command", "expected_round", "expected_robot_id", "expected_generation", "expected_mqtt_generation"}
        keys = {"robot_id", "buff_type", "buff_level", "buff_max_time", "buff_left_time"}
        if form.get("command") not in ("send_buff", "clear_buff_record"):
            raise ValueError("未知的增益操作")
        clear = form["command"] == "clear_buff_record"
        allowed = context if clear else context | keys
        if form.keys() - allowed:
            raise ValueError("增益样本包含不支持的字段")
        fields = {key: value for key, value in form.items() if key in keys}
        if any(value is None for value in fields.values()):
            raise ValueError("增益样本字段应为整数，留空时请省略字段")
        return clear, fields

    def submit_buff(self, form, publish):
        """上次提交是本机接收记录，不是实时倒计时。清除记录不触发网络发送。"""
        clear, fields = self._buff_edit(form)
        with self.lock:
            self._check_sample_context_locked(form, "增益样本")
            if clear:
                self.last_buff_status = None
                self.log("Referee", "已清除本地增益提交记录，未发送报文")
                return {"cleared": True}
            try:
                accepted = publish(**fields)
            except (ConnectionError, RuntimeError) as exc:
                raise ValueError(str(exc)) from exc
            if accepted is not True:
                raise ValueError("MQTT 未接受增益样本，请检查连接")
            self.last_buff_status = fields
            self.log("Referee", f"增益样本已提交给本机 MQTT，{fields}")
            return {"sample": dict(fields)}

    def repeat_buff(self, generation, submit_due):
        """只对当前局次和身份提交到期样本，过期返回 False。"""
        with self.lock:
            if self.event_context_generation != generation:
                return False
            sample = submit_due()
            if sample is not None:
                self.last_buff_status = sample
            return True

    def repeat_custom_byte_block(self, generation, publish):
        """与重置、切席及换局共用状态锁，旧版本不再发送并返回 None。"""
        with self.lock:
            if generation != self.event_context_generation:
                return None
            return publish()

    def record_radar_info(self, form, sample):
        with self.lock:
            self._check_sample_context_locked(form, "雷达样本")
            self.radar_info = copy_radar(sample)
            self.log("Referee", "MQTT 服务器已确认接收八项雷达样本")
            return {"sample": copy_radar(sample)}

    def record_map_click_info(self, form, sample) -> dict:
        """保存已确认的标记。单独复制接收者列表，避免编辑草稿覆盖历史。"""
        with self.lock:
            self._check_sample_context_locked(form, "地图标记样本")
            self.map_click_info = copy_map_click(sample)
            self.log("Referee", "MQTT 服务器已确认接收地图标记样本")
            return {"sample": copy_map_click(sample)}

    def get_map_click_info(self):
        with self.lock:
            return copy_map_click(self.map_click_info)

    def _map_snapshot_locked(self) -> dict:
        return {
            "radarRobotIds": list(radar_order(self.current_robot_id)),
            "positionGeneration": self.event_context_generation,
            "radarInfoGeneration": self.event_context_generation,
            "radarInfo": copy_radar(self.radar_info),
            "mapClickGeneration": self.event_context_generation,
            "mapClickInfo": copy_map_click(self.map_click_info),
            "robotPathPreview": copy_path(self.robot_path_preview),
            "robotPathPlanGeneration": self.event_context_generation,
            "robotPathPlanInfo": copy_path(self.robot_path_plan_info),
            "positions": [dict(position) for position in self.positions],
        }

    @staticmethod
    def _dart_snapshot(status: dict) -> dict:
        return {"target_id": int(status.get("target_id", 2)), "open": int(status.get("open", 0))}

    def _console_snapshot_locked(self, game: dict) -> dict:
        simulation = self.match_simulation_status
        winner = game["game_result"]
        end_reason = game["end_reason"]
        return {
            "simulationStatus": simulation_frame.copy_status(simulation),
            "logs": [dict(entry) for entry in self.logs],
            "robotIds": list(self.robot_ids),
            "respawnInfo": {robot_id: dict(info) for robot_id, info in self.respawn_info.items()},
            "kicked_all": self.kicked_all,
            "lastGameResult": {
                "winner": winner,
                "winner_label": {0: "平局", 1: "红方胜利", 2: "蓝方胜利"}.get(winner, "未收到胜者"),
                "reason": self.SETTLEMENT_REASONS.get(end_reason, ""),
                "end_reason": end_reason,
                "red_score": game["red_score"],
                "blue_score": game["blue_score"],
            },
            "dartStatus": self._dart_snapshot(self.dart_status),
            "dartStatusByTeam": {
                team: self._dart_snapshot(info) for team, info in self.dart_status_by_team.items()
            },
            "dartGateEventGeneration": self.event_context_generation,
            "outpostHealthGeneration": self.event_context_generation,
            "settlementGeneration": self.event_context_generation,
            "baseAttackEventGeneration": self.event_context_generation,
            "dartHitEventGeneration": self.event_context_generation,
            "selectedDartTeam": str(self.active_dart_team),
            "buffGeneration": self.event_context_generation,
            "lastBuffStatus": dict(self.last_buff_status) if self.last_buff_status is not None else None,
            "lastEventCommand": dict(self.last_event_command),
            "customByteBlockForm": dict(self.custom_byte_block_form),
            "customByteBlockGeneration": self.event_context_generation,
            "customByteBlockLast": dict(self.custom_byte_block_last) if self.custom_byte_block_last else None,
            "customByteBlockHex": self.custom_byte_block_last["hex"] if self.custom_byte_block_last else "",
            "currentRobotId": int(self.current_robot_id),
        }

    def _reset_game_settlement_locked(self):
        self.game_status.update(game_result=self.RESULT_PENDING, end_reason=self.RESULT_PENDING)
        self.game_result_queue.clear()
        self.global_unit_status.update(dict.fromkeys(self.SETTLEMENT_TOTALS, 0))

    def _record_game_result_locked(self, winner: int) -> None:
        field = match_result.SCORE_FIELDS.get(winner)
        if field is not None:
            score = self.game_status.get(field, 0) + 1
            self.game_status[field] = self._clamp(score, self.SCORE_MIN, self.SCORE_MAX)
        scores = {
            "red_score": int(self.game_status.get("red_score", 0)),
            "blue_score": int(self.game_status.get("blue_score", 0)),
        }
        self.game_result_queue.append({"type": "game_result", "winner": winner, **scores})

    def _settle_from_state_locked(self) -> None:
        winner, reason = match_result.from_readings(self.global_unit_status, self.robot_ids)
        self._settle_game_locked(winner, reason)

    def _settle_game_locked(self, winner, reason) -> None:
        self._enter_stage_locked(self.SETTLEMENT_STAGE)
        self.game_status["is_paused"] = False
        self._restart_game_clock_locked()
        if self.game_status["game_result"] != self.RESULT_PENDING:
            return
        if winner is None:
            self.log("Referee", "双方基地血量均为零，等待主裁判判定胜负")
            return
        self.game_status.update(game_result=winner, end_reason=reason)
        self._record_game_result_locked(winner)
        self.log("Referee", f"比赛按{self.SETTLEMENT_REASONS[reason]}结算，胜者编号 {winner}")
