# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""兼容检查使用的 RM26 状态包发送器。RM27 模拟器只通过 MQTT 发送赛事状态。"""

import socket
import struct
import threading
import time

from . import protocol
from .roster import team_for_robot


_SEND_INTERVAL_SEC = 0.1
_JOIN_TIMEOUT_SEC = 2
_SEQUENCE_MODULUS = 1 << 8
_LEGACY_ROBOT_IDS = (1, 3, 6, 7, 101, 103, 106, 107)
_LEGACY_ECONOMY = 550
_LEGACY_MAX_HP = 600
_LEGACY_COOLING = 80
_LEGACY_HEAT_LIMIT = 240
_LEGACY_MIN_POWER_W = 120
_ALL_OUTPUTS = 0x07  # 云台、底盘和发射机构。


def _reading(values, index: int, fallback=0):
    return values[index] if index < len(values) else fallback


def _building_hp(units, team: str, building: str) -> int:
    field = f"{building}_health"
    return int(units.get(f"{team}_{field}", units.get(field, 0)))


def _warning_byte(value, default: int) -> int:
    """旧警告只传低八位，无法转换时使用该字段的旧默认值。"""
    try:
        return int(value) & 0xFF
    except (TypeError, ValueError, OverflowError):
        return default


class UDPSender:
    def __init__(self, state_manager, host="127.0.0.1", port=3333, current_robot_id=1):
        self.state_manager = state_manager
        self.host = host
        self.port = port
        self.current_robot_id = int(current_robot_id or 1)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.running = False
        self._worker = None
        self._stop_event = threading.Event()
        self.seq = 0
        self._skipped_packets = set()

    def start(self) -> None:
        if self.running:
            return
        self._stop_event.clear()
        self.running = True
        self._worker = threading.Thread(target=self._send_loop, daemon=True)
        self._worker.start()

    def stop(self) -> None:
        """唤醒等待的工作线程并关闭自有套接字，停止后不复用。"""
        self.running = False
        self._stop_event.set()
        self.sock.close()
        if self._worker is not None and self._worker is not threading.current_thread():
            self._worker.join(timeout=_JOIN_TIMEOUT_SEC)

    def _send_loop(self) -> None:
        while self.running:
            try:
                self._send_snapshot(self.state_manager.get_state())
                self._send_game_result_events()
                self._send_warning_events()
                self._send_event_data_events()
            except Exception as error:
                if self.running:
                    print(f"UDP Send Error: {error}")
            self._stop_event.wait(_SEND_INTERVAL_SEC)

    def _send_snapshot(self, state: dict) -> None:
        """状态来自同一快照。位置由 MQTT 单独发布，旧周期循环不重复发送。"""
        game = state["gameStatus"]
        self._send_game_status(game, state.get("globalLogisticsStatus", game))
        units = state["globalUnitStatus"]
        self._send_global_unit_status(units)
        self._send_robot_status(units)
        self._send_power_heat(units)

    def _send_datagram(self, frame) -> None:
        # 两种帧共用序号。简化帧未携带序号，也要在成功发送后递增。
        self.sock.sendto(frame, (self.host, self.port))
        self.seq = (self.seq + 1) % _SEQUENCE_MODULUS

    def _send_packet(self, cmd_id, data) -> None:
        header = protocol.pack_simple_header(cmd_id, len(data))
        self._send_datagram(header + bytes(data))

    def _robot_ids(self) -> list[int]:
        return list(getattr(self.state_manager, "robot_ids", _LEGACY_ROBOT_IDS))

    def _send_game_status(self, status, logistics_status) -> None:
        # 旧 0x0001 用低四位表示 RMUC，高四位表示阶段。启停字节的结束位始终为零。
        stage = status["current_stage"]
        type_and_stage = 1 | (stage << 4)
        flags = int(stage > 0) | (int(bool(status.get("is_paused"))) << 2)
        timestamp_ms = int(time.time() * 1000)
        data = struct.pack(
            protocol.GAME_STATUS_FMT,
            type_and_stage,
            status["stage_countdown_sec"],
            status["red_score"],
            status["blue_score"],
            status.get("current_round", 1),
            flags,
            timestamp_ms,
            logistics_status.get("red_economy", _LEGACY_ECONOMY),
            logistics_status.get("blue_economy", _LEGACY_ECONOMY),
        )
        self._send_packet(protocol.CmdID.GAME_STATUS, data)

    def _uint16_fits(self, packet, values, label="血量") -> bool:
        # 旧 UDP 只有 16 位。只跳过超限的报文，不缩小原值，在状态改变时记录一次。
        if any(not 0 <= value <= 0xFFFF for value in values):
            if packet not in self._skipped_packets:
                self._skipped_packets.add(packet)
                self.state_manager.log("UDP", f"{packet} {label}超出 0～65535，暂停该兼容报文", "warning")
            return False
        if packet in self._skipped_packets:
            self._skipped_packets.remove(packet)
            self.state_manager.log("UDP", f"{packet} {label}已恢复，继续发送兼容报文")
        return True

    def _send_global_unit_status(self, global_status) -> None:
        # 旧 0x0003 的 1、3、6、7 与保留列顺序固定。RM27 MQTT 的八列另由协议模块处理。
        health = dict(zip(self.state_manager.robot_ids, global_status["robot_health"]))
        team = team_for_robot(self.current_robot_id)
        offset = 100 if team == "blue" else 0
        heavy, infantry, aerial, sentry = (health.get(offset + role, 0) for role in (1, 3, 6, 7))
        fields = (
            heavy, infantry, aerial, 0, 0, sentry,
            _building_hp(global_status, team, "outpost"),
            _building_hp(global_status, team, "base"),
        )
        if self._uint16_fits("GAME_ROBOT_HP", fields):
            self._send_packet(protocol.CmdID.GAME_ROBOT_HP, struct.pack(protocol.GAME_ROBOT_HP_FMT, *fields))

    def _send_robot_status(self, global_status) -> None:
        health = global_status.get("robot_health", [])
        limits = global_status.get("robot_max_hp", [])
        levels = global_status.get("robot_level", [])
        power = global_status.get("robot_power", [])
        for index, robot_id in enumerate(self._robot_ids()):
            level = int(_reading(levels, index, 1))
            hp = int(_reading(health, index))
            max_hp = int(_reading(limits, index, _LEGACY_MAX_HP))
            if not self._uint16_fits(f"ROBOT_STATUS {robot_id}", (hp, max_hp)):
                continue
            # 以下限值只供旧面板展示，不回填机器人静态同步。
            power_limit_w = max(_LEGACY_MIN_POWER_W, int(_reading(power, index)))
            data = struct.pack(
                protocol.ROBOT_STATUS_FMT, int(robot_id), level, hp, max_hp,
                _LEGACY_COOLING, _LEGACY_HEAT_LIMIT, power_limit_w, _ALL_OUTPUTS,
            )
            self._send_packet(protocol.CmdID.ROBOT_STATUS, data)

    def _send_power_heat(self, global_status) -> None:
        robot_ids = self._robot_ids()
        try:
            index = robot_ids.index(int(self.current_robot_id))
        except ValueError:
            index = 0
        power_w = int(_reading(global_status.get("robot_power", []), index))
        heat = _reading(global_status.get("robot_heat", []), index)
        if not self._uint16_fits("POWER_HEAT", (heat,), "热量"):
            return
        # 旧工具的 1/101 号热量放在末列，其他编号放在倒数第二列。
        heavy = not robot_ids or int(robot_ids[index]) % 100 == 1
        heat_fields = (0, int(heat)) if heavy else (int(heat), 0)
        data = struct.pack(protocol.POWER_HEAT_FMT, power_w, 0, 0.0, power_w, *heat_fields)
        self._send_packet(protocol.CmdID.POWER_HEAT, data)

    def _send_event_data_events(self) -> None:
        for event in self.state_manager.get_events():
            # 旧说明栏只保留 UTF-8 编码后的前 64 字节，固定宽度由结构定义处理。
            description = str(event.get("param", "")).encode("utf-8")
            data = struct.pack(protocol.EVENT_DATA_FMT, event["id"], 0, description)
            self._send_packet(protocol.CmdID.EVENT_DATA, data)

    def _send_warning_events(self) -> None:
        for event in self.state_manager.get_warning_events():
            self._send_referee_warning(
                event.get("level", 2), event.get("offending_robot_id", 0), event.get("count", 0),
            )

    def _send_game_result_events(self) -> None:
        # 胜负已由状态层判定，不从当前比分再推算一次。
        for event in self.state_manager.get_game_result_events():
            self._send_game_result(event.get("winner", 0))

    def _send_positions(self) -> None:
        """仅供旧工具显式调用，场地坐标以米计，朝向以度计。"""
        robot_ids = self._robot_ids()
        for index, pose in enumerate(self.state_manager.get_positions()):
            robot_id = _reading(robot_ids, index, 1)
            data = struct.pack(protocol.ROBOT_POS_FMT, pose["x"], pose["y"], pose["angle"], robot_id)
            self._send_packet(protocol.CmdID.ROBOT_POS, data)

    def _send_game_result(self, winner) -> None:
        result = int(winner) & 0xFF
        sequence = self.seq
        payload = struct.pack(protocol.GAME_RESULT_FMT, result)
        self._send_datagram(protocol.pack_frame(protocol.CmdID.GAME_RESULT, payload, sequence))
        print(f"[UDPSender] 0x0002 sent winner={result} seq={sequence} to {self.host}:{self.port}")

    def _send_referee_warning(self, level, offending_robot_id, count) -> None:
        payload = struct.pack(
            protocol.REFEREE_WARNING_FMT,
            _warning_byte(level, 2),
            _warning_byte(offending_robot_id, 0),
            _warning_byte(count, 0),
        )
        self._send_datagram(protocol.pack_frame(protocol.CmdID.REFEREE_WARNING, payload, self.seq))
