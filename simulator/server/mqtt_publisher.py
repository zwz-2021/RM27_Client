#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
"""
MQTT数据发布器

@file mqtt_publisher.py
@brief 将比赛状态数据通过MQTT发布给客户端
@author Fudan EGA Team
@date 2026-02-08
@copyright Copyright (c) 2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).

功能说明:
    - 使用官方协议的 MQTT + Protobuf 格式
    - 定时发送比赛状态、机器人数据等
    - Topic 名称按官方规范：GameStatus, GlobalUnitStatus, RobotDynamicStatus 等

依赖:
    pip install paho-mqtt protobuf
"""

import json
import struct
import threading
import math
import time
from contextlib import contextmanager
from typing import TYPE_CHECKING, Callable, Optional

from google.protobuf.message import Message

# MQTT 客户端
try:
    import paho.mqtt.client as mqtt
except ImportError:
    print("请安装 paho-mqtt: pip install paho-mqtt")
    mqtt = None

# 为静态类型检查导入（仅在类型检查时导入，避免运行时依赖问题）
if TYPE_CHECKING:
    # 为类型检查导入 Client 类型别名，避免在类型注解中使用模块变量
    from paho.mqtt.client import Client as MQTTClient  # type: ignore

# Preserved RM26 protocol messages; no external sim/ import or sys.path mutation.
from ..protocol import robomaster_pb2 as pb
from ..protocol import rm27_base_pb2 as base_pb
from .custom_control import decode_custom_control
from .map_click_cmd import decode_map_click_cmd
from .performance_sync import INFANTRY_IDS, encode_performance_sample
from ..protocol.assembly_command import decode_assembly_command
from ..protocol.dart import decode_dart_command
from ..protocol.performance_command import decode_performance_command
from ..protocol.sentry_ctrl import decode_sentry_ctrl_command
from .commander_samples import COMMANDER_IDS
from .dart_status_sample import encode_dart_status_sample
from .sentry_status_sample import encode_sentry_status_sample
from .tech_core_motion_state_sample import HEAVY_IDS, encode_tech_core_motion_state_sample
from .rune_activate_command import encode_rune_activate_command
from .rune_result import rune_sync_fields, validate_rune_result


RUNE_START_SAMPLE = encode_rune_activate_command()
TRIGGERED_EVENT_PARAMS = {
    2: ("11", "111"),
    4: ("1", "2"),
    5: ("1", "2", "3", "4"),
    6: ("1", "2", "3", "4"),
    7: ("1", "2"),
    8: ("1", "2"),
    15: tuple("012345678"),
}
PARAMETERLESS_EVENT_IDS = (11, 12, 13, 14, 16)
TRIGGERED_EVENT_IDS = tuple(sorted((*TRIGGERED_EVENT_PARAMS, *PARAMETERLESS_EVENT_IDS, 1, 3)))
# Appendix 2 lists these robot IDs; 2 and 102 are reserved.
ELIMINATION_ROBOT_IDS = tuple(str(team + role) for team in (0, 100)
                              for role in (1, 3, 4, 5, 6, 7, 8, 9, 10, 11))


# These seats need a fresh pair of receipts even when a reset reuses both numbers.
_EPOCH_CHECKED_IDS = COMMANDER_IDS + HEAVY_IDS


class _SeatPrerequisite:
    """One ordinary QoS 1 receipt for this seat/round epoch, including changes away and back."""

    def __init__(self):
        self.entry = None

    @staticmethod
    def _confirmed(receipt):
        try:
            value = receipt.is_published()
            return value if type(value) is bool else None
        except (AttributeError, TypeError, RuntimeError, ValueError):
            return None

    def remember(self, generation, value, receipt) -> bool:
        # Later ticks must not bypass the first pending acknowledgement in this context.
        previous = self.entry
        if (previous is None or previous[:2] != (generation, value)
                or self._confirmed(previous[2]) is None):
            self.entry = generation, value, receipt
            return True
        return False

    def ready(self, generation, value):
        entry = self.entry
        return (entry is not None and entry[:2] == (generation, value)
                and self._confirmed(entry[2]) is True)


class MQTTPublisher:
    """
    MQTT 数据发布器

    已迁移的接收消息按本地《RoboMaster 2027 通信协议 V1.0.0》生成并发布。
    未迁移的 RM26 角色工具仍保留；不属于本次 RM27 支持范围。

    主要 Topic:
        - GameStatus: 比赛全局状态 (5Hz)
        - GlobalUnitStatus: 全局单位状态 (1Hz)
        - RobotDynamicStatus: 当前机器人实时数据 (10Hz)
        - Event: 事件通知
    """

    PERIODIC_LOG_TOPICS = {
        "GameStatus",
        "GlobalUnitStatus",
        "GlobalLogisticsStatus",
        "GlobalSpecialMechanism",
        "RobotStaticStatus",
        "RobotDynamicStatus",
        "RobotModuleStatus",
        "RobotInjuryStat",
        "RobotPosition",
        "Buff",
        "RobotPerformanceSelectionSync",
        "RuneStatusSync",
        "SentryStatusSync",
        "DartSelectTargetStatusSync",
        "AirSupportStatusSync",
        "TechCoreMotionStateSync",
        "DeployModeStatusSync",
        "RobotRespawnStatus",
        "RadarInfoToClient",
    }
    PENALTY_EFFECT_DEFAULT_SEC = 10  # PenaltyInfo 默认处罚时长 10 秒
    PENALTY_COUNT_DEFAULT = 1  # PenaltyInfo 默认处罚次数 1 次

    def __init__(
        self,
        state_manager,
        broker_host="127.0.0.1",
        broker_port=1883,
        client_id="rm_simulator",
        current_robot_id=1,
    ):
        """
        初始化 MQTT 发布器

        @param state_manager: 状态管理器，提供比赛数据
        @param broker_host: MQTT Broker 地址
        @param broker_port: MQTT Broker 端口
        @param client_id: 客户端 ID
        """
        self.state_manager = state_manager
        self.broker_host = broker_host
        self.broker_port = broker_port
        self.client_id = client_id

        # 使用在 TYPE_CHECKING 中声明的类型名（字符串前向引用）
        self.client: Optional["MQTTClient"] = None
        self.connected = False
        self.running = False
        self._workers = []
        self._stop_event = threading.Event()
        self._stopping = False
        # 当前机器人 ID 决定下行视角与“我的机器人”数据来源
        self.current_robot_id: Optional[int] = int(current_robot_id or 1)
        # Keep anonymous per-robot packets ordered with their sampled identity and round.
        self.connection_generation = 0  # Local console guard, never added to MQTT payloads.
        self._seat_generation = 0
        self._connection_lock = threading.RLock()
        self._status_publish_lock = threading.Lock()
        self._round_submitted = threading.Event()
        self._published_round = None
        self._round_status_receipt = None
        self._static_identity_receipt = None
        self._last_game_status_ok = False
        self._seat_round = _SeatPrerequisite()
        self._seat_identity = _SeatPrerequisite()
        self._awaiting_replay = False
        self._publish_log_context = threading.local()

        self._init_client()

    def _init_client(self):
        """初始化 MQTT 客户端"""
        if mqtt is None:
            print("MQTTPublisher: paho-mqtt 未安装，MQTT 功能禁用")
            return

        client_options = {"client_id": self.client_id}
        if hasattr(mqtt, "CallbackAPIVersion"):
            client_options["callback_api_version"] = mqtt.CallbackAPIVersion.VERSION1
        self.client = mqtt.Client(**client_options)
        self.client.on_connect = self._on_connect
        self.client.on_disconnect = self._on_disconnect
        self.client.on_subscribe = self._on_subscribe
        self.client.on_message = self._on_message

    def _on_connect(self, client, userdata, flags, rc):
        """连接回调"""
        if self._stopping:
            client.disconnect()
            return
        if rc == 0:
            with self._status_publish_lock:
                self._last_game_status_ok = False
                self._seat_round.entry = None
                self._seat_identity.entry = None
                self._published_round = None
                self._round_status_receipt = None
                self._static_identity_receipt = None
                with self._connection_lock:
                    self._awaiting_replay = self.connection_generation > 0
                    self.connection_generation += 1
                    self.connected = True
            print(
                "MQTTPublisher: 已连接到 "
                f"{self.broker_host}:{self.broker_port}, current_robot_id={self.current_robot_id}"
            )
            # 每次连接都订阅 RM27 已接入的请求及尚未迁移的工具主题。
            for topic in (
                "KeyboardMouseControl",
                "CustomControl",
                "MapClickCmd",
                "AssemblyCommand",
                "RobotPerformanceSelectionCommand",
                "CommonCommand",
                "HeroDeployModeEventCommand",
                "RuneActivateCommand",
                "DartCommand",
                "SentryCtrlCommand",
                "AirSupportCommand",
            ):
                client.subscribe(topic)
        else:
            print(f"MQTTPublisher: 连接失败, rc={rc}")

    def _on_subscribe(self, client, userdata, mid, granted_qos):
        # Paho resends pending QoS 1 messages *after* on_connect returns. The
        # network loop cannot process a SUBACK until it has queued that replay.
        # A grant or refusal both mark this ordering point, not business success.
        if self._awaiting_replay:
            with self._status_publish_lock:
                if client is self.client and self.connected and not self._stopping:
                    self._awaiting_replay = False

    def _on_disconnect(self, client, userdata, rc):
        """断开连接回调"""
        with self._connection_lock:
            self.connected = False
        print(f"MQTTPublisher: 连接断开, rc={rc}")

    def console_state(self):
        """Read the demo context and MQTT connection in one console snapshot."""
        with self._connection_lock:
            state = self.state_manager.get_state()
            state["sentryCtrlWait"] = self._sentry_ctrl_wait(
                (state["sentryCtrlGeneration"], state["currentRobotId"], state["gameStatus"]["current_round"]))
            state.update(mqttConnected=self.connected, mqttGeneration=self.connection_generation)
            return state

    def _sentry_ctrl_wait(self, context):
        # Non-blocking both on entry and under the publication locks. In
        # particular a callback cannot wait for its own Paho network loop.
        generation, robot_id, current_round = context
        if self._stopping or not self.connected or not self.client or not self.client.is_connected():
            return "MQTT 未连接，不能提交哨兵演示结果。"
        if self._awaiting_replay or not self._seat_round.ready(generation, current_round):
            return "等待当前局次的 MQTT 确认，确认后请重新提交。"
        if robot_id != self.current_robot_id or not self._seat_identity.ready(generation, robot_id):
            return "等待当前机器人静态身份的 MQTT 确认，确认后请重新提交。"
        return ""

    def _request_is_current(self, client, connection, seat):
        # Caller holds the seat and connection locks, in that order.
        return (not self._stopping and self.connected and client is self.client and client.is_connected()
                and connection == self.connection_generation and seat == self._seat_generation)

    def _receive_observed_request(self, client, msg):
        """Inspect requests with no local gameplay action or immediate reply."""
        connection = self.connection_generation
        seat = self._seat_generation
        context = self.state_manager.request_context()
        topic = msg.topic
        if getattr(msg, "retain", False):
            print(f"MQTTPublisher: 忽略 {topic} 留存报文")
            return
        qos = getattr(msg, "qos", 0)
        if isinstance(qos, bool) or not isinstance(qos, int) or qos not in (0, 1):
            raise ValueError("QoS 超过协议范围")
        # Parse outside the locks. These requests carry no seat or round.
        if topic == "AssemblyCommand":
            message = base_pb.AssemblyCommand
            values = decode_assembly_command(topic, msg.payload)
        elif topic == "DartCommand":
            message = base_pb.DartCommand
            values = decode_dart_command(msg.payload)
        elif topic == "RobotPerformanceSelectionCommand":
            message = base_pb.RobotPerformanceSelectionCommand
            values = decode_performance_command(msg.payload)
        else:
            raise ValueError("未识别的请求主题")
        fields = {f.name: values[f.name] for f in message.DESCRIPTOR.fields if f.name in values}
        detail = json.dumps(fields, separators=(",", ":"))
        with self._status_publish_lock, self._connection_lock:
            if not self._request_is_current(client, connection, seat):
                raise ValueError("连接或选席已变化，旧请求已丢弃")
            if topic in ("AssemblyCommand", "DartCommand"):
                self.state_manager.record_observed_request(
                    topic, detail, robot_id=self.current_robot_id, expected_context=context)
                return
            self.state_manager.record_performance_request(
                fields, robot_id=self.current_robot_id, expected_context=context)
        print(f"MQTTPublisher: RobotPerformanceSelectionCommand 格式通过，{detail}")

    def _receive_sentry_request(self, client, msg):
        # No sender, round or request sequence is present on the wire. Only
        # fence changes after local receipt, without inferring an authorized seat.
        connection = self.connection_generation
        seat = self._seat_generation
        context = self.state_manager.request_context()
        if getattr(msg, "retain", False):
            print("MQTTPublisher: 忽略 SentryCtrlCommand 留存报文")
            return
        if getattr(msg, "qos", 0) not in (0, 1):
            raise ValueError("QoS 超过协议范围")
        if reason := self._sentry_ctrl_wait(context):
            raise ValueError(reason)
        command_id = decode_sentry_ctrl_command(msg.payload)
        with self._status_publish_lock, self._connection_lock:
            if not self._request_is_current(client, connection, seat):
                raise ValueError("连接或选席已变化，旧请求已丢弃")
            if reason := self._sentry_ctrl_wait(context):
                raise ValueError(reason)
            effect = self.state_manager.submit_sentry_result(
                command_id, 0, robot_id=self.current_robot_id, expected_context=context,
                enqueue=self._enqueue_sentry_result)
        print(f"MQTTPublisher: SentryCtrlCommand command_id={command_id} name={effect['command_name']}")

    def _receive_rune_request(self, client, msg):
        # The legacy fixture has no seat, round or request ID. Fence changes
        # after local receipt, including switching away and back while queued.
        connection = self.connection_generation
        seat = self._seat_generation
        team = self._current_team_name()
        context = self.state_manager.rune_request_context(team)
        if (getattr(msg, "retain", False) or not isinstance(msg.payload, (bytes, bytearray))
                or msg.payload != RUNE_START_SAMPLE):
            print("MQTTPublisher: 忽略留存或非标准的 RuneActivateCommand 测试包")
            return
        with self._status_publish_lock, self._connection_lock:
            if not self._request_is_current(client, connection, seat):
                print("MQTTPublisher: 连接或选席已变化，忽略机关开启请求")
                return
            self.state_manager.activate_rune(team=team, expected_request=context)
        print("MQTTPublisher: 已开始手动机关样本")

    @staticmethod
    def _receive_map_click_cmd(msg):
        # This trigger has no sender, round or request ID. A retained replay
        # is not a new click. Never infer authorization or echo MapClickInfo.
        if getattr(msg, "retain", False):
            print("MQTTPublisher: 忽略 MapClickCmd 留存报文")
            return
        try:
            fields = decode_map_click_cmd(msg.payload)
        except ValueError as exc:
            print(f"MQTTPublisher: 拒绝 MapClickCmd，{exc}")
            return

        # Log only present fields in protocol order, including all seven IDs.
        ordered = {f.name: fields[f.name] for f in base_pb.MapClickCmd.DESCRIPTOR.fields if f.name in fields}
        if "robot_id" in ordered:
            ordered["robot_id"] = list(ordered["robot_id"])
        detail = json.dumps(ordered, separators=(",", ":"), allow_nan=False)
        print(f"MQTTPublisher: MapClickCmd 格式通过，{detail}")

    def _on_message(self, client, userdata, msg):
        """消息接收回调 - 处理客户端发来的控制指令"""
        if msg.topic in ("AssemblyCommand", "DartCommand", "RobotPerformanceSelectionCommand"):
            try:
                self._receive_observed_request(client, msg)
            except ValueError as exc:
                print(f"MQTTPublisher: 拒绝 {msg.topic}，{exc}")
            except Exception as exc:
                print(f"MQTTPublisher: 处理 {msg.topic} 请求失败，{exc}")
            return
        if msg.topic == "MapClickCmd":
            self._receive_map_click_cmd(msg)
            return
        if msg.topic == "CustomControl":
            # Only inspect the desktop payload. No controller interpretation or robot action.
            try:
                data = decode_custom_control(msg.payload)
            except ValueError as exc:
                print(f"MQTTPublisher: 拒绝 CustomControl，{exc}")
            else:
                detail = "未提供 data" if data is None else f"data 为 {len(data)} 字节"
                print(f"MQTTPublisher: CustomControl 格式通过，{detail}")
            return
        if msg.topic == "SentryCtrlCommand":
            try:
                self._receive_sentry_request(client, msg)
            except ValueError as exc:
                print(f"MQTTPublisher: 拒绝 SentryCtrlCommand，{exc}")
            except Exception as exc:
                print(f"MQTTPublisher: 处理哨兵干预请求失败，{exc}")
            return
        if msg.topic == "RuneActivateCommand":
            try:
                self._receive_rune_request(client, msg)
            except ValueError as exc:
                print(f"MQTTPublisher: 拒绝机关开启请求，{exc}")
            except Exception as exc:
                print(f"MQTTPublisher: 处理机关开启请求失败，{exc}")
            return
        print(f"MQTTPublisher: 收到消息 [{msg.topic}]: {len(msg.payload)} bytes")
        topic = msg.topic
        payload = msg.payload

        if topic not in {
            "KeyboardMouseControl",
            "CommonCommand",
            "HeroDeployModeEventCommand",
            "AirSupportCommand",
        }:
            return

        cmd_type = None
        param = None
        robot_index = None

        if pb is None or not isinstance(payload, (bytes, bytearray)):
            return

        if topic == "KeyboardMouseControl":
            try:
                control = pb.KeyboardMouseControl()
                control.ParseFromString(payload)
                print(
                    "MQTTPublisher: KeyboardMouseControl "
                    f"mouse=({control.mouse_x},{control.mouse_y},{control.mouse_z}) "
                    f"buttons=({control.left_button_down},{control.right_button_down},{control.mid_button_down}) "
                    f"keyboard=0x{control.keyboard_value:04x}"
                )
            except Exception as e:
                print(f"MQTTPublisher: KeyboardMouseControl parse error - {e}")
            return

        if topic == "CommonCommand":
            try:
                command = pb.CommonCommand()
                command.ParseFromString(payload)
                cmd_type = int(command.cmd_type)
                param = int(command.param)
            except Exception as e:
                print(f"MQTTPublisher: CommonCommand parse error - {e}")
                return

        if topic == "HeroDeployModeEventCommand":
            try:
                command = pb.HeroDeployModeEventCommand()
                command.ParseFromString(payload)
                status = 1 if int(command.mode) == 1 else 0
                team_name = self._current_team_name()
                print(
                    "MQTTPublisher: HeroDeployModeEventCommand "
                    f"mode={command.mode} -> status={status}"
                )
                if hasattr(self.state_manager, "set_deploy_mode_status"):
                    self.state_manager.set_deploy_mode_status(status, team_name)
                if hasattr(self.state_manager, "log_deploy_mode_publish"):
                    self.state_manager.log_deploy_mode_publish(
                        status, source="MQTT", team=team_name
                    )
                self.publish_deploy_mode_status_sync(status, team=team_name)
            except Exception as e:
                print(f"MQTTPublisher: HeroDeployModeEventCommand parse error - {e}")
            return

        if topic == "AirSupportCommand":
            try:
                command = pb.AirSupportCommand()
                command.ParseFromString(payload)
                if hasattr(self.state_manager, "handle_air_support_command"):
                    self.state_manager.handle_air_support_command(
                        self._current_team_name(), command.command_id
                    )
                self._publish_air_support_status_sync(self.state_manager.get_state())
                command_name = {
                    0: "cancel",
                    1: "free",
                    2: "paid",
                }.get(int(command.command_id), "unknown")
                print(
                    "MQTTPublisher: AirSupportCommand "
                    f"command_id={command.command_id} name={command_name}"
                )
            except Exception as e:
                print(f"MQTTPublisher: AirSupportCommand parse error - {e}")
            return

        # 2) 解析 param -> robot_index
        if param is not None:
            try:
                idx = int(param)
            except Exception:
                idx = None

            robot_ids = []
            try:
                robot_ids = getattr(
                    self.state_manager, "robot_ids", None
                ) or self.state_manager.get_state().get("robotIds", [])
            except Exception:
                robot_ids = []

            if idx is not None and 0 <= idx < len(robot_ids):
                robot_index = idx
            else:
                # 尝试以 param 作为 robot_id 查找索引
                try:
                    if robot_ids:
                        # 容错匹配（字符串/数字）
                        sval = str(param)
                        for i, rid in enumerate(robot_ids):
                            if str(rid) == sval:
                                robot_index = i
                                break
                except Exception:
                    robot_index = None

        # 3) 处理命令类型
        try:
            if int(cmd_type) == 3:
                # 确认复活
                if robot_index is None:
                    print(
                        "MQTTPublisher: CommonCommand cmd_type=3 received but robot_index unresolved"
                    )
                else:
                    state = self.state_manager.get_state()
                    respawn_info = state.get("respawnInfo", {})
                    robot_ids = state.get("robotIds", [])
                    robot_id = None
                    if 0 <= robot_index < len(robot_ids):
                        robot_id = robot_ids[robot_index]

                    info = (
                        respawn_info.get(robot_id, {}) if robot_id is not None else None
                    )
                    if info and info.get("is_pending"):
                        current = int(info.get("current_progress", 0))
                        total = int(info.get("total_progress", 0))
                        # 满条时允许执行免费复活，恢复 10% HP
                        if total > 0 and current >= total:
                            try:
                                if hasattr(
                                    self.state_manager, "global_unit_status"
                                ) and isinstance(
                                    self.state_manager.global_unit_status, dict
                                ):
                                    hp_list = self.state_manager.global_unit_status.get(
                                        "robot_health", []
                                    )
                                    if 0 <= robot_index < len(hp_list):
                                        limits = self.state_manager.global_unit_status.get("robot_max_hp", [])
                                        max_hp = (limits[robot_index] if robot_index < len(limits)
                                                  else getattr(self.state_manager, "_default_robot_max_hp", 1000))
                                        hp_list[robot_index] = (max_hp + 5) // 10
                                        self.state_manager.global_unit_status[
                                            "robot_health"
                                        ] = hp_list
                            except Exception as e:
                                print(
                                    f"MQTTPublisher: error setting robot HP on confirm respawn - {e}"
                                )

                            try:
                                if hasattr(
                                    self.state_manager, "respawn_info"
                                ) and isinstance(self.state_manager.respawn_info, dict):
                                    rinfo = self.state_manager.respawn_info.get(
                                        robot_id, {}
                                    )
                                    rinfo["is_dead"] = False
                                    rinfo["is_pending"] = False
                                    rinfo["current_progress"] = total
                                    rinfo["can_free"] = False
                                    rinfo["notified_complete"] = False
                                    self.state_manager.respawn_info[robot_id] = rinfo
                                elif hasattr(self.state_manager, "set_respawn_info"):
                                    self.state_manager.set_respawn_info(
                                        robot_id,
                                        {
                                            "is_dead": False,
                                            "is_pending": False,
                                            "current_progress": total,
                                            "can_free": False,
                                            "notified_complete": False,
                                        },
                                    )
                            except Exception:
                                pass

                            ev = {
                                "type": "robot_respawn_status",
                                "robot_id": robot_id,
                                "robot_index": robot_index,
                                "is_pending": False,
                                "is_dead": False,
                                "current_progress": total,
                                "total_progress": total,
                                "timestamp": int(time.time() * 1000),
                            }
                            try:
                                if hasattr(
                                    self.state_manager, "event_queue"
                                ) and isinstance(self.state_manager.event_queue, list):
                                    self.state_manager.event_queue.append(ev)
                                elif hasattr(self.state_manager, "push_event"):
                                    self.state_manager.push_event(ev)
                                elif hasattr(self.state_manager, "enqueue_event"):
                                    self.state_manager.enqueue_event(ev)
                                else:
                                    try:
                                        getattr(
                                            self.state_manager,
                                            "get_events",
                                            lambda: None,
                                        )()
                                    except Exception:
                                        pass
                            except Exception:
                                pass

                            print(
                                f"MQTTPublisher: Confirmed respawn (free) for robot_index={robot_index} robot_id={robot_id}"
                            )

            elif int(cmd_type) == 4:
                # 兑换立即复活
                if robot_index is None:
                    print(
                        "MQTTPublisher: CommonCommand cmd_type=4 received but robot_index unresolved"
                    )
                else:
                    try:
                        res = False
                        if hasattr(self.state_manager, "exchange_immediate_respawn"):
                            res = bool(
                                self.state_manager.exchange_immediate_respawn(
                                    robot_index
                                )
                            )
                        print(
                            f"MQTTPublisher: exchange_immediate_respawn(robot_index={robot_index}) -> {res}"
                        )
                    except Exception as e:
                        print(f"MQTTPublisher: exchange_immediate_respawn error - {e}")

        except Exception as e:
            print(
                f"MQTTPublisher: Error handling CommonCommand cmd_type={cmd_type} param={param} - {e}"
            )

    def connect(self) -> bool:
        """连接到 MQTT Broker"""
        if self.client is None:
            return False

        try:
            self.client.connect(self.broker_host, self.broker_port, keepalive=60)
            self.client.loop_start()
            return True
        except Exception as e:
            print(f"MQTTPublisher: 连接失败 - {e}")
            return False

    def disconnect(self):
        """断开连接"""
        with self._connection_lock:
            self.connected = False
        if self.client:
            try:
                self.client.disconnect()
            finally:
                self.client.loop_stop()
                self.connected = False

    def start(self):
        """启动发布循环"""
        if self.running:
            return True
        self._stopping = False
        self._stop_event.clear()
        if not self.connect():
            print("MQTTPublisher: 无法启动，连接失败")
            return False

        self.running = True
        # 启动多个发送线程，不同频率
        self._workers = [
            threading.Thread(target=self._publish_loop_5hz, daemon=True),
            threading.Thread(target=self._publish_loop_1hz, daemon=True),
            threading.Thread(target=self._publish_loop_10hz, daemon=True),
        ]
        for worker in self._workers:
            worker.start()
        print(
            "MQTTPublisher: 发布循环已启动 "
            f"(current_robot_id={self.current_robot_id})"
        )
        return True

    def stop(self):
        """停止发布"""
        self.running = False
        with self._connection_lock:
            self._stopping = True
        self._stop_event.set()
        try:
            self.disconnect()
        finally:
            for worker in self._workers:
                if worker is not threading.current_thread():
                    worker.join(timeout=2)
        print("MQTTPublisher: 已停止")

    # =========================================================================
    # 发布循环
    # =========================================================================

    def _publish_loop_5hz(self):
        """5Hz 发布循环 - GameStatus"""
        while self.running:
            try:
                if self.connected:
                    with self._status_publish_lock, self._periodic_publish_log_scope():
                        state = self.state_manager.get_state()
                        self._publish_game_status(state)
            except Exception as e:
                print(f"MQTTPublisher: 5Hz 发布错误 - {e}")
            self._stop_event.wait(0.2)

    def _publish_loop_1hz(self):
        """1Hz 发布循环 - 低频全局状态"""
        while self.running:
            try:
                if self.connected:
                    with self._status_publish_lock, self._periodic_publish_log_scope():
                        state = self.state_manager.get_state(include_rune_action=True)
                        self._publish_robot_static_status(state)
                        same_round = state["gameStatus"]["current_round"] == self._published_round
                        if same_round:
                            if state["globalSpecialMechanismPublishing"]:
                                self._publish_global_special_mechanism(state)
                            if state["robotInjuryPublishing"]:
                                self._publish_robot_injury_stat(state)
                            if state["robotRespawnPublishing"]:
                                self._publish_robot_respawn_status(state)
                        if state.get("robotModulePublishing", True):
                            self._publish_robot_module_status(state)
                        self._publish_global_unit_status(state)
                        self._publish_global_logistics_status(
                            state.get("globalLogisticsStatus", state["gameStatus"])
                        )
                        # Preserve the exact prerequisites from this tick across the lock-free wait.
                        round_receipt = self._round_status_receipt
                        identity_receipt = self._static_identity_receipt
                        ready = same_round and self._last_game_status_ok and identity_receipt is not None
                    if ready:
                        self._publish_seat_sync(state, round_receipt, identity_receipt)
            except Exception as e:
                print(f"MQTTPublisher: 1Hz 发布错误 - {e}")
            self._stop_event.wait(1.0)

    def _publish_dynamic_tick(self) -> Optional[Callable[[float], object]]:
        """Publish a fresh anonymous sample, or return the prerequisite to wait on outside the lock."""
        with self._status_publish_lock, self._periodic_publish_log_scope():
            if (not self.connected or self._awaiting_replay or not self._last_game_status_ok
                    or self._round_status_receipt is None or self._static_identity_receipt is None):
                return None
            for receipt in (self._round_status_receipt, self._static_identity_receipt):
                if not receipt.is_published():
                    return receipt.wait_for_publish
            state = self.state_manager.get_state()
            if state["gameStatus"]["current_round"] != self._published_round:
                # The 5 Hz worker submits under this same lock. Its notification
                # cannot be lost between checking the round and beginning the wait.
                self._round_submitted.clear()
                return self._round_submitted.wait
            if state["currentRobotId"] == self.current_robot_id:
                self._publish_robot_dynamic_status(state)
        return None

    def _publish_loop_10hz(self):
        """10Hz RobotDynamicStatus, table 2-1 of the fixed 2027 protocol."""
        period = 0.1
        deadline = time.monotonic()
        while self.running:
            try:
                if self.connected:
                    wait_for_ready = self._publish_dynamic_tick()
                    if wait_for_ready is not None:
                        # A new round or PUBACK can arrive just after a tick.
                        # Recheck with a fresh snapshot and never catch up in a burst.
                        wait_for_ready(period)
                        deadline = time.monotonic()
                        continue
            except Exception as e:
                print(f"MQTTPublisher: 10Hz 发布错误 - {e}")
            # Keep processing time and Windows timer jitter out of the next
            # period. After an overrun resume with fresh data, never a burst.
            deadline += period
            now = time.monotonic()
            if deadline <= now:
                deadline = now + period
            if self._stop_event.wait(deadline - now):
                break

    # =========================================================================
    # 消息发布方法
    # =========================================================================

    @staticmethod
    def _publish_accepted(result) -> bool:
        rc = getattr(result, "rc", None)
        return isinstance(rc, int) and not isinstance(rc, bool) and rc == mqtt.MQTT_ERR_SUCCESS

    def _publish(self, topic: str, payload: bytes, qos: int = 1):
        """发布消息到指定 Topic"""
        should_log = self._should_log_publish(topic)
        # 高频周期 topic（尤其是 10 Hz 的 RadarInfoToClient）关闭日志后，
        # 连 Protobuf 转 JSON 的格式化开销也应跳过。
        payload_log = (
            self._format_publish_payload_for_log(topic, payload)
            if should_log
            else ""
        )
        if self.client and self.connected:
            result = self.client.publish(topic, payload, qos=qos)
            if should_log:
                if not self._publish_accepted(result):
                    rc = getattr(result, "rc", None)
                    print(f"MQTTPublisher: 发布 [{topic}] 失败 rc={rc}")
                else:
                    print(f"MQTTPublisher: 发布 [{topic}] qos={qos} payload={payload_log}")
            return result
        else:
            if should_log:
                print(
                    f"MQTTPublisher: drop {topic}, MQTT not connected, "
                    f"payload={payload_log}"
                )

    # 过滤周期新信息
    @contextmanager
    def _periodic_publish_log_scope(self):
        previous = bool(getattr(self._publish_log_context, "periodic", False))
        self._publish_log_context.periodic = True
        try:
            yield
        finally:
            self._publish_log_context.periodic = previous

    def _should_log_publish(self, topic: str) -> bool:
        is_periodic_scope = bool(
            getattr(self._publish_log_context, "periodic", False)
        )
        if is_periodic_scope and topic in self.PERIODIC_LOG_TOPICS:
            return False
        return True

    @staticmethod
    def _normalize_team_name(team) -> str:
        normalized = str(team or "red").strip().lower()
        return "blue" if normalized == "blue" else "red"

    # 发送mqtt消息日志 用于测试
    @staticmethod
    def _truncate_log_text(text: str, limit: int = 600) -> str:
        if len(text) <= limit:
            return text
        return text[: limit - 3] + "..."

    @classmethod
    def _message_field_to_log_value(cls, value):
        if isinstance(value, Message):
            return cls._message_to_log_dict(value)
        if isinstance(value, (bytes, bytearray)):
            raw = bytes(value)
            hex_value = raw.hex(" ")
            if len(raw) > 32:
                return f"{hex_value[:95]}... ({len(raw)} bytes)"
            return hex_value
        if isinstance(value, list):
            return [cls._message_field_to_log_value(item) for item in value]
        return value

    @classmethod
    def _message_to_log_dict(cls, message: Message) -> dict:
        if isinstance(message, (base_pb.RobotPerformanceSelectionSync, base_pb.SentryStatusSync,
                                base_pb.TechCoreMotionStateSync)):
            return cls._sample_fields(message)
        log_dict = {}
        for field in message.DESCRIPTOR.fields:
            value = getattr(message, field.name)
            is_repeated = getattr(field, "label", None) == getattr(field, "LABEL_REPEATED", None)
            if not is_repeated:
                is_repeated = getattr(field, "is_repeated", False)

            if is_repeated:
                log_dict[field.name] = [
                    cls._message_field_to_log_value(item) for item in value
                ]
            else:
                log_dict[field.name] = cls._message_field_to_log_value(value)
        return log_dict

    @staticmethod
    def _sample_fields(message):
        # Read back the exact optional fields, including binary32 rounding.
        return {field.name: list(value) if field.is_repeated or isinstance(value, bytes) else value
                for field, value in message.ListFields()}

    @classmethod
    def _format_publish_payload_for_log(cls, topic: str, payload: bytes) -> str:
        if not isinstance(payload, (bytes, bytearray)):
            return cls._truncate_log_text(repr(payload))

        if pb is None:
            return f"<{len(payload)} bytes>"

        message_cls = getattr(base_pb, topic, None) or getattr(pb, topic, None)
        if message_cls is None:
            return f"<{len(payload)} bytes>"

        try:
            message = message_cls()
            message.ParseFromString(bytes(payload))
            payload_dict = (cls._sample_fields(message) if topic in ("RobotPosition", "RuneStatusSync", "SentryCtrlResult")
                            else cls._message_to_log_dict(message))
            if topic == "Event" and not message.HasField("param"):
                payload_dict.pop("param", None)
            return cls._truncate_log_text(
                json.dumps(payload_dict, ensure_ascii=False, separators=(",", ":"))
            )
        except Exception as exc:
            return f"<{len(payload)} bytes, decode_error={exc}>"

    def _publish_game_status(self, state: dict):
        """
        发布比赛状态

        Topic: GameStatus
        """
        self._last_game_status_ok = False
        if pb is None or self._awaiting_replay:
            return

        # 周期发布传入完整状态，确保阶段和结算结果来自同一个快照。保留
        # 直接传 gameStatus 的兼容路径，避免已有调试脚本失效。
        if isinstance(state.get("gameStatus"), dict):
            status = state["gameStatus"]
        else:
            status = state

        msg = base_pb.GameStatus()
        msg.current_round = status.get("current_round", 1)
        msg.total_rounds = status.get("total_rounds", 2)
        msg.red_score = status.get("red_score", 0)
        msg.blue_score = status.get("blue_score", 0)
        msg.current_stage = status.get("current_stage", 0)
        msg.stage_countdown_sec = status.get("stage_countdown_sec", 0)
        msg.stage_elapsed_sec = status.get("stage_elapsed_sec", 0)
        msg.is_paused = bool(status.get("is_paused", False))

        # 非结算阶段不能根据实时比分猜测胜负；255 表示尚未结算。
        if int(status.get("current_stage", 0)) != 5:
            msg.game_result = 255
            msg.end_reason = 255
        else:
            winner = int(status.get("game_result", 255))
            if winner in (0, 1, 2):
                msg.game_result = winner
            end_reason = int(status.get("end_reason", 255))
            if end_reason != 255:
                msg.end_reason = end_reason

        result = None
        try:
            result = self._publish("GameStatus", msg.SerializeToString())
        finally:
            self._last_game_status_ok = self._publish_accepted(result)
            if self._last_game_status_ok and status.get("current_round") == msg.current_round:
                first = self._seat_round.remember(state.get("sentryCtrlGeneration"), msg.current_round, result)
                # A new seat/round context replaces even a pending ticket from before a reset.
                if first and self.current_robot_id in _EPOCH_CHECKED_IDS:
                    self._round_status_receipt = result
            else:
                self._seat_round.entry = None
        if self._published_round != msg.current_round:
            self._published_round = None
            self._round_status_receipt = None
            if self._last_game_status_ok:
                self._published_round = msg.current_round
                self._round_status_receipt = result
                self._round_submitted.set()
        return result

    def _publish_global_unit_status(self, state: dict):
        """2027 2.2.4: fixed R/B outposts and an ally/enemy 8-robot view."""
        status = state.get("globalUnitStatus", {})
        ally = "blue" if int(self.current_robot_id or 1) >= 100 else "red"
        enemy = "red" if ally == "blue" else "blue"
        health, bullets, _ = self._resolve_protocol_robot_value_maps(state)
        msg = base_pb.GlobalUnitStatus()
        msg.base_health = int(status[f"{ally}_base_health"])
        msg.enemy_base_health = int(status[f"{enemy}_base_health"])
        # R and B refer to fixed map entities, not the current ally perspective.
        msg.outpost_R_health = int(status["red_outpost_health"])
        msg.outpost_B_health = int(status["blue_outpost_health"])
        ally_offset = 100 if ally == "blue" else 0
        enemy_offset = 100 if enemy == "blue" else 0
        # P-002: ammunition covers only the allied half of the health roster.
        roster = (1, 3, 4, 7)
        msg.robot_health.extend(health[rid + ally_offset] for rid in roster)
        msg.robot_health.extend(health[rid + enemy_offset] for rid in roster)
        msg.robot_bullets.extend(bullets[rid + ally_offset] for rid in roster)
        # Control states, damage and CP are outside this basic-data migration.
        # Their optional fields are absent instead of carrying old RM26 values.
        self._publish("GlobalUnitStatus", msg.SerializeToString())

    def _publish_global_logistics_status(self, logistics_status):
        if pb is None:
            return

        msg = base_pb.GlobalLogisticsStatus()
        team_prefix = "blue" if (self.current_robot_id or 1) >= 100 else "red"
        msg.remaining_economy = int(logistics_status.get(f"{team_prefix}_economy", 0))
        msg.total_economy_obtained = int(
            logistics_status.get(
                f"{team_prefix}_total_economy_obtained",
                msg.remaining_economy,
            )
        )
        msg.tech_level = int(logistics_status.get(f"{team_prefix}_tech_level", 1))
        msg.encryption_level = int(
            logistics_status.get(f"{team_prefix}_encryption_level", 1)
        )
        self._publish("GlobalLogisticsStatus", msg.SerializeToString())

    def _publish_global_special_mechanism(self, state: dict):
        sample = state["globalSpecialMechanism"]
        if sample is not None:
            msg = base_pb.GlobalSpecialMechanism(**sample)
            self._publish("GlobalSpecialMechanism", msg.SerializeToString())

    def _publish_robot_injury_stat(self, state: dict):
        robot_id = state["currentRobotId"]
        fixtures = state["robotInjuryStats"]
        stats = fixtures.get(robot_id, fixtures.get(str(robot_id)))
        if stats is None:
            return
        msg = base_pb.RobotInjuryStat(**stats)
        self._publish("RobotInjuryStat", msg.SerializeToString())

    def _publish_robot_respawn_status(self, state: dict):
        fixture = state["robotRespawnStatuses"].get(state["currentRobotId"])
        if fixture is not None:
            msg = base_pb.RobotRespawnStatus(**fixture)
            self._publish("RobotRespawnStatus", msg.SerializeToString())

    def _seat_snapshot_id(self, state: dict, allowed_ids):
        """Use a single seat, snapshot and static identity for the whole 1 Hz tick."""
        robot_id = state.get("currentRobotId")
        if type(robot_id) is not int or robot_id not in allowed_ids:
            return
        static = state.get("robotStaticStatus")
        owner = static.get("robot_id") if isinstance(static, dict) else None
        if (type(self.current_robot_id) is not int or type(owner) is not int
                or self.current_robot_id != robot_id or owner != robot_id):
            return
        return robot_id

    def _publish_robot_path_plan_info(self, state: dict):
        if pb is None:
            return

        info = state.get("robotPathPlanInfo", {})
        sender_id = int(info.get("sender_id", 7))
        if sender_id <= 0:
            sender_id = 7

        msg = pb.RobotPathPlanInfo()
        msg.intention = max(1, min(3, int(info.get("intention", 1))))
        msg.start_pos_x = max(0, int(info.get("start_pos_x", 0)))
        msg.start_pos_y = max(0, int(info.get("start_pos_y", 0)))
        for value in info.get("offset_x", []):
            msg.offset_x.append(int(value))
        for value in info.get("offset_y", []):
            msg.offset_y.append(int(value))
        msg.sender_id = sender_id
        self._publish("RobotPathPlanInfo", msg.SerializeToString())

    def _resolve_current_robot_index(self, state: dict) -> int:
        robot_ids = list(state.get("robotIds", []))
        if not robot_ids:
            return 0

        target_robot_id = self.current_robot_id or robot_ids[0]
        try:
            return robot_ids.index(target_robot_id)
        except ValueError:
            self.current_robot_id = robot_ids[0]
            return 0

    def _radar_robot_order(self):
        red_order = [1, 2, 3, 4, 6, 7]
        blue_order = [101, 102, 103, 104, 106, 107]
        return red_order + blue_order if (self.current_robot_id or 1) >= 100 else blue_order + red_order

    def _current_team_name(self) -> str:
        return "blue" if int(self.current_robot_id or 1) >= 100 else "red"

    def select_robot(self, robot_id):
        with self._status_publish_lock:
            self.state_manager.select_robot(robot_id)
            if self.current_robot_id != robot_id:
                self._static_identity_receipt = None
                self.current_robot_id = robot_id
                self._seat_generation += 1

    @staticmethod
    def _global_unit_protocol_robot_ids(team_name: str):
        if str(team_name).strip().lower() == "blue":
            return [101, 102, 103, 104, 106, 107]
        return [1, 2, 3, 4, 6, 7]

    @staticmethod
    def _global_unit_protocol_robot_aliases(protocol_robot_id: int):
        return []

    def _resolve_protocol_robot_value_maps(self, state: dict):
        global_status = state.get("globalUnitStatus", {})
        robot_ids = list(
            state.get("robotIds", getattr(self.state_manager, "robot_ids", []))
        )
        robot_health = list(global_status.get("robot_health", []))
        robot_bullets = list(global_status.get("robot_bullets", []))

        default_hp = int(
            getattr(self.state_manager, "_default_robot_max_hp", 600) or 600
        )
        health_by_robot_id = {}
        bullets_by_robot_id = {}

        for index, robot_id in enumerate(robot_ids):
            try:
                rid = int(robot_id)
            except Exception:
                continue
            health_by_robot_id[rid] = (
                int(robot_health[index]) if index < len(robot_health) else default_hp
            )
            bullets_by_robot_id[rid] = (
                int(robot_bullets[index]) if index < len(robot_bullets) else 0
            )

        return health_by_robot_id, bullets_by_robot_id, default_hp

    def _build_protocol_global_unit_robot_values(self, state: dict, team_name: str):
        (
            health_by_robot_id,
            bullets_by_robot_id,
            default_hp,
        ) = self._resolve_protocol_robot_value_maps(state)

        health_values = []
        bullet_values = []
        for protocol_robot_id in self._global_unit_protocol_robot_ids(team_name):
            source_robot_id = protocol_robot_id
            if source_robot_id not in health_by_robot_id:
                for alias_robot_id in self._global_unit_protocol_robot_aliases(
                    protocol_robot_id
                ):
                    if alias_robot_id in health_by_robot_id:
                        source_robot_id = alias_robot_id
                        break

            health_values.append(
                int(health_by_robot_id.get(source_robot_id, default_hp))
            )
            bullet_values.append(int(bullets_by_robot_id.get(source_robot_id, 0)))

        return health_values, bullet_values

    def _publish_robot_static_status(self, state: dict):
        if pb is None or self._awaiting_replay:
            return
        static_status = dict(state.get("robotStaticStatus", {}))

        msg = base_pb.RobotStaticStatus()
        msg.connection_state = max(0, int(static_status.get("connection_state", 1)))
        msg.field_state = max(0, int(static_status.get("field_state", 0)))
        msg.alive_state = max(0, int(static_status.get("alive_state", 1)))
        msg.robot_id = max(1, int(static_status.get("robot_id", self.current_robot_id or 1)))
        # P-003: use the read RM26 simulator's convention as instructed by user.
        msg.robot_type = int(static_status.get("robot_type", msg.robot_id % 100))
        msg.performance_system_shooter = max(
            0, int(static_status.get("performance_system_shooter", 1))
        )
        msg.performance_system_chassis = max(
            0, int(static_status.get("performance_system_chassis", 1))
        )
        msg.level = max(0, int(static_status.get("level", 1)))
        if "max_health" in static_status:
            msg.max_health = static_status["max_health"]
        if "max_heat" in static_status:
            msg.max_heat = static_status["max_heat"]
        if "heat_cooldown_rate" in static_status:
            msg.heat_cooldown_rate = static_status["heat_cooldown_rate"]
        if "max_power" in static_status:
            msg.max_power = static_status["max_power"]
        if "max_buffer_energy" in static_status:
            msg.max_buffer_energy = static_status["max_buffer_energy"]
        if "max_chassis_energy" in static_status:
            msg.max_chassis_energy = static_status["max_chassis_energy"]
        receipt = None
        try:
            receipt = self._publish("RobotStaticStatus", msg.SerializeToString())
        finally:
            if (msg.HasField("robot_id") and static_status.get("robot_id") == msg.robot_id == self.current_robot_id
                    and self._publish_accepted(receipt)):
                first = self._seat_identity.remember(state.get("sentryCtrlGeneration"), msg.robot_id, receipt)
                if first and msg.robot_id in _EPOCH_CHECKED_IDS:
                    self._static_identity_receipt = receipt
            else:
                self._seat_identity.entry = None
        if (not msg.HasField("robot_id") or msg.robot_id != self.current_robot_id
                or not self._publish_accepted(receipt)):
            self._static_identity_receipt = None
        elif self._static_identity_receipt is None:
            self._static_identity_receipt = receipt
        publish_source = (
            "periodic-1hz"
            if bool(getattr(self._publish_log_context, "periodic", False))
            else "event"
        )
        if publish_source == "event":
            print(
                "MQTTPublisher: RobotStaticStatus sent "
                f"source={publish_source} robot_id={msg.robot_id} "
                f"level={msg.level} robot_type={msg.robot_type} "
                f"max_health={static_status.get('max_health')} max_heat={static_status.get('max_heat')}"
            )

    def publish_robot_static_status(self, state: Optional[dict] = None):
        with self._status_publish_lock:
            source = state or self.state_manager.get_state()
            return self._publish_robot_static_status(source)

    def _publish_robot_dynamic_status(self, state: dict):
        if pb is None:
            return
        dynamic_status = dict(state.get("robotDynamicStatus", {}))

        msg = base_pb.RobotDynamicStatus()
        if "current_health" in dynamic_status:
            msg.current_health = dynamic_status["current_health"]
        msg.current_heat = max(0.0, float(dynamic_status.get("current_heat", 0.0)))
        if "last_projectile_fire_rate" in dynamic_status:
            msg.last_projectile_fire_rate = dynamic_status["last_projectile_fire_rate"]
        # #4 is reserved in 2027 and carries no chassis-energy meaning.
        msg.reserved = 0
        if "current_buffer_energy" in dynamic_status:
            msg.current_buffer_energy = dynamic_status["current_buffer_energy"]
        if "current_experience" in dynamic_status:
            msg.current_experience = dynamic_status["current_experience"]
        if "experience_for_upgrade" in dynamic_status:
            msg.experience_for_upgrade = dynamic_status["experience_for_upgrade"]
        if "total_projectiles_fired" in dynamic_status:
            msg.total_projectiles_fired = dynamic_status["total_projectiles_fired"]
        if "remaining_ammo" in dynamic_status:
            msg.remaining_ammo = dynamic_status["remaining_ammo"]
        if "is_out_of_combat" in dynamic_status:
            msg.is_out_of_combat = dynamic_status["is_out_of_combat"]
        if "out_of_combat_countdown" in dynamic_status:
            msg.out_of_combat_countdown = dynamic_status["out_of_combat_countdown"]
        if "can_remote_heal" in dynamic_status:
            msg.can_remote_heal = dynamic_status["can_remote_heal"]
        if "can_remote_ammo" in dynamic_status:
            msg.can_remote_ammo = dynamic_status["can_remote_ammo"]
        self._publish("RobotDynamicStatus", msg.SerializeToString())

    def publish_robot_dynamic_status(self, state: Optional[dict] = None):
        source = state or self.state_manager.get_state()
        return self._publish_robot_dynamic_status(source)

    def _publish_robot_module_status(self, state: Optional[dict] = None):
        module_status = dict((state or {}).get("robotModuleStatus", {}))
        msg = base_pb.RobotModuleStatus()
        for key in self.state_manager.MODULE_STATUS_FIELDS:
            value = module_status.get(key)
            if value is not None:
                # Validate the final publishing boundary as well as console input.
                value = self.state_manager._check_basic_uint(
                    value, key, 1 if key == "modular_42mm" else 2
                )
                setattr(msg, key, value)
        self._publish("RobotModuleStatus", msg.SerializeToString())

    def publish_robot_module_status(self, state: Optional[dict] = None):
        source = state or self.state_manager.get_state()
        return self._publish_robot_module_status(source)

    def publish_event(self, event_id: int, param: str = "", *, expected_round=None):
        if event_id in TRIGGERED_EVENT_IDS:
            if event_id == 1:
                ids = param.split(",") if isinstance(param, str) else []
                if len(ids) != 2 or any(value.lstrip("0") not in ELIMINATION_ROBOT_IDS for value in ids):
                    raise ValueError("事件 1 参数须为被淘汰方和淘汰方的有效机器人编号，用英文逗号分隔")
            elif event_id == 3:
                validate_rune_result(param)
            elif event_id == 11:
                if param != "":
                    raise ValueError("事件 11 无参数")
                return self.apply_base_change(None, expected_round=expected_round)
            elif event_id == 12:
                if param != "":
                    raise ValueError("事件 12 无参数")
                raise ValueError("事件 12 请通过对应阵营的前哨站状态触发")
            elif event_id == 13:
                if not isinstance(param, str) or param != "":
                    raise ValueError("事件 13 无参数")
                raise ValueError("事件 13 请通过对应阵营的基地护甲状态触发")
            elif event_id in PARAMETERLESS_EVENT_IDS:
                if not isinstance(param, str) or param != "":
                    raise ValueError(f"事件 {event_id} 未定义参数值，请省略参数或使用空字符串")
            elif param not in TRIGGERED_EVENT_PARAMS[event_id]:
                raise ValueError(f"事件 {event_id} 的参数须为字符串：{'、'.join(TRIGGERED_EVENT_PARAMS[event_id])}")
            with self._status_publish_lock:
                self._check_event_round(expected_round)
                return self._send_event(event_id, param)

        # Other IDs retain their legacy simulator implementation until migrated.
        msg = pb.Event(event_id=event_id, param=param)
        return self._publish("Event", msg.SerializeToString())

    def _check_event_round(self, expected_round):
        current_round = self.state_manager.get_state()["gameStatus"]["current_round"]
        if expected_round is not None and expected_round != current_round:
            raise ValueError("局次已变化，请核对后重新触发")
        self._require_published_round(current_round)
        return current_round

    def _require_published_round(self, current_round):
        if not self.connected:
            raise ValueError("MQTT 未连接，未发送事件")
        if (self._published_round != current_round or self._round_status_receipt is None
                or not self._round_status_receipt.is_published()):
            raise ValueError("正在同步新局比赛状态，请稍后重新触发")

    def update_outpost_health(self, team, value, *, relative, expected_round):
        def notify_destroyed(param, current_round):
            self._require_published_round(current_round)
            self._send_event(2, param)

        with self._status_publish_lock:
            return self.state_manager.update_outpost_health(
                team, value, relative=relative, expected_round=expected_round,
                notify_destroyed=notify_destroyed)

    def _notify_outpost_stopped(self, current_round):
        self._require_published_round(current_round)
        if self._static_identity_receipt is None or not self._static_identity_receipt.is_published():
            raise ValueError("正在同步当前机器人身份，请稍后重新触发")
        self._send_event(12, "")

    def update_outpost_status(self, team, status, *, expected_round, expected_robot_id):
        with self._status_publish_lock:
            return self.state_manager.update_outpost_status(
                team, status, expected_round=expected_round, expected_robot_id=expected_robot_id,
                notify_stopped=self._notify_outpost_stopped)

    def publish_demo_outpost_stop(self, team, ticket):
        with self._status_publish_lock:
            return self.state_manager.publish_pending_outpost_stop(team, ticket, self._notify_outpost_stopped)

    def apply_base_change(self, team, value=None, *, relative=False, expected_round=None, expected_robot_id=None):
        def emit_attack(current_round):
            self._require_published_round(current_round)
            if self._static_identity_receipt is None or not self._static_identity_receipt.is_published():
                raise ValueError("正在同步当前机器人身份，请稍后再提交受击")
            self._send_event(11, "")

        with self._status_publish_lock:
            return self.state_manager.apply_base_change(
                team, value, relative=relative, expected_round=expected_round,
                expected_robot_id=expected_robot_id, send_notice=emit_attack)

    def update_base_protocol_state(self, team, status, shield, *, expected_round, expected_robot_id):
        def notify_opened(current_round):
            self._require_published_round(current_round)
            if self._static_identity_receipt is None or not self._static_identity_receipt.is_published():
                raise ValueError("正在同步当前机器人身份，请稍后重新触发")
            self._send_event(13, "")

        with self._status_publish_lock:
            return self.state_manager.set_base_protocol_state(
                team, status, shield, expected_round=expected_round,
                expected_robot_id=expected_robot_id, notify_opened=notify_opened)

    def _send_event(self, event_id, param):
        msg = base_pb.Event(event_id=event_id)
        if event_id not in PARAMETERLESS_EVENT_IDS:
            msg.param = param
        # QoS 0 avoids replaying a failed click after Paho reconnects.
        result = self._publish("Event", msg.SerializeToString(), qos=0)
        if result is None or result.rc != mqtt.MQTT_ERR_SUCCESS:
            raise ValueError("MQTT 未接受事件，请检查连接")
        return result

    def publish_buff(
        self,
        robot_id: int,
        buff_type: int,
        buff_level: int = 1,
        buff_max_time: int = 0,
        buff_left_time: int = 0,
    ):
        """
        发布 Buff 效果信息

        Topic: Buff
        """
        if pb is None:
            return False

        try:
            msg = pb.Buff()
            msg.robot_id = max(0, int(robot_id))
            msg.buff_type = max(0, int(buff_type))
            msg.buff_level = int(buff_level)
            msg.buff_max_time = max(0, int(buff_max_time))
            msg.buff_left_time = max(0, int(buff_left_time))

            self._publish("Buff", msg.SerializeToString())
            return True
        except Exception as e:
            print(f"MQTTPublisher: publish Buff failed - {e}")
            return False

    def publish_custom_byte_block(self, data: bytes) -> bool:
        """
        发布工业相机 H.264 视频分片

        Topic: CustomByteBlock
        客户端 NetworkManager 解析 CustomByteBlock.data 后转发给 VideoReceiver::feedH264Frame。
        分片格式: [H264 字节] + [末尾 1 字节 packetId]，qos=0 模拟图传不可靠传输、避免过期分片重传。
        """
        if pb is None:
            return False

        try:
            msg = pb.CustomByteBlock()
            msg.data = data
            self._publish("CustomByteBlock", msg.SerializeToString(), qos=0)
            return True
        except Exception as e:
            print(f"MQTTPublisher: publish CustomByteBlock failed - {e}")
            return False

    def publish_deploy_mode_status_sync(
        self,
        status: Optional[int] = None,
        team: Optional[str] = None,
        state: Optional[dict] = None,
    ):
        """
        发布 DeployModeStatusSync

        Topic: DeployModeStatusSync
        """
        if pb is None:
            return False

        try:
            if status is None:
                source = state or self.state_manager.get_state()
                team_name = self._normalize_team_name(team or self._current_team_name())
                status = (
                    source.get("deployModeStatusByTeam", {}).get(team_name)
                    if isinstance(source.get("deployModeStatusByTeam", {}), dict)
                    else source.get("deployModeStatus", 0)
                )
            msg = pb.DeployModeStatusSync()
            msg.status = 1 if int(status) == 1 else 0

            self._publish("DeployModeStatusSync", msg.SerializeToString())
            return True
        except Exception as e:
            print(f"MQTTPublisher: publish DeployModeStatusSync failed - {e}")
            return False

    def _publish_seat_sync(self, state: dict, round_receipt, identity_receipt) -> None:
        """Seat reports use a confirmed round and static identity from the same tick."""
        if round_receipt is None or identity_receipt is None:
            return
        try:
            current_round = state["gameStatus"]["current_round"]
            allowed_ids = INFANTRY_IDS + _EPOCH_CHECKED_IDS
            robot_id = self._seat_snapshot_id(state, allowed_ids)
            if type(current_round) is not int or robot_id is None:
                return
            # Paho may return success for a QoS 1 packet still waiting for an in-flight
            # slot. Wait outside all locks so a seat switch or shutdown can proceed.
            deadline = time.monotonic() + 0.1
            for prerequisite in (round_receipt, identity_receipt):
                if prerequisite.is_published() is not True:
                    remaining = deadline - time.monotonic()
                    if remaining > 0:
                        prerequisite.wait_for_publish(timeout=remaining)
                    if prerequisite.is_published() is not True:
                        raise ValueError("局次或身份尚未确认，等待下一周期")
            with self._status_publish_lock, self._connection_lock, self._periodic_publish_log_scope():
                if (self._stopping or not self.connected or not self.client or not self.client.is_connected()
                        or not self._last_game_status_ok or self._published_round != current_round
                        or self._round_status_receipt is not round_receipt
                        or self._static_identity_receipt is not identity_receipt
                        or self._seat_snapshot_id(state, allowed_ids) != robot_id):
                    return
                if robot_id in _EPOCH_CHECKED_IDS:
                    if robot_id in COMMANDER_IDS:
                        self._publish_seat_sample(
                            state, "sentryStatusSample", "SentryStatusSync",
                            encode_sentry_status_sample, self.state_manager.submit_sentry_status_sample)
                    # This token tracks the seat/round context for all roles, independently
                    # of sample edits. Returning to the same seat or round changes it too.
                    epoch = state.get("sentryCtrlGeneration")
                    if (not epoch or not self._seat_round.ready(epoch, current_round)
                            or not self._seat_identity.ready(epoch, robot_id)):
                        return
                    self._publish_seat_position(state)
                    if robot_id in HEAVY_IDS:
                        self._publish_seat_sample(
                            state, "techCoreMotionStateSample", "TechCoreMotionStateSync",
                            encode_tech_core_motion_state_sample, self.state_manager.submit_tech_core_motion_state_sample)
                    else:
                        self._publish_seat_sample(
                            state, "dartStatusSample", "DartSelectTargetStatusSync",
                            encode_dart_status_sample, self.state_manager.submit_dart_status_sample)
                    return
                try:
                    self.state_manager.submit_rune_sample(state, lambda: self._publish_rune_status_sync(state))
                except Exception as error:
                    print(f"MQTTPublisher: 跳过 RuneStatusSync - {error}")
                self._publish_performance_sync(state)
        except Exception as error:
            print(f"MQTTPublisher: 跳过本次席位同步 - {error}")

    def _publish_seat_position(self, state):
        """§2.2.13. A heavy seat receives its own pose, a commander its sentry's."""
        def enqueue(owner, pose):
            report = base_pb.RobotPosition(robot_id=owner)
            for key, field in (("x", "x"), ("y", "y"), ("z", "z"), ("angle", "yaw")):
                value = pose.get(key)
                if value is None:
                    continue
                if type(value) not in (float, int):
                    raise ValueError(f"{key} 必须是数值")
                setattr(report, field, float(value))
                encoded = getattr(report, field)
                if not math.isfinite(encoded) or (value != 0 and encoded == 0):
                    raise ValueError(f"{key} 不在 float32 有限范围内")
            if any(report.HasField(name) for name in ("x", "y", "z", "yaw")):
                self._publish("RobotPosition", report.SerializeToString(), qos=1)

        try:
            self.state_manager.submit_seat_position(state, enqueue)
        except Exception as error:
            # A malformed pose must not suppress other independent seat reports.
            print(f"MQTTPublisher: 跳过席位 RobotPosition - {error}")

    def _publish_seat_sample(self, state, key, topic, encode, submit):
        """A bad or replaced sample must not suppress the other reading from this tick."""
        sample = state.get(key)
        if sample is None:
            return
        try:
            payload = encode(sample)

            def enqueue():
                if self._stopping or not self.connected or not self.client or not self.client.is_connected():
                    raise ValueError("MQTT 连接已断开")
                return self._publish(topic, payload, qos=0)

            receipt = submit(state, enqueue)
            if not self._publish_accepted(receipt):
                print(f"MQTTPublisher: {topic} 提交失败 rc={getattr(receipt, 'rc', None)}")
        except Exception as error:
            print(f"MQTTPublisher: 跳过 {topic} - {error}")

    def _publish_performance_sync(self, state: dict) -> bool:
        """The caller has checked the connection and holds the status and connection locks."""
        sample = state.get("performanceSample")
        if sample is None:
            return False
        try:
            payload = encode_performance_sample(sample)
            # P-009: do not replay an old report on reconnect.
            receipt = self.state_manager.submit_performance_sample(
                state, lambda: self._publish("RobotPerformanceSelectionSync", payload, qos=0))
            if self._publish_accepted(receipt):
                return True
            print(f"MQTTPublisher: RobotPerformanceSelectionSync 提交失败 rc={getattr(receipt, 'rc', None)}")
        except Exception as error:
            print(f"MQTTPublisher: 跳过 RobotPerformanceSelectionSync - {error}")
        return False

    def _publish_rune_status_sync(self, state: dict) -> bool:
        """Submit this tick's own-team reading. The caller holds the status lock."""
        robot_id = self._seat_snapshot_id(state, INFANTRY_IDS)
        if robot_id is None:
            return False
        team = "blue" if robot_id >= 100 else "red"
        teams = state.get("refereeInfoByTeam")
        try:
            rune = teams.get(team) if isinstance(teams, dict) else None
            fields = rune_sync_fields(rune)
            if not fields:
                return False
            payload = base_pb.RuneStatusSync(**fields).SerializeToString()
            # P-009: avoid replaying an unacknowledged sample after a change
            # of connection, seat or round. Try the next snapshot on failure.
            with self._connection_lock:
                if self._stopping or not self.connected or not self.client or not self.client.is_connected():
                    return False
                receipt = self._publish("RuneStatusSync", payload, qos=0)
            if self._publish_accepted(receipt):
                return True
            print(f"MQTTPublisher: RuneStatusSync {team} 提交失败 rc={getattr(receipt, 'rc', None)}")
        except Exception as error:
            print(f"MQTTPublisher: 跳过 RuneStatusSync {team} - {error}")
        return False

    def finish_rune_activation(self, rune_type, team, expected_round, arms, rings, *, expected_generation=None):
        submitted_events = []

        def publish(event_id, param):
            self._send_event(event_id, param)
            submitted_events.append(event_id)

        with self._status_publish_lock:
            current_round = self._check_event_round(expected_round)
            self.state_manager.finish_activate_rune(
                rune_type, team, expected_round=current_round, arms=arms, rings=rings,
                expected_generation=expected_generation, publish=publish)
        return submitted_events

    def _enqueue_sentry_result(self, payload: bytes):
        # One-shot, not retained. QoS 0 avoids Paho replaying an old result on reconnect.
        try:
            receipt = self._publish("SentryCtrlResult", payload, qos=0)
        except Exception as exc:
            raise ValueError("哨兵演示结果提交异常，请核对收件记录，不会自动重发") from exc
        if not self._publish_accepted(receipt):
            raise ValueError("本机 MQTT 未接受哨兵演示结果，不会自动重发")

    def submit_sentry_ctrl_result(self, form: dict):
        """Submit one explicit manual result against the console's current seat and connection."""
        if set(form) != {"command", "command_id", "result_code", "expected_generation",
                         "expected_mqtt_generation"}:
            raise ValueError("哨兵演示结果字段不完整或含多余字段，请刷新页面后重试")
        context = self.state_manager.request_context()
        if type(form["expected_generation"]) is not str or form["expected_generation"] != context[0]:
            raise ValueError("席位或局次已变化，请重新填写哨兵演示结果")
        waiting_on_entry = self._sentry_ctrl_wait(context)
        with self._status_publish_lock, self._connection_lock:
            if self._stopping or not self.connected or not self.client or not self.client.is_connected():
                raise ValueError("MQTT 未连接，未提交哨兵演示结果")
            if (type(form["expected_mqtt_generation"]) is not int
                    or form["expected_mqtt_generation"] != self.connection_generation):
                raise ValueError("MQTT 已重连，请重新填写哨兵演示结果")
            if reason := waiting_on_entry or self._sentry_ctrl_wait(context):
                raise ValueError(reason)
            self.state_manager.submit_sentry_result(
                form["command_id"], form["result_code"], robot_id=self.current_robot_id,
                expected_context=context, enqueue=self._enqueue_sentry_result)
        return "submitted"

    def _publish_air_support_status_sync(
        self, state: dict, team: Optional[str] = None
    ):
        if pb is None:
            return False

        try:
            support = state.get("airSupport", {})
            team_name = self._normalize_team_name(team or self._current_team_name())

            msg = pb.AirSupportStatusSync()
            msg.airsupport_status = max(
                0, int(support.get(f"{team_name}_status", 0))
            )
            msg.left_time = max(0, int(support.get(f"{team_name}_left_time", 0)))
            msg.cost_coins = max(0, int(support.get(f"{team_name}_cost_coins", 0)))
            msg.is_being_targeted = max(0, int(support.get(f"{team_name}_is_being_targeted", 0)))
            msg.shooter_status = max(0, int(support.get(f"{team_name}_shooter_status", 1)))
            did_publish = bool(self.client and self.connected)
            self._publish("AirSupportStatusSync", msg.SerializeToString())
            if did_publish:
                publish_source = (
                    "periodic-1hz"
                    if bool(getattr(self._publish_log_context, "periodic", False))
                    else "event"
                )
                print(
                    "MQTTPublisher: AirSupportStatusSync sent "
                    f"source={publish_source} team={team_name} "
                    f"airsupport_status={msg.airsupport_status} "
                    f"left_time={msg.left_time} "
                    f"cost_coins={msg.cost_coins} "
                    f"is_being_targeted={msg.is_being_targeted} "
                    f"shooter_status={msg.shooter_status}"
                )
            return True
        except Exception as e:
            print(f"MQTTPublisher: publish AirSupportStatusSync failed - {e}")
            return False

    def _publish_pending_events(self):
        if pb is None:
            return

        for event in self.state_manager.get_events():
            event_type = event.get("type")
            if event_type == "robot_respawn_status" or event.get("key") == "rune_activated" or event.get("id") in (1, 2, 12):
                continue

            self.publish_event(int(event.get("id", 0)), str(event.get("param", event_type or "")))

    def publish_pending_warnings(self):
        """
        立即发布所有待处理的警告事件（PenaltyInfo）。
        触发式发送，用于裁判警告操作时立即通知客户端。
        """
        self._publish_pending_warnings()

    def _publish_pending_warnings(self):
        if pb is None:
            return

        for warning in self.state_manager.get_warning_events():
            msg = pb.PenaltyInfo()
            msg.penalty_type = int(warning.get("level", 0))
            msg.penalty_effect_sec = self.PENALTY_EFFECT_DEFAULT_SEC
            msg.total_penalty_num = max(
                self.PENALTY_COUNT_DEFAULT,
                int(warning.get("count", self.PENALTY_COUNT_DEFAULT)),
            )
            self._publish("PenaltyInfo", msg.SerializeToString())
            print(
                "MQTTPublisher: PenaltyInfo "
                f"penalty_type={msg.penalty_type} "
                f"penalty_effect_sec={msg.penalty_effect_sec} "
                f"total_penalty_num={msg.total_penalty_num}"
            )


    def publish_radar_info_to_client(
        self,
        robot_index,
        x,
        y,
        angle=0.0,
        is_high_light=0,
        periodic=False,
    ):
        """
        发布 V2.0.0 RadarInfoToClient 批量位置信息到 MQTT。

        periodic=True 用于赛事引擎的 10 Hz 连续帧：协议仍正常发布，但关闭逐帧
        payload 日志，避免终端 I/O 反过来拖慢模拟器。手动拖拽保持原有日志。
        """
        if pb is None:
            print("MQTTPublisher: Protobuf not available, skip RadarInfoToClient")
            return False
        if not (self.client and self.connected):
            return False

        try:
            idx = int(robot_index)
            is_high_light = int(is_high_light)
        except Exception as e:
            print(f"MQTTPublisher: invalid radar payload - {e}")
            return False

        robot_ids = list(getattr(self.state_manager, "robot_ids", []))
        positions = self.state_manager.get_positions()

        focus_robot_id = idx
        if 0 <= idx < len(robot_ids):
            focus_robot_id = int(robot_ids[idx])

        position_by_robot_id = {}
        for pos_index, robot_id in enumerate(robot_ids):
            if pos_index < len(positions):
                position_by_robot_id[int(robot_id)] = positions[pos_index]

        msg = pb.RadarInfoToClient()
        for robot_id in self._radar_robot_order():
            entry = msg.robot_info.add()
            pose = position_by_robot_id.get(int(robot_id))
            if pose is None:
                entry.target_pos_x = 0
                entry.target_pos_y = 0
                entry.is_high_light = 0
                continue

            entry.target_pos_x = max(
                0, int(round(float(pose.get("x", 0.0)) * 100.0))
            )
            entry.target_pos_y = max(
                0, int(round(float(pose.get("y", 0.0)) * 100.0))
            )
            entry.is_high_light = (
                int(is_high_light) if int(robot_id) == focus_robot_id else 0
            )

        payload = msg.SerializeToString()
        if periodic:
            with self._periodic_publish_log_scope():
                self._publish("RadarInfoToClient", payload)
        else:
            self._publish("RadarInfoToClient", payload)
            print(
                "MQTTPublisher: publish RadarInfoToClient "
                f"focus_robot_id={focus_robot_id} entries={len(msg.robot_info)}"
            )
        return True




# 测试代码
if __name__ == "__main__":
    from state_manager import StateManager

    sm = StateManager()
    publisher = MQTTPublisher(sm, broker_host="127.0.0.1", broker_port=3333)

    try:
        publisher.start()
        print("按 Ctrl+C 停止...")
        while True:
            time.sleep(1)
    except KeyboardInterrupt:
        publisher.stop()
        print("已停止")
