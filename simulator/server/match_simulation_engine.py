#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""Web 模拟器使用的可重复一键赛事演示引擎。"""

import math
import random
import threading
import time
from collections import deque


class MatchSimulationEngine:
    """在不改变原有 2 Hz 界面状态循环的前提下推进可重复赛事时间线。"""

    TICK_HZ = 10.0
    QUICK_DURATION_SEC = 90.0
    FULL_DURATION_SEC = 420.0
    OFFICIAL_BATTLE_DURATION_SEC = 420.0
    COUNTDOWN_DURATION_SEC = 5.0
    DEFAULT_SEED = 2026
    # Slots used by the existing demo animation, independent of MQTT array order.
    DEMO_ROBOT_IDS = (1, 3, 6, 7, 101, 103, 106, 107)
    DEFAULT_FEATURES = {
        "positions": True,
        "hp": True,
        "events": True,
    }

    # progress 表示比赛阶段内的相对进度（0.0 - 1.0），不包含开赛前短倒计时。
    # 未迁移的旧版事件沿用演示的己方/对方视角。
    # 元组只固定协议 ID 与阈值；队伍相关参数和文案按演示开始时的操作手视角解析。
    EVENT_TIMELINE = (
        ("rune_activated", 0.12, 4, "1", "己方激活小能量机关"),
        ("air_support", 0.22, None, "", "对方空中支援入场"),
        ("own_kill", 0.34, 1, "", "己方重装淘汰对方步兵"),
        ("dart_hit", 0.48, 9, "", "己方飞镖命中对方前哨站"),
        ("enemy_kill", 0.62, 1, "", "己方空中机器人阵亡"),
        ("outpost_stopped", 0.68, 12, "", "对方前哨站停转"),
        ("base_under_attack", 0.84, 11, "", "己方基地遭到攻击"),
        ("armor_deployed", 0.92, 13, "", "对方基地护甲展开"),
    )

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
        self._last_clock = None
        self._pause_reason = ""
        self._fired_events = set()
        self._recent_events = deque(maxlen=8)
        self._robot_indices = [state_manager.robot_ids.index(rid) for rid in self.DEMO_ROBOT_IDS]
        self._path_profiles = self._make_path_profiles()
        self._last_stage = 0
        self._operator_team = self._current_operator_team()
        self._sync_status_to_state()

    def set_mqtt_publisher(self, publisher):
        with self._lock:
            self.mqtt_publisher = publisher

    def control(self, action, mode=None, speed=None, features=None):
        """执行幂等控制动作并返回当前公开状态。"""
        normalized_action = str(action or "").strip().lower()
        with self._lock:
            if normalized_action == "configure":
                self._accrue_elapsed_without_publishing()
                self._configure(mode=mode, speed=speed, features=features)
                self._sync_status_to_state()
                return self.get_status()

            if normalized_action == "start":
                # 重复 start 只更新配置，不重启正在运行的演示。
                if self._status in ("running", "paused"):
                    self._accrue_elapsed_without_publishing()
                    self._configure(mode=mode, speed=speed, features=features)
                    self._sync_status_to_state()
                    return self.get_status()

                self._configure(mode=mode, speed=speed, features=features)
                self._elapsed_sec = 0.0
                self._last_clock = float(self.clock())
                self._pause_reason = ""
                self._fired_events.clear()
                self._recent_events.clear()
                self._path_profiles = self._make_path_profiles()
                self._last_stage = 0
                self._operator_team = self._current_operator_team()
                self._status = "running"
                self.state_manager.reset_match_simulation()
                self._apply_current_frame()
                self._sync_status_to_state()
                return self.get_status()

            if normalized_action == "pause":
                return self.pause(reason="user")

            if normalized_action == "resume":
                if self._status == "paused":
                    self._status = "running"
                    self._last_clock = float(self.clock())
                    self._pause_reason = ""
                    self._sync_status_to_state()
                return self.get_status()

            if normalized_action == "stop":
                if self._status != "stopped":
                    self._status = "stopped"
                    self._elapsed_sec = 0.0
                    self._last_clock = None
                    self._pause_reason = ""
                    self._fired_events.clear()
                    self._recent_events.clear()
                    self._last_stage = 0
                    self._operator_team = self._current_operator_team()
                    self.state_manager.reset_match_simulation()
                    self._sync_status_to_state()
                return self.get_status()

            if normalized_action == "reset":
                self._status = "idle"
                self._elapsed_sec = 0.0
                self._last_clock = None
                self._pause_reason = ""
                self._fired_events.clear()
                self._recent_events.clear()
                self._last_stage = 0
                self._operator_team = self._current_operator_team()
                self.state_manager.reset_match_simulation()
                self._sync_status_to_state()
                return self.get_status()

            raise ValueError("unsupported simulation action: %s" % normalized_action)

    def pause(self, reason="user"):
        with self._lock:
            if self._status == "running":
                self._accrue_elapsed_without_publishing()
                if self._status != "running":
                    self._sync_status_to_state()
                    return self.get_status()
                self._status = "paused"
                self._last_clock = None
                self._pause_reason = str(reason or "user")
                self._sync_status_to_state()
            return self.get_status()

    def pause_for_manual_override(self):
        """应用手动拖拽位置前暂停正在运行的演示。"""
        with self._lock:
            was_running = self._status == "running"
            status = self.pause(reason="manual_position")
            return was_running, status

    def tick(self, now=None):
        """推进一个引擎 tick；测试可传入模拟的单调时间戳。"""
        with self._lock:
            if self._status != "running":
                return None

            now_value = float(self.clock() if now is None else now)
            if self._last_clock is None:
                self._last_clock = now_value
            delta_sec = max(0.0, now_value - self._last_clock)
            self._last_clock = now_value
            self._elapsed_sec = min(
                self._duration_sec,
                self._elapsed_sec + delta_sec * self._speed,
            )
            if self._elapsed_sec >= self._duration_sec:
                self._status = "completed"
                self._last_clock = None

            frame = self._apply_current_frame()
            self._sync_status_to_state()
            return frame

    def get_status(self):
        with self._lock:
            remaining = max(0.0, self._duration_sec - self._elapsed_sec)
            stage, countdown, stage_elapsed, phase, _ = self._timeline_state()
            return {
                "state": self._status,
                "status": self._status,
                "mode": self._mode,
                "speed": self._speed,
                "features": dict(self._features),
                "elapsed": round(self._elapsed_sec, 3),
                "elapsed_sec": round(self._elapsed_sec, 3),
                "remaining": round(remaining, 3),
                "remaining_sec": round(remaining, 3),
                "duration": round(self._duration_sec, 3),
                "duration_sec": round(self._duration_sec, 3),
                "current_stage": stage,
                "stage_countdown_sec": countdown,
                "stage_elapsed_sec": stage_elapsed,
                "phase": phase,
                "pause_reason": self._pause_reason,
                "operator_team": self._operator_team,
                "recent_events": list(self._recent_events),
            }

    def _configure(self, mode=None, speed=None, features=None):
        old_duration = self._duration_sec
        if mode is not None:
            normalized_mode = str(mode).strip().lower()
            if normalized_mode not in ("quick", "full"):
                raise ValueError("mode must be 'quick' or 'full'")
            self._mode = normalized_mode
            self._duration_sec = (
                self.QUICK_DURATION_SEC
                if normalized_mode == "quick"
                else self.FULL_DURATION_SEC
            )
            if old_duration > 0 and self._elapsed_sec > 0:
                progress = min(1.0, self._elapsed_sec / old_duration)
                self._elapsed_sec = progress * self._duration_sec

        if speed is not None:
            normalized_speed = float(speed)
            if not 0.25 <= normalized_speed <= 4.0:
                raise ValueError("speed must be between 0.25 and 4.0")
            self._speed = normalized_speed

        if features is not None:
            if not isinstance(features, dict):
                raise ValueError("features must be an object")
            for feature_name in self.DEFAULT_FEATURES:
                if feature_name in features:
                    self._features[feature_name] = bool(features[feature_name])

    def _accrue_elapsed_without_publishing(self):
        if self._status != "running" or self._last_clock is None:
            return
        now_value = float(self.clock())
        delta_sec = max(0.0, now_value - self._last_clock)
        self._last_clock = now_value
        self._elapsed_sec = min(
            self._duration_sec,
            self._elapsed_sec + delta_sec * self._speed,
        )
        if self._elapsed_sec >= self._duration_sec:
            self._status = "completed"
            self._last_clock = None
            self._apply_current_frame()

    def _timeline_state(self):
        if self._status == "idle" or (
            self._status == "stopped" and self._elapsed_sec <= 0.0
        ):
            return 0, 0, 0, "idle", 0.0

        duration = max(0.001, self._duration_sec)
        countdown_duration = min(self.COUNTDOWN_DURATION_SEC, duration)
        if self._elapsed_sec >= duration:
            return 5, 0, 0, "settlement", 1.0

        if self._elapsed_sec < countdown_duration:
            ratio = self._elapsed_sec / max(0.001, countdown_duration)
            countdown = max(1, int(math.ceil(5.0 * (1.0 - ratio))))
            return 3, countdown, 0, "countdown", 0.0

        battle_duration = max(0.001, duration - countdown_duration)
        battle_elapsed = self._elapsed_sec - countdown_duration
        battle_progress = min(1.0, max(0.0, battle_elapsed / battle_duration))
        official_elapsed = min(
            self.OFFICIAL_BATTLE_DURATION_SEC,
            battle_progress * self.OFFICIAL_BATTLE_DURATION_SEC,
        )
        countdown = max(
            0,
            int(math.ceil(self.OFFICIAL_BATTLE_DURATION_SEC - official_elapsed)),
        )
        return 4, countdown, int(official_elapsed), "battle", battle_progress

    def _apply_current_frame(self):
        stage, countdown, stage_elapsed, phase, battle_progress = self._timeline_state()
        positions = self._build_positions(battle_progress)
        robot_health, limits = self.state_manager.demo_robot_health(self._robot_indices)
        if self._features["hp"]:
            robot_health = self._build_robot_health(battle_progress, limits)
        events = self._collect_due_events(battle_progress, stage)
        structure_health = self._build_structure_health(battle_progress)
        status = self.get_status()

        if not self._features["positions"]:
            current_positions = self.state_manager.get_positions()
            positions = [current_positions[index] for index in self._robot_indices]

        frame_round, notifications, pending_stop = self.state_manager.apply_match_simulation_frame(
            robot_indices=self._robot_indices,
            positions=positions if self._features["positions"] else None,
            robot_health=robot_health if self._features["hp"] else None,
            current_stage=stage,
            stage_countdown_sec=countdown,
            stage_elapsed_sec=stage_elapsed,
            events=events,
            events_enabled=self._features["events"],
            structure_health=structure_health if self._features["hp"] else None,
            simulation_status=status,
        )

        if pending_stop:
            team, ticket = pending_stop
            label = f"{self._team_label(team)}前哨站停转"
            if self.mqtt_publisher is not None:
                try:
                    self.mqtt_publisher.publish_demo_outpost_stop(team, ticket)
                except ValueError as exc:
                    label += f"（事件 12 未发送：{exc}）"
                    self.state_manager.log("MatchSimulation", label, "error")
            self._recent_events.append({
                "key": "outpost_stopped", "id": "outpost_stopped", "event_id": 12, "param": "",
                "team": team, "target_team": team, "label": label, "elapsed_sec": round(self._elapsed_sec, 3),
            })

        for event_id, param in notifications:
            if event_id == 2:
                team = "red" if param == "11" else "blue"
                self._recent_events.append({
                    "key": "outpost_destroyed", "id": f"outpost-{param}-{self._elapsed_sec}",
                    "label": f"{self._team_label(team)}前哨站被摧毁", "event_id": 2, "param": param,
                    "team": team, "target_team": team, "elapsed_sec": round(self._elapsed_sec, 3),
                })
            if self.mqtt_publisher is not None:
                try:
                    if event_id == 11:
                        self.mqtt_publisher.apply_base_change(self._operator_team, expected_round=frame_round)
                    else:
                        self.mqtt_publisher.publish_event(event_id, param, expected_round=frame_round)
                except ValueError as exc:
                    self.state_manager.log("MatchSimulation", f"事件 {event_id} 未发送：{exc}", "error")

        frame = dict(status)
        frame["robots"] = self._build_robot_payload(positions, robot_health, limits)
        frame["recent_events"] = list(self._recent_events)
        frame["sequence_time"] = round(self._elapsed_sec, 3)
        self._last_stage = stage
        return frame

    def _collect_due_events(self, battle_progress, stage):
        due_events = []
        # 循环过慢时可能直接跨入结算阶段；所有跨过的时间线事件都要发送一次，
        # 不能静默丢弃末尾事件。
        if stage not in (4, 5):
            return due_events

        for key, threshold, event_id, param, label in self.EVENT_TIMELINE:
            if key in self._fired_events or battle_progress < threshold:
                continue
            self._fired_events.add(key)
            if not self._features["events"]:
                continue
            if key == "rune_activated" and self.state_manager.get_rune_status(self._operator_team)["rune_status"] == 3:
                continue
            event = self._resolve_event(
                key=key,
                event_id=event_id,
                param=param,
                label=label,
            )
            event.update({
                "key": key,
                # id 供界面稳定去重，event_id 保留协议值。
                "id": key,
                "elapsed_sec": round(self._elapsed_sec, 3),
            })
            due_events.append(event)
            if key != "outpost_stopped":
                self._recent_events.append(dict(event))
        return due_events

    def _current_operator_team(self):
        try:
            robot_id = int(getattr(self.state_manager, "current_robot_id", 1) or 1)
        except Exception:
            robot_id = 1
        return "blue" if robot_id >= 100 else "red"

    @staticmethod
    def _team_label(team):
        return "蓝方" if team == "blue" else "红方"

    def _resolve_event(self, *, key, event_id, param, label):
        own_team = self._operator_team
        enemy_team = "red" if own_team == "blue" else "blue"
        own_ids = (
            {"hero": 101, "infantry": 103, "aerial": 106}
            if own_team == "blue"
            else {"hero": 1, "infantry": 3, "aerial": 6}
        )
        enemy_ids = (
            {"hero": 101, "infantry": 103, "aerial": 106}
            if enemy_team == "blue"
            else {"hero": 1, "infantry": 3, "aerial": 6}
        )
        resolved_param = str(param)
        resolved_label = str(label)
        associated_team = ""
        target_team = ""

        if key == "rune_activated":
            associated_team = own_team
            resolved_label = resolved_label.replace("己方", self._team_label(own_team))
        elif key == "air_support":
            associated_team = enemy_team
            resolved_label = resolved_label.replace("对方", self._team_label(enemy_team))
        elif key == "own_kill":
            associated_team = own_team
            target_team = enemy_team
            resolved_param = "%d,%d" % (enemy_ids["infantry"], own_ids["hero"])
            resolved_label = "%s重装淘汰%s步兵" % (
                self._team_label(own_team),
                self._team_label(enemy_team),
            )
        elif key == "dart_hit":
            associated_team = own_team
            target_team = enemy_team
            resolved_param = "%d,1" % (2 if own_team == "blue" else 1)
            resolved_label = "%s飞镖命中%s前哨站" % (
                self._team_label(own_team),
                self._team_label(enemy_team),
            )
        elif key == "enemy_kill":
            associated_team = enemy_team
            target_team = own_team
            resolved_param = "%d,%d" % (own_ids["aerial"], enemy_ids["infantry"])
            resolved_label = "%s空中系统被%s步兵淘汰" % (
                self._team_label(own_team),
                self._team_label(enemy_team),
            )
        elif key in ("outpost_stopped", "armor_deployed"):
            associated_team = enemy_team
            target_team = enemy_team
            resolved_label = resolved_label.replace("对方", self._team_label(enemy_team))
        elif key == "base_under_attack":
            associated_team = own_team
            target_team = own_team
            resolved_label = resolved_label.replace("己方", self._team_label(own_team))

        if not target_team:
            target_team = associated_team

        return {
            "event_id": event_id,
            "param": resolved_param,
            "label": resolved_label,
            "team": associated_team,
            "target_team": target_team,
        }

    def _make_path_profiles(self):
        rng = random.Random(self.seed)
        profiles = []
        for index in range(8):
            profiles.append(
                {
                    "phase": rng.uniform(0.0, math.tau),
                    "frequency": rng.uniform(1.35, 2.2),
                    "x_amplitude": rng.uniform(4.2, 6.4),
                    "y_amplitude": rng.uniform(0.8, 1.8),
                    "lane": 2.2 + (index % 4) * 3.25,
                }
            )
        return profiles

    def _build_positions(self, battle_progress):
        official_elapsed = battle_progress * self.OFFICIAL_BATTLE_DURATION_SEC
        positions = []
        for index, profile in enumerate(self._path_profiles):
            team_index = index if index < 4 else index - 4
            team_direction = 1.0 if index < 4 else -1.0
            phase = profile["phase"]
            angular_rate = math.tau * profile["frequency"] / 90.0
            wave = math.sin(official_elapsed * angular_rate + phase)
            forward = 3.8 + team_index * 0.9 + profile["x_amplitude"] * (0.5 + 0.5 * wave)
            x = forward if index < 4 else 28.0 - forward
            y_phase = official_elapsed * angular_rate * 0.73 + phase * 0.61
            y = profile["lane"] + profile["y_amplitude"] * math.sin(y_phase)

            dx = team_direction * profile["x_amplitude"] * 0.5 * angular_rate * math.cos(
                official_elapsed * angular_rate + phase
            )
            dy = profile["y_amplitude"] * angular_rate * 0.73 * math.cos(y_phase)
            angle = math.degrees(math.atan2(dy, dx)) if abs(dx) + abs(dy) > 1e-6 else 0.0
            positions.append(
                {
                    "x": round(max(0.5, min(27.5, x)), 3),
                    "y": round(max(0.5, min(14.5, y)), 3),
                    "angle": round(angle % 360.0, 2),
                }
            )
        return positions

    def _build_robot_health(self, battle_progress, limits):
        damage_ramp = min(1.0, max(0.0, battle_progress / 0.08))
        health = []
        for index, profile in enumerate(self._path_profiles):
            wave = 0.5 + 0.5 * math.sin(
                math.tau * (battle_progress * (2.0 + (index % 3) * 0.35))
                + profile["phase"]
            )
            # Preserve the existing demo curve as a fraction of each robot's HP.
            damage_fraction = (250 + 20 * (index % 4)) / 600 * wave * damage_ramp
            health.append(limits[index] - int(limits[index] * damage_fraction))

        own_is_blue = self._operator_team == "blue"
        enemy_infantry_index = 1 if own_is_blue else 5
        own_aerial_index = 6 if own_is_blue else 2

        # 两段可见的阵亡/复活窗口与相对击杀事件对应：先由己方英雄击毁对方步兵，
        # 再由对方步兵击毁己方空中机器人。
        for index, death, recovery in ((enemy_infantry_index, 0.34, 0.38), (own_aerial_index, 0.62, 0.66)):
            if death <= battle_progress < recovery:
                health[index] = 0
            elif recovery <= battle_progress < recovery + 0.05:
                fraction = (5 + (battle_progress - recovery) / 0.05) / 6
                health[index] = max(1, int(limits[index] * fraction))
        return health

    def _build_structure_health(self, battle_progress):
        own_team = self._operator_team
        enemy_team = "red" if own_team == "blue" else "blue"

        full_hp = self.state_manager.OUTPOST_HP_MAX
        outpost_health = {"red": full_hp, "blue": full_hp}
        outpost_status = {"red": 1, "blue": 1}
        capacity = self.state_manager.BASE_HP_MAX
        base_health = dict.fromkeys(("red", "blue"), capacity)

        if battle_progress > 0.48:
            enemy_damage = int((battle_progress - 0.48) * (full_hp / 0.28))
            outpost_health[enemy_team] = max(0, full_hp - enemy_damage)
        if battle_progress >= 0.76:
            outpost_health[enemy_team] = 0
            outpost_status[enemy_team] = 3
        elif battle_progress >= 0.68:
            outpost_status[enemy_team] = 2

        if battle_progress > 0.70:
            outpost_health[own_team] = max(
                int(full_hp * 0.6),
                full_hp - int((battle_progress - 0.70) * full_hp * (4 / 3)),
            )
        if battle_progress > 0.82:
            base_health[own_team] = max(
                3400,
                capacity - int((battle_progress - 0.82) * 9000),
            )
        if battle_progress > 0.88:
            base_health[enemy_team] = max(
                2600,
                capacity - int((battle_progress - 0.88) * 12000),
            )
        return {
            "red_outpost_health": outpost_health["red"],
            "blue_outpost_health": outpost_health["blue"],
            "red_outpost_status": outpost_status["red"],
            "blue_outpost_status": outpost_status["blue"],
            "red_base_health": base_health["red"],
            "blue_base_health": base_health["blue"],
        }

    def _build_robot_payload(self, positions, robot_health, limits):
        payload = []
        for index, pose in enumerate(positions):
            robot_id = self.DEMO_ROBOT_IDS[index]
            payload.append(
                {
                    "index": self._robot_indices[index],
                    "robot_id": int(robot_id),
                    "team": "red" if robot_id < 100 else "blue",
                    "x": pose["x"],
                    "y": pose["y"],
                    "angle": pose["angle"],
                    "hp": int(robot_health[index]),
                    "max_hp": limits[index],
                }
            )
        return payload

    def _sync_status_to_state(self):
        self.state_manager.set_match_simulation_status(self.get_status())
