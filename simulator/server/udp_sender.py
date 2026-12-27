# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""可选的旧 UDP 3333 状态输出。与 RM27 MQTT、主图传分别启用。"""

import socket
import struct
import threading
import time

from . import protocol


_SEND_INTERVAL_SEC = 0.1
_JOIN_TIMEOUT_SEC = 2
_SEQUENCE_MODULUS = 1 << 8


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
        self._skipped_health_packets = set()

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

    def _send_game_status(self, status, logistics_status):
        # 0x0001：比赛阶段、时间、比分、局数、启停状态、时间戳和双方经济。

        game_type = 1 # RMUC
        game_progress = status["current_stage"]
        # C++ bitfield 布局: gameType 在低4位, gameProgress 在高4位
        # 所以 type_progress = gameType | (gameProgress << 4)
        type_progress = game_type | (game_progress << 4)

        is_started = 1 if status["current_stage"] > 0 else 0
        is_ended = 0
        is_paused = 1 if status.get("is_paused", False) else 0
        started_ended = (is_started) | (is_ended << 1) | (is_paused << 2)

        data = struct.pack(protocol.GAME_STATUS_FMT,
                           type_progress,
                           status["stage_countdown_sec"],
                           status["red_score"],
                           status["blue_score"],
                           status.get("current_round", 1),
                           started_ended,
                           int(time.time() * 1000),
                           logistics_status.get("red_economy", 550),
                           logistics_status.get("blue_economy", 550))

        self._send_packet(protocol.CmdID.GAME_STATUS, data)

    def _health_fits(self, packet, values):
        # Legacy UDP can carry only uint16 HP. Never narrow an MQTT sample or
        # abandon unrelated packets in the same tick. Report each transition once.
        if any(not 0 <= hp <= self.state_manager.LEGACY_MAX_HP for hp in values):
            if packet not in self._skipped_health_packets:
                self._skipped_health_packets.add(packet)
                self.state_manager.log("UDP", f"{packet} 血量超出 0～65535，暂停该兼容报文", "warning")
            return False
        if packet in self._skipped_health_packets:
            self._skipped_health_packets.remove(packet)
            self.state_manager.log("UDP", f"{packet} 血量已恢复，继续发送兼容报文")
        return True

    def _send_global_unit_status(self, global_status):
        """
        发送 0x0003 GAME_ROBOT_HP 协议
        UDP fallback 下按当前客户端视角发送“己方血量快照”。
        """
        robot_hp = global_status["robot_health"]
        # Preserve this legacy frame's original 1/3/6/7 mapping after the
        # internal roster expands. It is not the RM27 MQTT health-array layout.
        health_by_id = dict(zip(self.state_manager.robot_ids, robot_hp))
        is_blue_perspective = self.current_robot_id >= 100
        offset = 100 if is_blue_perspective else 0
        ally_robot_hp = [health_by_id.get(rid + offset, 0) for rid in (1, 3, 6, 7)]
        if is_blue_perspective:
            outpost_hp = int(global_status.get("blue_outpost_health", global_status.get("outpost_health", 0)))
            base_hp = int(global_status.get("blue_base_health", global_status.get("base_health", 0)))
        else:
            outpost_hp = int(global_status.get("red_outpost_health", global_status.get("outpost_health", 0)))
            base_hp = int(global_status.get("red_base_health", global_status.get("base_health", 0)))

        if not self._health_fits("GAME_ROBOT_HP", (*ally_robot_hp, outpost_hp, base_hp)):
            return

        data = struct.pack(protocol.GAME_ROBOT_HP_FMT,
                           ally_robot_hp[0],  # 1号 / 101号
                           ally_robot_hp[1],  # 3号 / 103号
                           ally_robot_hp[2],  # 6号 / 106号
                           0,                 # 保留位
                           0,                 # 保留位
                           ally_robot_hp[3],  # 7号 / 107号
                           outpost_hp,                               # 前哨站
                           base_hp)                                  # 基地

        self._send_packet(protocol.CmdID.GAME_ROBOT_HP, data)

    def _send_robot_status(self, global_status):
        robot_ids = list(getattr(self.state_manager, "robot_ids", [1, 3, 6, 7, 101, 103, 106, 107]))
        robot_health = list(global_status.get("robot_health", []))
        robot_max_hp = list(global_status.get("robot_max_hp", []))
        robot_level = list(global_status.get("robot_level", []))
        robot_power = list(global_status.get("robot_power", []))

        for i, robot_id in enumerate(robot_ids):
            level = int(robot_level[i]) if i < len(robot_level) else 1
            cur_hp = int(robot_health[i]) if i < len(robot_health) else 0
            max_hp = int(robot_max_hp[i]) if i < len(robot_max_hp) else 600
            if not self._health_fits(f"ROBOT_STATUS {robot_id}", (cur_hp, max_hp)):
                continue
            cooling_value = 80
            heat_limit = 240
            power_limit = max(120, int(robot_power[i]) if i < len(robot_power) else 0)
            outputs = 0x07  # gimbal/chassis/shooter 全开

            data = struct.pack(
                protocol.ROBOT_STATUS_FMT,
                int(robot_id),
                level,
                cur_hp,
                max_hp,
                cooling_value,
                heat_limit,
                power_limit,
                outputs,
            )

            self._send_packet(protocol.CmdID.ROBOT_STATUS, data)

    def _send_power_heat(self, global_status):
        robot_ids = list(getattr(self.state_manager, "robot_ids", [1, 3, 6, 7, 101, 103, 106, 107]))
        try:
            robot_index = robot_ids.index(int(self.current_robot_id))
        except ValueError:
            robot_index = 0

        robot_heat = list(global_status.get("robot_heat", []))
        robot_power = list(global_status.get("robot_power", []))

        current_power = int(robot_power[robot_index]) if robot_index < len(robot_power) else 0
        current_heat = int(robot_heat[robot_index]) if robot_index < len(robot_heat) else 0
        is_hero = (int(robot_ids[robot_index]) % 100) == 1 if robot_ids else True

        data = struct.pack(
            protocol.POWER_HEAT_FMT,
            current_power,
            0,
            0.0,
            current_power,
            0 if is_hero else current_heat,
            current_heat if is_hero else 0,
        )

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

    def _send_positions(self):
        # 0x0203 机器人位置：x、y、朝向和机器人编号。
        positions = self.state_manager.get_positions()
        robot_ids = list(getattr(self.state_manager, "robot_ids", [1, 3, 6, 7, 101, 103, 106, 107]))
        for i, pos in enumerate(positions):
            robot_id = robot_ids[i] if i < len(robot_ids) else 1

            data = struct.pack(protocol.ROBOT_POS_FMT,
                               pos["x"],
                               pos["y"],
                               pos["angle"],
                               robot_id) # robot_id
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
