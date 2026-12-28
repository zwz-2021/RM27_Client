# SPDX-License-Identifier: MIT
# Copyright (c) 2025-2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""Web 模拟器使用的可重复一键赛事演示引擎。"""

import math
import threading
import time
from collections import deque
from typing import NamedTuple

from . import simulation_readings as readings
from .roster import team_for_robot
from .rune_scenario import ACTIVE
from .simulation_events import EVENT_TIMELINE as DEMO_EVENTS, resolve_event, team_label
from .state_manager import StateManager


class DemoPhase(NamedTuple):
    """比赛阶段的秒数已折算到规则时长，进度不含演示开场倒数。"""

    stage: int
    countdown_sec: int
    elapsed_sec: int
    name: str
    battle_progress: float


class MatchSimulationEngine:
    """在不改变原有 2 Hz 界面状态循环的前提下推进可重复赛事时间线。"""

    TICK_HZ = 10.0
    QUICK_DURATION_SEC = 90.0
    # full 的演示总长包含开场倒数，比赛段显示的秒数独立折算。
    OFFICIAL_BATTLE_DURATION_SEC = float(StateManager.STAGE_SECONDS[StateManager.BATTLE_STAGE])
    FULL_DURATION_SEC = OFFICIAL_BATTLE_DURATION_SEC
    COUNTDOWN_DURATION_SEC = float(StateManager.STAGE_SECONDS[3])
    MIN_SPEED = 0.25
    MAX_SPEED = 4.0
    DEFAULT_SEED = 2026

    DEMO_ROBOT_IDS = readings.ROBOT_IDS
    DEFAULT_FEATURES = {
        "positions": True,
        "hp": True,
        "events": True,
    }

    EVENT_TIMELINE = DEMO_EVENTS

    def __init__(
        self,
        state_manager,
        mqtt_publisher=None,
        clock=None,
        seed=DEFAULT_SEED,
    ):
        self.state_manager = state_manager
        self.mqtt_publisher = mqtt_publisher
        self.clock = clock or time.monotonic
        self.seed = int(seed)
        self._lock = threading.RLock()
        self._status = "idle"
        self._mode = "quick"
        self._duration_sec = self.QUICK_DURATION_SEC
        self._speed = 1.0
        self._features = dict(self.DEFAULT_FEATURES)
        self._elapsed_sec = 0.0
        self._last_clock_sec = None
        self._pause_reason = ""
        self._fired_events = set()
        self._recent_events = deque(maxlen=8)
        self._robot_indices = [state_manager.robot_ids.index(rid) for rid in self.DEMO_ROBOT_IDS]
        self._path_profiles = readings.make_paths(self.seed)
        self._operator_team = self._current_operator_team()
        self._sync_status_to_state()

    def set_mqtt_publisher(self, publisher):
        with self._lock:
            self.mqtt_publisher = publisher

    def control(self, action, mode=None, speed=None, features=None) -> dict:
        """持锁执行一次控制并返回快照。重复开始只配置，不重置进度，也不恢复暂停。"""
        action = str(action or "").strip().lower()
        with self._lock:
            if action in ("start", "configure"):
                new_run = action == "start" and self._status not in ("running", "paused")
                if not new_run:
                    self._settle_before_change()
                self._configure(mode, speed, features)
                if new_run:
                    self._reset_run("running")
                    self._apply_current_frame()
            elif action == "pause":
                return self.pause()
            elif action == "resume":
                if self._status != "paused":
                    return self.get_status()
                self._status = "running"
                self._last_clock_sec = float(self.clock())
                self._pause_reason = ""
            elif action == "stop":
                if self._status == "stopped":
                    return self.get_status()
                self._reset_run("stopped")
            elif action == "reset":
                self._reset_run("idle")
            else:
                raise ValueError(f"unsupported simulation action: {action}")
            return self._sync_status_to_state()

    def _reset_run(self, status: str) -> None:
        self._elapsed_sec = 0.0
        self._last_clock_sec = float(self.clock()) if status == "running" else None
        self._pause_reason = ""
        self._fired_events.clear()
        self._recent_events.clear()
        if status == "running":
            self._path_profiles = readings.make_paths(self.seed)
        self._operator_team = self._current_operator_team()
        self._status = status
        self.state_manager.reset_match_simulation()

    def pause(self, reason="user") -> dict:
        """在当前单调时刻暂停。若此时已到终点，保留最后一帧和完成状态。"""
        with self._lock:
            if self._status != "running":
                return self.get_status()
            self._settle_before_change()
            if self._status == "running":
                self._status = "paused"
                self._last_clock_sec = None
                self._pause_reason = str(reason or "user")
            return self._sync_status_to_state()

    def edit_robot_position(self, form):
        """与演示推进共用一把锁，位置写入排在暂停可能产生的末帧之后。"""
        with self._lock:
            was_running = self._status == "running"
            if was_running:
                self.state_manager.edit_robot_position(form, validate_only=True)
                self.pause(reason="manual_position")
            snapshot = self.state_manager.edit_robot_position(form, snapshot=True)
            return snapshot, was_running

    def pause_for_manual_override(self):
        """应用手动拖拽位置前暂停正在运行的演示。"""
        with self._lock:
            was_running = self._status == "running"
            status = self.pause(reason="manual_position")
            return was_running, status

    def _advance_clock(self, now_sec: float) -> None:
        previous_sec = self._last_clock_sec
        delta_sec = 0.0 if previous_sec is None else max(0.0, now_sec - previous_sec)
        self._last_clock_sec = now_sec
        self._elapsed_sec = min(self._duration_sec, self._elapsed_sec + delta_sec * self._speed)
        if self._elapsed_sec >= self._duration_sec:
            self._status = "completed"
            self._last_clock_sec = None

    def _settle_before_change(self) -> None:
        # 速度变化前先按旧倍率结算。普通帧留给 tick，只有抵达终点才立即交出末帧。
        if self._status == "running" and self._last_clock_sec is not None:
            self._advance_clock(float(self.clock()))
            if self._status == "completed":
                self._apply_current_frame()

    def tick(self, now=None):
        """now 是单调时钟秒数。仅运行时应用并返回当前帧，其他状态返回 None。"""
        with self._lock:
            if self._status != "running":
                return None
            self._advance_clock(float(self.clock() if now is None else now))
            frame = self._apply_current_frame()
            self._sync_status_to_state()
            return frame

    def get_status(self) -> dict:
        """返回网页快照。旧页面使用无单位字段，新页面也可读取对应的 _sec 字段。"""
        with self._lock:
            phase = self._timeline_state()
            elapsed_sec = round(self._elapsed_sec, 3)
            remaining_sec = round(max(0.0, self._duration_sec - self._elapsed_sec), 3)
            duration_sec = round(self._duration_sec, 3)
            return {
                "state": self._status,
                "status": self._status,
                "mode": self._mode,
                "speed": self._speed,
                "features": dict(self._features),
                "elapsed": elapsed_sec,
                "elapsed_sec": elapsed_sec,
                "remaining": remaining_sec,
                "remaining_sec": remaining_sec,
                "duration": duration_sec,
                "duration_sec": duration_sec,
                "current_stage": phase.stage,
                "stage_countdown_sec": phase.countdown_sec,
                "stage_elapsed_sec": phase.elapsed_sec,
                "phase": phase.name,
                "pause_reason": self._pause_reason,
                "operator_team": self._operator_team,
                "recent_events": list(self._recent_events),
            }

    def _configure(self, mode, speed, features) -> None:
        if mode is not None:
            mode = str(mode).strip().lower()
            if mode not in ("quick", "full"):
                raise ValueError("mode must be 'quick' or 'full'")
            progress = min(1.0, self._elapsed_sec / self._duration_sec)
            self._mode = mode
            self._duration_sec = self.QUICK_DURATION_SEC if mode == "quick" else self.FULL_DURATION_SEC
            self._elapsed_sec = progress * self._duration_sec
        if speed is not None:
            speed = float(speed)
            if not self.MIN_SPEED <= speed <= self.MAX_SPEED:
                raise ValueError(f"speed must be between {self.MIN_SPEED} and {self.MAX_SPEED}")
            self._speed = speed
        if features is not None:
            if not isinstance(features, dict):
                raise ValueError("features must be an object")
            for name in self.DEFAULT_FEATURES:
                if name in features:
                    self._features[name] = bool(features[name])

    def _timeline_state(self) -> DemoPhase:
        if self._status == "idle" or (self._status == "stopped" and self._elapsed_sec <= 0.0):
            return DemoPhase(0, 0, 0, "idle", 0.0)
        if self._elapsed_sec >= self._duration_sec:
            return DemoPhase(StateManager.SETTLEMENT_STAGE, 0, 0, "settlement", 1.0)

        if self._elapsed_sec < self.COUNTDOWN_DURATION_SEC:
            ratio = self._elapsed_sec / self.COUNTDOWN_DURATION_SEC
            remaining_sec = max(1, math.ceil(self.COUNTDOWN_DURATION_SEC * (1.0 - ratio)))
            return DemoPhase(3, remaining_sec, 0, "countdown", 0.0)

        battle_sec = self._duration_sec - self.COUNTDOWN_DURATION_SEC
        progress = (self._elapsed_sec - self.COUNTDOWN_DURATION_SEC) / battle_sec
        elapsed_sec = progress * self.OFFICIAL_BATTLE_DURATION_SEC
        remaining_sec = max(0, math.ceil(self.OFFICIAL_BATTLE_DURATION_SEC - elapsed_sec))
        return DemoPhase(StateManager.BATTLE_STAGE, remaining_sec, int(elapsed_sec), "battle", progress)

    def _frame_health(self, progress: float):
        health, limits = self.state_manager.demo_robot_health(self._robot_indices)
        if not self._features["hp"]:
            return health, limits, None
        health = readings.robot_health(progress, self._path_profiles, limits, self._operator_team)
        structures = readings.structure_health(
            progress, self._operator_team, self.state_manager.OUTPOST_HP_MAX, self.state_manager.BASE_HP_MAX,
        )
        return health, limits, structures

    def _frame_positions(self, progress: float) -> list[dict]:
        if not self._features["positions"]:
            positions = self.state_manager.get_positions()
            return [positions[index] for index in self._robot_indices]
        elapsed_sec = progress * self.OFFICIAL_BATTLE_DURATION_SEC
        return [readings.position(index, path, elapsed_sec) for index, path in enumerate(self._path_profiles)]

    def _apply_current_frame(self) -> dict:
        """先在状态锁内一次提交，再按同一局次发通知，最后交给网页完整帧。"""
        phase = self._timeline_state()
        health, limits, structures = self._frame_health(phase.battle_progress)
        events = self._collect_due_events(phase.battle_progress, phase.stage)
        status = self.get_status()
        positions = self._frame_positions(phase.battle_progress)

        # 禁用的读数仍供网页显示，不得用刚读到的旧值覆盖手工操作。
        receipt = self.state_manager.apply_match_simulation_frame(
            robot_indices=self._robot_indices,
            positions=positions if self._features["positions"] else None,
            robot_health=health if self._features["hp"] else None,
            current_stage=phase.stage,
            stage_countdown_sec=phase.countdown_sec,
            stage_elapsed_sec=phase.elapsed_sec,
            events=events,
            events_enabled=self._features["events"],
            structure_health=structures,
            simulation_status=status,
        )
        self._send_notifications(*receipt)
        return {
            **status,
            "robots": readings.robot_rows(self._robot_indices, positions, health, limits),
            "recent_events": list(self._recent_events),
            "sequence_time": round(self._elapsed_sec, 3),
        }

    def _record_outpost(self, team, key, event_id, param, label) -> None:
        # 摧毁通知使用编号与演示秒数去重，停转只有一个固定时间点。
        display_id = f"outpost-{param}-{self._elapsed_sec}" if event_id == 2 else key
        self._recent_events.append({
            "key": key, "id": display_id, "event_id": event_id, "param": param,
            "team": team, "target_team": team, "label": label, "elapsed_sec": round(self._elapsed_sec, 3),
        })

    def _submit_outpost_stop(self, team, ticket) -> None:
        label = f"{team_label(team)}前哨站停转"
        if self.mqtt_publisher is not None:
            try:
                self.mqtt_publisher.publish_demo_outpost_stop(team, ticket)
            except ValueError as error:
                label += f"（事件 12 未发送：{error}）"
                self.state_manager.log("MatchSimulation", label, "error")
        self._record_outpost(team, "outpost_stopped", 12, "", label)

    def _send_notifications(self, frame_round, notifications, pending_stop) -> None:
        if pending_stop:
            self._submit_outpost_stop(*pending_stop)
        publisher = self.mqtt_publisher
        for event_id, payload in notifications:
            if event_id == 2:
                team = "red" if payload == StateManager.OUTPOST_IDS["red"] else "blue"
                self._record_outpost(team, "outpost_destroyed", 2, payload, f"{team_label(team)}前哨站被摧毁")
            if publisher is None:
                continue
            try:
                if event_id == 9:
                    publisher.notify_dart_hit(**payload)
                elif event_id == 11:
                    publisher.apply_base_change(self._operator_team, expected_round=frame_round)
                else:
                    publisher.publish_event(event_id, payload, expected_round=frame_round)
            except ValueError as error:
                self.state_manager.log("MatchSimulation", f"事件 {event_id} 未发送：{error}", "error")

    def _collect_due_events(self, battle_progress: float, stage: int) -> list[dict]:
        # 一帧可能直接跨入结算，仍处理所有刚越过的时间点。
        if stage not in (StateManager.BATTLE_STAGE, StateManager.SETTLEMENT_STAGE):
            return []
        due = []
        for key, threshold, event_id, param, label in self.EVENT_TIMELINE:
            if key in self._fired_events or battle_progress < threshold:
                continue
            # 关闭事件时也消耗时间点，重新开启后不重放。
            self._fired_events.add(key)
            if not self._features["events"]:
                continue
            if key == "rune_activated":
                rune = self.state_manager.get_rune_status(self._operator_team)
                if rune["rune_status"] == ACTIVE:
                    continue
            event = resolve_event(self._operator_team, key=key, event_id=event_id, param=param, label=label)
            event.update(key=key, id=key, elapsed_sec=round(self._elapsed_sec, 3))
            due.append(event)
            # 前哨是否停转以状态提交结果为准，在处理回执时记录。
            if key != "outpost_stopped":
                self._recent_events.append(dict(event))
        return due

    def _current_operator_team(self) -> str:
        try:
            robot_id = int(getattr(self.state_manager, "current_robot_id", 1) or 1)
        except (TypeError, ValueError, OverflowError):
            robot_id = 1
        return team_for_robot(robot_id)

    def _sync_status_to_state(self) -> dict:
        status = self.get_status()
        self.state_manager.set_match_simulation_status(status)
        return status
