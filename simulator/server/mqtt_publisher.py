#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
# Copyright (c) 2026 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""模拟器 MQTT 收发入口。原 RM26 工具由复旦大学星云 EGA 机器人战队提供。"""

import json
import threading
import time
import uuid
from contextlib import contextmanager
from typing import TYPE_CHECKING, Callable, Optional

# MQTT 客户端
try:
    import paho.mqtt.client as mqtt
except ImportError:
    print("请安装 paho-mqtt: pip install paho-mqtt")
    mqtt = None

if TYPE_CHECKING:
    from paho.mqtt.client import Client as MQTTClient

from ..protocol import rm27_base_pb2 as base_pb
from ..protocol import robomaster_pb2 as pb
from ..protocol.assembly_command import decode_assembly_command
from ..protocol.dart import decode_dart_command
from ..protocol.performance_command import decode_performance_command
from ..protocol.sentry_ctrl import decode_sentry_ctrl_command
from . import heavy_field, match_reports, robot_reports
from .commander_samples import COMMANDER_IDS
from .common_command import decode_common_command
from .custom_byte_block import CustomByteStream, validate_data as validate_custom_data
from .dart_status_sample import encode_dart_status_sample
from .event_reports import (
    DIRECT_EVENT_IDS,
    ELIMINATION_ROBOT_IDS,
    PARAMETERLESS_EVENT_IDS,
    TRIGGERED_EVENT_IDS,
    TRIGGERED_EVENT_PARAMS,
    event_payload,
    validate_manual_event,
)
from .legacy_role_reports import air_support_report, deploy_report, log_air_support
from .robot_path_plan import path_fields
from .radar_info import RADAR_SUBMIT_SECONDS, radar_message, radar_receipt, radar_sample
from .buff_stream import BuffStream
from .map_click_info import MIN_INTERVAL_SECONDS as MAP_CLICK_INTERVAL, map_click_fields
from .map_click_cmd import decode_map_click_cmd
from .performance_sync import INFANTRY_IDS, encode_performance_sample
from .publish_log import format_payload, sample_fields
from .request_routes import REQUEST_ROUTES, dispatch_request
from .resource_commands import apply_resource_command
from .dart_orders import apply_dart_request
from .robot_position import position_fields
from .rune_activate_command import encode_rune_activate_command
from .rune_result import rune_sync_fields
from .seat_receipts import SeatPrerequisite, wait_for_seat_receipts
from .sentry_status_sample import encode_sentry_status_sample
from .tech_core_motion_state_sample import HEAVY_IDS, encode_tech_core_motion_state_sample


# 通信协议表 2-1。线程只处理当前快照，错过周期时不集中补发。
GAME_TICKS_PER_UNIT_STATUS = 5
GAME_PERIOD_SECONDS = 1.0 / 5
DYNAMIC_PERIOD_SECONDS = 1.0 / 10
STATUS_PERIOD_SECONDS = 1.0
WORKER_JOIN_SECONDS = 2

RUNE_START_SAMPLE = encode_rune_activate_command()

# 重装和指挥席在重置后即使局次与身份编号复用，也要重新确认。
_SEAT_IDS = INFANTRY_IDS + COMMANDER_IDS + HEAVY_IDS


RADAR_SYNC_SECONDS = 2
RADAR_POLL_SECONDS = 0.02
SAMPLE_CONNECT_SECONDS = 1.5
SAMPLE_PUBLISH_SECONDS = 3
SAMPLE_IO_POLL_SECONDS = 0.05


class MQTTPublisher:
    """负责连接、发布调度和回执。状态由 StateManager 持有，旧工具不参与 RM27 客户端授权。"""

    PRESENT_ONLY_LOG_TOPICS = {
        "Buff",
        "RobotPathPlanInfo",
        "MapClickInfo",
        "PenaltyInfo",
        "RobotPosition",
        "RuneStatusSync",
        "SentryCtrlResult",
        "RobotPerformanceSelectionSync",
        "SentryStatusSync",
        "TechCoreMotionStateSync",
    }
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

    def __init__(
        self,
        state_manager,
        broker_host="127.0.0.1",
        broker_port=1883,
        client_id="rm_simulator",
        current_robot_id=1,
    ):
        """构造本地发布器，连接与工作线程由 start 启动。当前机器人编号决定下行视角。"""
        self.state_manager = state_manager
        self.broker_host = broker_host
        self.broker_port = broker_port
        self.client_id = client_id

        self.client: Optional["MQTTClient"] = None
        self.connected = False
        self.running = False
        self._workers = []
        self._sample_wake = threading.Event()
        self._stop_event = threading.Event()
        self._stopping = False
        # 当前机器人 ID 决定下行视角与“我的机器人”数据来源
        self.current_robot_id: Optional[int] = int(current_robot_id or 1)
        # 本地代次只用于阻止跨连接或跨选席写入，绝不进入线上载荷。
        self.connection_generation = 0
        self._seat_generation = 0
        self._path_submit_lock = threading.Lock()
        self._radar_submit_lock = threading.Lock()
        self._custom_stream = CustomByteStream()
        self._custom_receipt = None
        self._buff_stream = BuffStream()
        self._buff_receipt = None
        self._map_submit_lock = threading.Lock()
        self._next_map_sample_at = None
        self._connection_lock = threading.RLock()
        self._status_publish_lock = threading.Lock()
        self._exchange_buff_owner = None
        self._next_exchange_buff_seconds = 0.0
        self._round_submitted = threading.Event()
        self._published_round = None
        self._round_status_receipt = None
        self._static_identity_receipt = None
        self._last_game_status_ok = False
        self._seat_round = SeatPrerequisite()
        self._seat_identity = SeatPrerequisite()
        self._awaiting_replay = False
        self._publish_log_context = threading.local()

        self._init_client()

    def _init_client(self) -> None:
        """按当前回调签名创建 Paho 客户端，保留旧版本入口。"""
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

    def _begin_connection(self) -> None:
        """先清空旧的局次与身份回执，再让发布线程看到新连接。"""
        with self._status_publish_lock:
            self._last_game_status_ok = False
            self._seat_round.clear()
            self._seat_identity.clear()
            self._published_round = None
            self._round_status_receipt = None
            self._static_identity_receipt = None
            self.state_manager.get_penalty_events()
            with self._connection_lock:
                self._awaiting_replay = self.connection_generation > 0
                self._clear_streams_locked("MQTT 连接变化")
                self.connection_generation += 1
                self.connected = True

    def _clear_streams_locked(self, reason: str) -> None:
        self._buff_stream.stop(reason)
        self._buff_receipt = None
        self._custom_stream.stop(reason)
        self._custom_receipt = None

    def _on_connect(self, client, userdata, flags, rc):
        if self._stopping:
            client.disconnect()
            return
        if rc != 0:
            print(f"MQTTPublisher: 连接失败, rc={rc}")
            return

        self._begin_connection()
        print(
            "MQTTPublisher: 已连接到 "
            f"{self.broker_host}:{self.broker_port}, current_robot_id={self.current_robot_id}"
        )
        # 首连和重连均按处理表订阅，沿用模拟器默认 QoS 0。
        for topic in REQUEST_ROUTES:
            client.subscribe(topic)

    def _on_subscribe(self, client, userdata, mid, granted_qos):
        # Paho 在重连回调返回后才将旧 QoS 1 包放回队列。首个 SUBACK 标记此步骤已过，
        # 即使订阅被拒绝也成立，不能据此判断订阅或业务成功。
        if not self._awaiting_replay:
            return
        with self._status_publish_lock:
            if client is self.client and self.connected and not self._stopping:
                self._awaiting_replay = False

    def _mark_disconnected(self) -> None:
        with self._connection_lock:
            self.connected = False
            self._clear_streams_locked("MQTT 断开")

    def _on_disconnect(self, client, userdata, rc):
        self._mark_disconnected()
        print(f"MQTTPublisher: 连接断开, rc={rc}")

    def console_state(self):
        """在同一快照内读取最近一次样本和提交计数。"""
        with self._connection_lock:
            state = self.state_manager.get_state()
            state["sentryCtrlWait"] = self._request_wait(
                (state["sentryCtrlGeneration"], state["currentRobotId"], state["gameStatus"]["current_round"]))
            state.update(buffStream=self.buff_stream_status(), customByteStream=self.custom_byte_stream_status(),
                         mqttGeneration=self.connection_generation, customByteMqttGeneration=self.connection_generation,
                         mqttConnected=self.connected)
            return state

    def _can_publish_now(self) -> bool:
        """断开回调可能晚于套接字关闭，提交时同时核对连接标志和 Paho 状态。"""
        return bool(not self._stopping and self.connected and self.client and self.client.is_connected())

    def _request_wait(self, context):
        # MQTT 网络线程不能阻塞等待自己处理的回执，此处只查询状态。
        generation, robot_id, current_round = context
        if not self._can_publish_now():
            return "MQTT 未连接，不能提交本次请求。"
        if self._awaiting_replay or not self._seat_round.ready(generation, current_round):
            return "等待当前局次的 MQTT 确认，确认后请重新提交。"
        if robot_id != self.current_robot_id or not self._seat_identity.ready(generation, robot_id):
            return "等待当前机器人静态身份的 MQTT 确认，确认后请重新提交。"
        return ""

    def _request_generation(self) -> tuple[int, int]:
        # 先记录本地代次，再解析报文。换席后切回原编号也视为新会话。
        return self.connection_generation, self._seat_generation

    @contextmanager
    def _request_commit(self, client, generation: tuple[int, int]):
        """先锁选席再锁连接，提交期间保持不变。局次由状态管理器持锁核对。"""
        with self._status_publish_lock, self._connection_lock:
            current = (
                not self._stopping
                and self.connected
                and client is self.client
                and client.is_connected()
                and generation == self._request_generation()
            )
            yield current

    @staticmethod
    def _observed_fields(topic: str, payload: bytes) -> dict:
        """只保留实发字段，按协议次序记录。报文没有发送席位或局次。"""
        if topic == "AssemblyCommand":
            message = base_pb.AssemblyCommand
            values = decode_assembly_command(topic, payload)
        elif topic == "DartCommand":
            message = base_pb.DartCommand
            values = decode_dart_command(payload)
        elif topic == "RobotPerformanceSelectionCommand":
            message = base_pb.RobotPerformanceSelectionCommand
            values = decode_performance_command(payload)
        else:
            raise ValueError("未识别的请求主题")
        return {
            field.name: values[field.name]
            for field in message.DESCRIPTOR.fields
            if field.name in values
        }

    def _receive_observed_request(self, client, msg):
        """保留原始字段记录。可执行请求另核对当前连接与已确认的席位。"""
        generation = self._request_generation()
        context = self.state_manager.request_context()
        topic = msg.topic
        if getattr(msg, "retain", False):
            print(f"MQTTPublisher: 忽略 {topic} 留存报文")
            return
        qos = getattr(msg, "qos", 0)
        if isinstance(qos, bool) or not isinstance(qos, int) or qos not in (0, 1):
            raise ValueError("QoS 超过协议范围")

        fields = self._observed_fields(topic, msg.payload)
        detail = json.dumps(fields, separators=(",", ":"))
        with self._request_commit(client, generation) as current:
            if not current:
                raise ValueError("连接或选席已变化，旧请求已丢弃")
            if topic in ("AssemblyCommand", "DartCommand"):
                self.state_manager.record_observed_request(
                    topic, detail, robot_id=self.current_robot_id, expected_context=context
                )
                if topic == "DartCommand":
                    if reason := self._request_wait(context):
                        raise ValueError(reason)
                    apply_dart_request(self.state_manager, fields, context)
                return
            self.state_manager.record_performance_request(
                fields, robot_id=self.current_robot_id, expected_context=context
            )
        print(f"MQTTPublisher: RobotPerformanceSelectionCommand 格式通过，{detail}")

    def _receive_sentry_request(self, client, msg):
        # 解析前后都检查等待状态，避免等待期间另一个请求已经占用本次回复。
        generation = self._request_generation()
        context = self.state_manager.request_context()
        if getattr(msg, "retain", False):
            print("MQTTPublisher: 忽略 SentryCtrlCommand 留存报文")
            return
        if getattr(msg, "qos", 0) not in (0, 1):
            raise ValueError("QoS 超过协议范围")
        if reason := self._request_wait(context):
            raise ValueError(reason)
        command_id = decode_sentry_ctrl_command(msg.payload)
        with self._request_commit(client, generation) as current:
            if not current:
                raise ValueError("连接或选席已变化，旧请求已丢弃")
            if reason := self._request_wait(context):
                raise ValueError(reason)
            effect = self.state_manager.submit_sentry_result(
                command_id, 0, robot_id=self.current_robot_id, expected_context=context,
                enqueue=self._enqueue_sentry_result,
            )
        print(f"MQTTPublisher: SentryCtrlCommand command_id={command_id} name={effect['command_name']}")

    def _receive_rune_request(self, client, msg):
        generation = self._request_generation()
        team = self._current_team_name()
        context = self.state_manager.rune_request_context(team)
        if (
            getattr(msg, "retain", False)
            or not isinstance(msg.payload, (bytes, bytearray))
            or msg.payload != RUNE_START_SAMPLE
        ):
            print("MQTTPublisher: 忽略留存或非标准的 RuneActivateCommand 测试包")
            return
        with self._request_commit(client, generation) as current:
            if not current:
                print("MQTTPublisher: 连接或选席已变化，忽略机关开启请求")
                return
            self.state_manager.activate_rune(team=team, expected_request=context)
        print("MQTTPublisher: 已开始手动机关样本")

    @staticmethod
    def _receive_map_click_cmd(msg):
        # 留存报文不算新点击。该请求没有发送者与局号，不能据此授权或回发标记。
        if getattr(msg, "retain", False):
            print("MQTTPublisher: 忽略 MapClickCmd 留存报文")
            return
        try:
            fields = decode_map_click_cmd(msg.payload)
        except ValueError as exc:
            print(f"MQTTPublisher: 拒绝 MapClickCmd，{exc}")
            return

        # 按协议顺序记录实发字段，保留七个编号字节。
        ordered = {f.name: fields[f.name] for f in base_pb.MapClickCmd.DESCRIPTOR.fields if f.name in fields}
        if "robot_id" in ordered:
            ordered["robot_id"] = list(ordered["robot_id"])
        detail = json.dumps(ordered, separators=(",", ":"), allow_nan=False)
        print(f"MQTTPublisher: MapClickCmd 格式通过，{detail}")

    def _on_message(self, client, userdata, msg):
        """由 Paho 网络线程调用，解析和状态更新由对应的请求处理函数完成。"""
        dispatch_request(self, client, msg)

    def _receive_common_command(self, client, msg) -> None:
        generation = self._request_generation()
        context = self.state_manager.request_context()
        if getattr(msg, "retain", False) or getattr(msg, "qos", 0) not in (0, 1):
            raise ValueError("不接收留存或超出 QoS 上限的操作")
        command = decode_common_command(msg.payload)
        with self._request_commit(client, generation) as current:
            if not current:
                raise ValueError("连接或选席已变化，旧请求已丢弃")
            if reason := self._request_wait(context):
                raise ValueError(reason)
            apply_resource_command(self.state_manager, command, context=context)
        print(f"MQTTPublisher: CommonCommand cmd_type={command.cmd_type} param={command.param} 已受理")

    def connect(self) -> bool:
        """启动网络循环。返回 True 仅表示已发起连接，实际状态以回调为准。"""
        if self.client is None:
            return False

        try:
            keepalive_seconds = 60
            self.client.connect(self.broker_host, self.broker_port, keepalive=keepalive_seconds)
            self.client.loop_start()
            return True
        except Exception as e:
            print(f"MQTTPublisher: 连接失败 - {e}")
            return False

    def disconnect(self) -> None:
        """先阻止新发布，再在锁外停止网络循环，避免等待持锁回调。"""
        self._mark_disconnected()
        if self.client is None:
            return
        try:
            self.client.disconnect()
        finally:
            self.client.loop_stop()
            with self._connection_lock:
                self.connected = False

    def start(self) -> bool:
        """连接成功后启动各频率的发布线程。重复启动沿用现有线程。"""
        if self.running:
            return True
        self._stopping = False
        self._stop_event.clear()
        if not self.connect():
            print("MQTTPublisher: 无法启动，连接失败")
            return False

        self.running = True
        self._workers = [
            threading.Thread(target=self._publish_loop_5hz, daemon=True),
            threading.Thread(target=self._publish_loop_1hz, daemon=True),
            threading.Thread(target=self._publish_loop_samples, name="console-samples", daemon=True),
            threading.Thread(target=self._publish_loop_10hz, daemon=True),
        ]
        for worker in self._workers:
            worker.start()
        print(
            "MQTTPublisher: 发布循环已启动 "
            f"(current_robot_id={self.current_robot_id})"
        )
        return True

    def stop(self) -> None:
        """唤醒等待中的线程，断开连接并等待本实例的工作线程退出。"""
        self.running = False
        with self._connection_lock:
            self._stopping = True
            self._clear_streams_locked("服务关闭")
        self._stop_event.set()
        self._sample_wake.set()
        try:
            self.disconnect()
        finally:
            # 等待正在提交的一次性连接退出，避免关闭模拟器时仍有样本在发送。
            with self._path_submit_lock, self._map_submit_lock, self._radar_submit_lock:
                pass
            for worker in self._workers:
                if worker is not threading.current_thread():
                    worker.join(timeout=WORKER_JOIN_SECONDS)
        print("MQTTPublisher: 已停止")

    def _wait_for_period(
        self, period_seconds: float, deadline_seconds: Optional[float] = None
    ) -> Optional[float]:
        """按单调时钟安排下次取样。省略截止时间时，从本次处理结束起算。停止返回 None。"""
        now_seconds = time.monotonic()
        if deadline_seconds is None or deadline_seconds + period_seconds <= now_seconds:
            deadline_seconds = now_seconds
        next_seconds = deadline_seconds + period_seconds
        if self._stop_event.wait(next_seconds - now_seconds):
            return None
        return next_seconds

    def _publish_loop_5hz(self) -> None:
        deadline_seconds = time.monotonic()
        ticks_until_units = 0
        while self.running:
            try:
                if not self.connected:
                    ticks_until_units = 0
                else:
                    with self._status_publish_lock, self._periodic_publish_log_scope():
                        state = self.state_manager.get_state()
                        self._publish_game_status(state)
                        # 换局时两条消息复用同一快照。首轮条件不足则下个比赛周期再试。
                        if ticks_until_units:
                            ticks_until_units -= 1
                        elif self._snapshot_ready(state):
                            ticks_until_units = GAME_TICKS_PER_UNIT_STATUS - 1
                            self._publish_global_unit_status(state)
                # 不依赖网页刷新。判罚由独立队列触发，未连接期间的演示通知及时清除。
                self.publish_pending_warnings()
            except Exception as error:
                print(f"MQTTPublisher: 比赛或全局单位状态发布错误 - {error}")
            deadline_seconds = self._wait_for_period(GAME_PERIOD_SECONDS, deadline_seconds)
            if deadline_seconds is None:
                break

    def _snapshot_ready(self, state: dict) -> bool:
        """持有发布锁时核对本次取样。即使局号、编号又切回来，旧快照也不能再用。"""
        context = state["sentryCtrlGeneration"], state["currentRobotId"], state["gameStatus"]["current_round"]
        return (
            self._last_game_status_ok
            and context == self.state_manager.request_context()
            and not self._request_wait(context)
        )

    def _publish_loop_1hz(self) -> None:
        while self.running:
            try:
                if self.connected:
                    self._publish_status_tick()
            except Exception as error:
                print(f"MQTTPublisher: 1Hz 发布错误 - {error}")
            if self._wait_for_period(STATUS_PERIOD_SECONDS) is None:
                break

    def _publish_status_tick(self) -> None:
        with self._status_publish_lock, self._periodic_publish_log_scope():
            state = self.state_manager.get_state(include_rune_action=True)
            self._publish_robot_static_status(state)
            if state["gameStatus"]["current_round"] != self._published_round:
                return
            # 固定这份快照的回执。网络确认在锁外等，回来后还要核对本局版本。
            round_receipt = self._round_status_receipt
            identity_receipt = self._static_identity_receipt
        self._publish_seat_sync(state, round_receipt, identity_receipt)

    def _publish_round_reports(self, state: dict) -> None:
        self._publish_global_logistics_status(
            state.get("globalLogisticsStatus", state["gameStatus"])
        )
        if state["globalSpecialMechanismPublishing"]:
            self._publish_global_special_mechanism(state)
        if state["robotInjuryPublishing"]:
            self._publish_robot_injury_stat(state)
        if state["robotRespawnPublishing"]:
            self._publish_robot_respawn_status(state)

    def _publish_dynamic_tick(self) -> Optional[Callable[[float], object]]:
        """发布无编号动态数据，或返回需要在锁外等待的回执或换局事件。"""
        with self._status_publish_lock, self._periodic_publish_log_scope():
            if (
                not self.connected
                or self._awaiting_replay
                or not self._last_game_status_ok
                or self._round_status_receipt is None
                or self._static_identity_receipt is None
            ):
                return None
            for receipt in (self._round_status_receipt, self._static_identity_receipt):
                if not receipt.is_published():
                    return receipt.wait_for_publish
            state = self.state_manager.get_state()
            if state["gameStatus"]["current_round"] != self._published_round:
                # 比赛状态也在同一把锁内提交，清除通知与换局检查之间不会漏掉提交。
                self._round_submitted.clear()
                return self._round_submitted.wait
            if self._snapshot_ready(state):
                self._publish_robot_dynamic_status(state)
                self._publish_exchange_buff(state, time.monotonic())
        return None

    def _publish_exchange_buff(self, state: dict, now_seconds: float) -> None:
        """持状态发布锁，在局次和身份回执生效后检查。失去增益即停，不补发过期读数。"""
        robot_id = state["currentRobotId"]
        if not heavy_field.exchange_available(
            robot_id, state["gameStatus"], state["robotStaticStatus"], state.get("heavyFieldPoint")
        ):
            self._exchange_buff_owner = None
            return
        owner = (self.connection_generation, state["sentryCtrlGeneration"], robot_id, state["injuryFormGeneration"])
        if owner == self._exchange_buff_owner and now_seconds < self._next_exchange_buff_seconds:
            return

        # 通信表 2-1、§2.2.14。获得时触发，随后 1 Hz。持续型增益没有约定的等级和剩余秒数。
        exchange_type = 6
        report = base_pb.Buff(robot_id=robot_id, buff_type=exchange_type)
        self._publish("Buff", report.SerializeToString(), qos=0)
        self._exchange_buff_owner = owner
        self._next_exchange_buff_seconds = now_seconds + STATUS_PERIOD_SECONDS

    def _publish_loop_10hz(self) -> None:
        deadline_seconds = time.monotonic()
        while self.running:
            try:
                if self.connected:
                    wait_for_ready = self._publish_dynamic_tick()
                    if wait_for_ready is not None:
                        # 换局或身份回执在等待期间到达时，重新取样并重设周期起点。
                        wait_for_ready(DYNAMIC_PERIOD_SECONDS)
                        deadline_seconds = time.monotonic()
                        continue
            except Exception as error:
                print(f"MQTTPublisher: 10Hz 发布错误 - {error}")
            deadline_seconds = self._wait_for_period(DYNAMIC_PERIOD_SECONDS, deadline_seconds)
            if deadline_seconds is None:
                break

    @staticmethod
    def _publish_accepted(result) -> bool:
        """仅判断 Paho 是否接受入队，发布确认和业务结果由调用方单独判断。"""
        rc = getattr(result, "rc", None)
        return isinstance(rc, int) and not isinstance(rc, bool) and rc == mqtt.MQTT_ERR_SUCCESS

    def _publish(self, topic: str, payload: bytes, qos: int = 1):
        """返回原始 Paho 回执，断开时返回 None。按表 2-1 使用 QoS 0 或 1。"""
        should_log = self._should_log_publish(topic)
        if not self.client or not self.connected:
            if should_log:
                detail = self._format_publish_payload_for_log(topic, payload)
                print(f"MQTTPublisher: drop {topic}, MQTT not connected, payload={detail}")
            return None

        result = self.client.publish(topic, payload, qos=qos)
        if not should_log:
            return result
        if self._publish_accepted(result):
            detail = self._format_publish_payload_for_log(topic, payload)
            print(f"MQTTPublisher: 发布 [{topic}] qos={qos} payload={detail}")
        else:
            rc = getattr(result, "rc", None)
            print(f"MQTTPublisher: 发布 [{topic}] 失败 rc={rc}")
        return result

    @contextmanager
    def _periodic_publish_log_scope(self):
        """只屏蔽当前线程的周期输出，退出时恢复外层设置。"""
        previous = self._is_periodic_publish()
        self._publish_log_context.periodic = True
        try:
            yield
        finally:
            self._publish_log_context.periodic = previous

    def _is_periodic_publish(self) -> bool:
        return bool(getattr(self._publish_log_context, "periodic", False))

    def _should_log_publish(self, topic: str) -> bool:
        # 队内私有字节不写入日志。
        if topic == "CustomByteBlock":
            return False
        return not (self._is_periodic_publish() and topic in self.PERIODIC_LOG_TOPICS)

    @classmethod
    def _format_publish_payload_for_log(cls, topic: str, payload: bytes) -> str:
        return format_payload(topic, payload, present_only=topic in cls.PRESENT_ONLY_LOG_TOPICS)

    @staticmethod
    def _normalize_team_name(team) -> str:
        normalized = str(team or "red").strip().lower()
        return "blue" if normalized == "blue" else "red"

    def _publish_game_status(self, state: dict):
        """接收完整快照或旧调试入口传入的 gameStatus，返回 Paho 回执。"""
        self._last_game_status_ok = False
        if pb is None or self._awaiting_replay:
            return None

        status = state.get("gameStatus")
        if not isinstance(status, dict):
            status = state
        report = match_reports.game_status(status)
        result = None
        try:
            result = self._publish("GameStatus", report.SerializeToString())
        finally:
            # 即使 Paho 抛错也要撤销本次席位同步的前提。
            self._last_game_status_ok = self._publish_accepted(result)
            if self._last_game_status_ok and status.get("current_round") == report.current_round:
                generation = state.get("sentryCtrlGeneration")
                first = self._seat_round.remember(generation, report.current_round, result)
                if first:
                    self._round_status_receipt = result
            else:
                self._seat_round.clear()
        self._record_round_submission(report.current_round, result)
        return result

    def _record_round_submission(self, current_round: int, receipt) -> None:
        if self._published_round == current_round:
            return
        self._published_round = None
        self._round_status_receipt = None
        if self._last_game_status_ok:
            self._published_round = current_round
            self._round_status_receipt = receipt
            self._round_submitted.set()

    def _publish_global_unit_status(self, state: dict) -> None:
        health, bullets, _ = self._resolve_protocol_robot_value_maps(state)
        report = match_reports.global_units(state, self._current_team_name(), health, bullets)
        self._publish("GlobalUnitStatus", report.SerializeToString())

    def _publish_global_logistics_status(self, logistics_status: dict) -> None:
        if pb is None:
            return
        report = match_reports.global_logistics(logistics_status, self._current_team_name())
        self._publish("GlobalLogisticsStatus", report.SerializeToString())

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

    def _seat_snapshot_id(self, state: dict, allowed_ids) -> Optional[int]:
        """席位选择、状态快照和静态身份必须同时指向当前机器人。"""
        robot_id = state.get("currentRobotId")
        if type(robot_id) is not int or robot_id not in allowed_ids:
            return None
        static = state.get("robotStaticStatus")
        owner = static.get("robot_id") if isinstance(static, dict) else None
        if type(self.current_robot_id) is not int or type(owner) is not int:
            return None
        if self.current_robot_id != robot_id or owner != robot_id:
            return None
        return robot_id

    def submit_robot_path_plan(self, form):
        form = dict(form)
        message = base_pb.RobotPathPlanInfo(**path_fields(form))
        return self._submit_sample(form, message, "path", "路径样本", self._path_submit_lock,
                                   self.state_manager.record_path_plan)

    def submit_map_click_info(self, form):
        form = dict(form)
        message = base_pb.MapClickInfo(**map_click_fields(form))
        return self._submit_sample(form, message, "map", "地图标记样本", self._map_submit_lock,
                                   self.state_manager.record_map_click_info)

    def _submit_sample(self, form, message, kind, label, lock, record=None, *, expires=None):
        """同一 Topic 同时只允许一条待确认样本，收到 PUBACK 后才能写回记录。"""
        if not lock.acquire(blocking=False):
            raise ValueError(f"上次{label}仍在等待确认，请稍后再试")
        try:
            if kind == "radar":
                self._wait_for_radar_context(form, expires)
            with self._connection_lock:
                self._check_sample_connection_locked(form, label)
                self.state_manager.check_sample_context(form, label)
            if kind == "map" and self._next_map_sample_at is not None:
                if time.monotonic() < self._next_map_sample_at:
                    raise ValueError(f"本机地图标记样本的提交间隔至少为 {MAP_CLICK_INTERVAL} 秒，请稍后再试")
            self._publish_sample_once(form, message, kind, label, expires=expires)
            with self._connection_lock:
                self._check_sample_connection_locked(form, label)
                if record is not None:
                    return record(form, sample_fields(message))
        finally:
            lock.release()

    def _check_sample_connection_locked(self, form, label):
        if self._stopping or not self.connected or self.client is None or not self.client.is_connected():
            raise ValueError(f"MQTT 未连接或正在停止，无法提交{label}")
        generation = form.get("expected_mqtt_generation")
        if type(generation) is not int or generation != self.connection_generation:
            raise ValueError(f"MQTT 连接已变化，请重新输入{label}")

    @staticmethod
    def _new_sample_client(kind):
        # 每次提交使用独立连接。禁用自动重连，避免跨局重发未确认的 QoS 1 消息。
        options = {
            "client_id": f"rm27_{kind}_" + uuid.uuid4().hex[:12],
            "clean_session": True,
            "reconnect_on_failure": False,
        }
        if hasattr(mqtt, "CallbackAPIVersion"):
            options["callback_api_version"] = mqtt.CallbackAPIVersion.VERSION2
        client = mqtt.Client(**options)
        client.connect_timeout = SAMPLE_CONNECT_SECONDS
        return client

    def _wait_for_sample_io(self, client, complete, deadline_seconds):
        while not complete():
            remaining_seconds = deadline_seconds - time.monotonic()
            if self._stopping or not self.connected or remaining_seconds <= 0:
                raise ConnectionError
            if client.loop(timeout=min(remaining_seconds, SAMPLE_IO_POLL_SECONDS)) != mqtt.MQTT_ERR_SUCCESS:
                raise ConnectionError

    def _publish_sample_once(self, form, message, kind, label, *, expires=None):
        client = None
        submitted = False
        payload = message.SerializeToString()

        def enqueue():
            # 等待期间可能已经切席或超时。
            if time.monotonic() >= deadline_seconds:
                raise ConnectionError
            return client.publish(message.DESCRIPTOR.name, payload, qos=1, retain=False)

        try:
            client = self._new_sample_client(kind)
            deadline_seconds = self._connect_sample(client, label, expires)
            # 连接和状态锁内只检查代次并入队，网络等待放在锁外。
            with self._connection_lock:
                self._check_sample_connection_locked(form, label)
                result = self.state_manager.check_sample_context(form, label, enqueue)
            if not self._publish_accepted(result):
                raise ValueError(f"MQTT 未接受{label}，请检查连接")
            submitted = True
            if kind == "map":
                # 未收到回执也可能已送达，因此入队后就开始限频。
                self._next_map_sample_at = time.monotonic() + MAP_CLICK_INTERVAL
            self._wait_for_sample_io(client, result.is_published, deadline_seconds)
            if time.monotonic() > deadline_seconds:
                raise ConnectionError
        except (OSError, RuntimeError) as exc:
            if submitted:
                raise ValueError(f"未收到{label}确认，请核对接收记录，不会自动重发") from exc
            raise ValueError(f"提交{label}失败，请检查 MQTT 连接") from exc
        finally:
            if client is not None:
                try:
                    client.disconnect()
                except (OSError, RuntimeError) as exc:
                    # 关闭失败不触发重发，也不覆盖前面的提交错误。
                    self.state_manager.log("MQTT", f"{label}临时连接关闭异常（{type(exc).__name__}）", type="warning")

    def _connect_sample(self, client, label: str, expires) -> float:
        """返回连接与发布共用的单调时钟截止秒数。可另给整体时限。"""
        deadline_seconds = time.monotonic() + SAMPLE_PUBLISH_SECONDS
        if expires is not None:
            remaining_seconds = expires - time.monotonic()
            if remaining_seconds <= 0:
                raise ValueError(f"{label}等待发送超时，已跳过本次发布")
            deadline_seconds = min(deadline_seconds, expires)
            client.connect_timeout = min(client.connect_timeout, remaining_seconds)
        if client.connect(self.broker_host, self.broker_port) != mqtt.MQTT_ERR_SUCCESS:
            raise ConnectionError
        self._wait_for_sample_io(client, client.is_connected, deadline_seconds)
        return deadline_seconds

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
        """只保留旧调试工具的六项名单。实际发布按 match_reports 的四项名单。"""
        offset = match_reports.BLUE_ID_OFFSET if str(team_name).strip().lower() == "blue" else 0
        return [role + offset for role in (1, 2, 3, 4, 6, 7)]

    def _resolve_protocol_robot_value_maps(self, state: dict):
        robot_ids = state.get("robotIds", getattr(self.state_manager, "robot_ids", []))
        default_hp = int(getattr(self.state_manager, "_default_robot_max_hp", 600) or 600)
        health, bullets = match_reports.robot_values(state.get("globalUnitStatus", {}), robot_ids, default_hp)
        return health, bullets, default_hp

    def _build_protocol_global_unit_robot_values(self, state: dict, team_name: str):
        """兼容按单方名单读取血量与发弹量的调试入口。"""
        health, bullets, default_hp = self._resolve_protocol_robot_value_maps(state)
        roster = self._global_unit_protocol_robot_ids(team_name)
        return [health.get(i, default_hp) for i in roster], [bullets.get(i, 0) for i in roster]

    def _publish_robot_static_status(self, state: dict) -> None:
        if pb is None or self._awaiting_replay:
            return
        source = dict(state.get("robotStaticStatus", {}))
        report = robot_reports.static_status(source, self.state_manager.ROBOT_STATIC_STATE_FIELDS)
        receipt = None
        try:
            receipt = self._publish("RobotStaticStatus", report.SerializeToString())
        finally:
            matches = (
                report.HasField("robot_id")
                and report.robot_id == self.current_robot_id
                and self._publish_accepted(receipt)
            )
            # 只有快照明确给出当前编号时，才能作为本席位代次的身份依据。
            if matches and source.get("robot_id") == report.robot_id:
                generation = state.get("sentryCtrlGeneration")
                first = self._seat_identity.remember(generation, report.robot_id, receipt)
                if first:
                    self._static_identity_receipt = receipt
            else:
                self._seat_identity.clear()

        if not matches:
            self._static_identity_receipt = None
        elif self._static_identity_receipt is None:
            self._static_identity_receipt = receipt
        if not self._is_periodic_publish() and self._publish_accepted(receipt):
            print(
                "MQTTPublisher: RobotStaticStatus sent source=event "
                f"robot_id={report.robot_id} level={report.level} robot_type={report.robot_type} "
                f"max_health={source.get('max_health')} max_heat={source.get('max_heat')}"
            )

    def publish_robot_static_status(self, state: Optional[dict] = None) -> None:
        """在状态锁内提交静态身份。未指定快照时重新取样。"""
        with self._status_publish_lock:
            self._publish_robot_static_status(state or self.state_manager.get_state())

    def _publish_robot_dynamic_status(self, state: dict) -> None:
        if pb is None:
            return
        report = robot_reports.dynamic_status(dict(state.get("robotDynamicStatus", {})))
        self._publish("RobotDynamicStatus", report.SerializeToString())

    def publish_robot_dynamic_status(self, state: Optional[dict] = None) -> None:
        """按传入快照或当前状态发布一次动态数据。"""
        self._publish_robot_dynamic_status(state or self.state_manager.get_state())

    def _publish_robot_module_status(self, state: Optional[dict] = None) -> None:
        source = dict((state or {}).get("robotModuleStatus", {}))
        report = robot_reports.module_status(source, self.state_manager)
        self._publish("RobotModuleStatus", report.SerializeToString())

    def publish_robot_module_status(self, state: Optional[dict] = None) -> None:
        """发布一次模块状态，非法模块值抛出 ValueError。"""
        self._publish_robot_module_status(state or self.state_manager.get_state())

    def publish_event(self, event_id: int, param: str = "", *, expected_round=None):
        """提交事件并返回回执。手动触发时校验参数和当前局次，失败抛出 ValueError。"""
        if event_id not in TRIGGERED_EVENT_IDS:
            # 未迁移的旧工具仍使用原消息和 QoS，不进入 RM27 的事件分支。
            message = pb.Event(event_id=event_id, param=param)
            return self._publish("Event", message.SerializeToString())

        validate_manual_event(event_id, param)
        with self._status_publish_lock:
            self._check_event_round(expected_round)
            return self._send_event(event_id, param)

    def _check_event_round(self, expected_round):
        current_round = self.state_manager.get_state()["gameStatus"]["current_round"]
        if expected_round is not None and expected_round != current_round:
            raise ValueError("局次已变化，请核对后重新触发")
        self._require_published_round(current_round)
        return current_round

    def _require_published_round(self, current_round):
        if not self.connected:
            raise ValueError("MQTT 未连接，未发送事件")
        if (
            self._published_round != current_round
            or self._round_status_receipt is None
            or not self._round_status_receipt.is_published()
        ):
            raise ValueError("正在同步新局比赛状态，请稍后重新触发")

    def update_outpost_health(self, team, value, *, relative, expected_round, expected_generation=None):
        def notify_destroyed(param, current_round):
            self._require_published_round(current_round)
            self._send_event(2, param)

        with self._status_publish_lock:
            return self.state_manager.update_outpost_health(
                team, value, relative=relative, expected_round=expected_round,
                expected_generation=expected_generation, notify_destroyed=notify_destroyed)

    def notify_dart_hit(
        self, team, target_id, *, expected_round, expected_robot_id, expected_generation, opened_at_seconds=None,
    ):
        with self._status_publish_lock:
            return self.state_manager.notify_dart_hit(
                team, target_id, expected_round=expected_round, expected_robot_id=expected_robot_id,
                expected_generation=expected_generation,
                opened_at_seconds=opened_at_seconds,
                notify_hit=lambda current_round, param: self._send_receiving_team_notice(9, current_round, param))

    def notify_dart_gate_opened(self, team, *, expected_round, expected_robot_id, expected_generation):
        with self._status_publish_lock:
            return self.state_manager.notify_dart_gate_opened(
                team, expected_round=expected_round, expected_robot_id=expected_robot_id,
                expected_generation=expected_generation,
                notify_opened=lambda current_round: self._send_receiving_team_notice(10, current_round))

    def _send_receiving_team_notice(self, event_id: int, current_round: int, param: str = ""):
        self._require_published_round(current_round)
        if self._static_identity_receipt is None or not self._static_identity_receipt.is_published():
            raise ValueError("正在同步当前机器人身份，请稍后重新触发")
        return self._send_event(event_id, param)

    def _notify_outpost_stopped(self, current_round):
        self._send_receiving_team_notice(12, current_round)

    def update_outpost_status(self, team, status, *, expected_round, expected_robot_id):
        with self._status_publish_lock:
            return self.state_manager.update_outpost_status(
                team, status, expected_round=expected_round, expected_robot_id=expected_robot_id,
                notify_stopped=self._notify_outpost_stopped)

    def publish_demo_outpost_stop(self, team, ticket):
        with self._status_publish_lock:
            return self.state_manager.publish_pending_outpost_stop(team, ticket, self._notify_outpost_stopped)

    def _notify_base_attacked(self, current_round):
        self._send_receiving_team_notice(11, current_round)

    def notify_base_attacked(self, team, *, expected_round, expected_robot_id, expected_generation):
        with self._status_publish_lock:
            return self.state_manager.notify_base_attacked(
                team, expected_round=expected_round, expected_robot_id=expected_robot_id,
                expected_generation=expected_generation, notify_attacked=self._notify_base_attacked)

    def update_base_health(self, team, value, *, relative, expected_round, expected_robot_id, expected_generation):
        with self._status_publish_lock:
            return self.state_manager.update_base_health(
                team, value, relative=relative, expected_round=expected_round,
                expected_robot_id=expected_robot_id, expected_generation=expected_generation,
                notify_attacked=self._notify_base_attacked)

    def update_base_protocol_state(self, team, status, shield, *, expected_round, expected_robot_id,
                                   expected_generation):
        with self._status_publish_lock:
            return self.state_manager.set_base_protocol_state(
                team, status, shield, expected_round=expected_round,
                expected_robot_id=expected_robot_id, expected_generation=expected_generation,
                notify_opened=lambda current_round: self._send_receiving_team_notice(13, current_round))

    def _send_event(self, event_id: int, param: str):
        # 触发式通知使用 QoS 0，断线后不重放上一次点击。
        result = self._publish("Event", event_payload(event_id, param), qos=0)
        if result is None or result.rc != mqtt.MQTT_ERR_SUCCESS:
            raise ValueError("MQTT 未接受事件，请检查连接")
        return result

    def publish_buff(
        self,
        robot_id: Optional[int] = None,
        buff_type: Optional[int] = None,
        buff_level: Optional[int] = None,
        buff_max_time: Optional[int] = None,
        buff_left_time: Optional[int] = None,
    ) -> bool:
        """增益时间按秒填写。True 只表示本机已接受，未提供的字段保留缺失。"""
        message = base_pb.Buff()
        for name, value in (
            ("robot_id", robot_id),
            ("buff_type", buff_type),
            ("buff_level", buff_level),
            ("buff_max_time", buff_max_time),
            ("buff_left_time", buff_left_time),
        ):
            if value is None:
                continue
            lower, upper = (-(1 << 31), (1 << 31) - 1) if name == "buff_level" else (0, (1 << 32) - 1)
            if type(value) is not int or not lower <= value <= upper:
                raise ValueError(f"{name} 必须是 {lower} 至 {upper} 的整数")
            setattr(message, name, value)

        # 连接锁内提交单次样本，用 QoS 0 避免重连后重放。
        with self._connection_lock:
            self._check_buff_stream_locked()
            if self._buff_stream.active:
                raise RuntimeError("请先停止增益定时测试")
            return self._send_buff_locked(message)

    def _send_buff_locked(self, message):
        if self._stopping or self.client is None or not self.connected:
            raise ConnectionError("MQTT 未连接，未提交增益样本")
        try:
            result = self._publish("Buff", message.SerializeToString(), qos=0)
        except ConnectionError as exc:
            raise ConnectionError("提交增益样本时 MQTT 连接中断") from exc
        except Exception as exc:
            raise RuntimeError("增益样本提交失败，请检查 MQTT 连接") from exc
        # 连接丢失可能早于断开回调。
        if getattr(result, "rc", None) in (mqtt.MQTT_ERR_NO_CONN, mqtt.MQTT_ERR_CONN_LOST):
            raise ConnectionError("提交增益样本时 MQTT 连接中断")
        if not self._publish_accepted(result):
            raise RuntimeError("MQTT 未接受增益样本，请检查连接")
        self._buff_receipt = result
        return True

    def _submit_buff_locked(self, form: dict, *, starting=False):
        self._check_buff_stream_locked()
        if self._buff_stream.active:
            raise ValueError("请先停止增益定时测试")
        generation = form.get("expected_mqtt_generation")
        if type(generation) is not int or generation != self.connection_generation:
            raise ValueError("MQTT 连接已变化，请重新输入增益样本")
        # 先核对代次，避免失败的启动请求取走当前样本回执。
        if starting and not self._buff_written_locked():
            raise ValueError("上次增益样本仍在等待本机写出，请稍后再启动")
        return self.state_manager.submit_buff(form, self.publish_buff)

    def submit_buff(self, form: dict):
        with self._connection_lock:
            return self._submit_buff_locked(form)

    def _check_buff_stream_locked(self) -> None:
        stream = self._buff_stream
        self._check_stream_context_locked(stream)
        if stream.active and time.monotonic() >= stream.expires:
            stream.stop("已到期")

    def _buff_written_locked(self):
        if self._buff_receipt is None:
            return True
        try:
            return self._buff_receipt.is_published()
        except (AttributeError, ValueError, RuntimeError, OSError):
            self._buff_receipt = None
            raise ValueError("MQTT 写出失败") from None

    def _check_stream_context_locked(self, stream) -> None:
        if not stream.active:
            return
        if self._stopping or not self.connected or stream.connection != self.connection_generation:
            stream.stop("MQTT 连接变化")
        elif stream.generation != self.state_manager.event_context_generation:
            stream.stop("局次或机器人已变化")

    def start_buff_stream(self, form: dict, *, owner: str):
        if not isinstance(owner, str) or not owner or form.get("command") != "start_buff_stream":
            raise ValueError("请从已连接的网页启动增益定时测试")
        seconds = form.get("buff_left_time")
        if type(seconds) is not int or seconds <= 0:
            raise ValueError("定时测试需要正整数剩余秒数")
        with self._connection_lock:
            result = self._submit_buff_locked({**form, "command": "send_buff"}, starting=True)
            self._buff_stream.begin(owner, result["sample"], form["expected_generation"],
                                    self.connection_generation, time.monotonic())
            self._sample_wake.set()
            return self._buff_stream.status()

    def stop_buff_stream(self, *, stream_id=None, owner=None):
        with self._connection_lock:
            self._check_buff_stream_locked()
            return self._buff_stream.request_stop(stream_id, owner, "增益测试")

    def close_buff_stream(self):
        with self._connection_lock:
            self._buff_stream.stop("服务关闭")

    def buff_stream_status(self):
        with self._connection_lock:
            self._check_buff_stream_locked()
            return self._buff_stream.status()

    def _submit_due_buff_locked(self):
        # 获取状态锁后重新读时钟，避免锁等待让已到期的样本再次发出。
        stream = self._buff_stream
        now = time.monotonic()
        sample = stream.due(now)
        if sample is None:
            return None
        if not self._buff_written_locked():
            stream.advance(now, waiting=True)
            return None
        with self._periodic_publish_log_scope():
            self._send_buff_locked(base_pb.Buff(**sample))
        stream.advance(time.monotonic(), waiting=False)
        return sample

    def publish_buff_tick(self):
        with self._connection_lock:
            self._check_buff_stream_locked()
            stream = self._buff_stream
            if not stream.active:
                return
            try:
                if not self.state_manager.repeat_buff(stream.generation, self._submit_due_buff_locked):
                    stream.stop("局次或机器人已变化")
            except (ValueError, RuntimeError, ConnectionError) as error:
                stream.stop(str(error))

    def _custom_written_locked(self):
        if self._custom_receipt is None:
            return True
        try:
            return self._custom_receipt.is_published()
        except (AttributeError, RuntimeError, ValueError, OSError):
            self._custom_receipt = None
            raise ValueError("MQTT 写出失败") from None

    def start_custom_byte_stream(self, form: dict, *, owner: str):
        if not isinstance(owner, str) or not owner:
            raise ValueError("持续测试需要有效的网页连接")
        with self._connection_lock:
            if not self._custom_written_locked():
                raise ValueError("上次字节块仍在等待本机写出，请稍后再启动")
            payload = self._submit_custom_block_locked(form)
            self._custom_stream.begin(owner, payload, form["expected_generation"],
                                      self.connection_generation, time.monotonic())
            self._sample_wake.set()
            return self._custom_stream.status()

    def stop_custom_byte_stream(self, *, stream_id=None, owner=None):
        with self._connection_lock:
            self._check_custom_stream_locked()
            return self._custom_stream.request_stop(stream_id, owner, "自定义字节测试")

    def close_custom_byte_stream(self):
        with self._connection_lock:
            self._custom_stream.stop("服务关闭")

    def custom_byte_stream_status(self):
        with self._connection_lock:
            self._check_custom_stream_locked()
            return self._custom_stream.status()

    def publish_custom_byte_tick(self):
        with self._connection_lock:
            self._check_custom_stream_locked()
            stream = self._custom_stream
            if not stream.active:
                return
            # QoS 0 入队后还需等本机写出。锁内只查询状态，最多保留一条在途数据。
            try:
                written = self._custom_written_locked()
            except ValueError:
                stream.stop("MQTT 写出失败")
                return
            if not written:
                stream.waiting = True
                stream.deadline = time.monotonic() + stream.PERIOD_SECONDS
                return
            accepted = self.state_manager.repeat_custom_byte_block(
                stream.generation, lambda: self._send_custom_bytes(stream.payload))
            if accepted:
                stream.advance(time.monotonic())
            else:
                stream.stop("局次或机器人已变化" if accepted is None else "MQTT 发布失败")

    def _publish_loop_samples(self) -> None:
        """无任务时阻塞，唤醒后重新检查任务和最近截止时间。"""
        while True:
            with self._connection_lock:
                self._sample_wake.clear()
                if not self.running or self._stop_event.is_set():
                    return
                now_seconds = time.monotonic()
                buff_due = self._buff_stream.deadline
                block_due = self._custom_stream.deadline
                if buff_due is not None and buff_due <= now_seconds:
                    self.publish_buff_tick()
                    continue
                if block_due is not None and block_due <= now_seconds:
                    self.publish_custom_byte_tick()
                    continue
                deadlines = (time_point for time_point in (block_due, buff_due) if time_point is not None)
                next_seconds = min(deadlines, default=None)
            timeout_seconds = None if next_seconds is None else max(0, next_seconds - time.monotonic())
            self._sample_wake.wait(timeout_seconds)

    def _check_custom_stream_locked(self) -> None:
        self._check_stream_context_locked(self._custom_stream)

    def _submit_custom_block_locked(self, form):
        self._check_custom_stream_locked()
        if self._custom_stream.active:
            raise ValueError("请先停止正在运行的 50 Hz 测试")
        generation = form.get("expected_mqtt_generation")
        if type(generation) is not int or generation != self.connection_generation:
            raise ValueError("MQTT 连接已变化，请重新输入自定义数据")
        return self.state_manager.submit_custom_byte_block(form, self.publish_custom_byte_block)

    def submit_custom_byte_block(self, form: dict):
        with self._connection_lock:
            payload = self._submit_custom_block_locked(form)
            return {"size": len(payload) if payload is not None else None}

    def publish_custom_byte_block(self, data: Optional[bytes]) -> bool:
        """单次发送不能穿插到连续样本中。保留缺项、空字节串和零字节的差异。"""
        validate_custom_data(data)
        with self._connection_lock:
            if self._custom_stream.active:
                return False
            return self._send_custom_bytes(data)

    def _send_custom_bytes(self, data: Optional[bytes]) -> bool:
        """True 只表示本机 Paho 已接受。"""
        try:
            if not self._can_publish_now():
                return False
            message = base_pb.CustomByteBlock()
            if data is not None:
                message.data = data
            result = self._publish("CustomByteBlock", message.SerializeToString(), qos=0)
            if not self._publish_accepted(result):
                return False
            self._custom_receipt = result
            return True
        except Exception as error:
            print(f"MQTTPublisher: 自定义字节块提交失败 ({type(error).__name__})")
            return False

    def publish_deploy_mode_status_sync(
        self,
        status: Optional[int] = None,
        team: Optional[str] = None,
        state: Optional[dict] = None,
    ) -> bool:
        """兼容旧工具的展开指令。True 表示调用未抛异常，不代表设备执行成功。"""
        if pb is None:
            return False
        try:
            source = {}
            team_name = ""
            if status is None:
                source = state or self.state_manager.get_state()
                team_name = self._normalize_team_name(team or self._current_team_name())
            report = deploy_report(status, team_name, source)
            self._publish("DeployModeStatusSync", report.SerializeToString())
            return True
        except Exception as error:
            print(f"MQTTPublisher: publish DeployModeStatusSync failed - {error}")
            return False

    def _publish_air_support_status_sync(self, state: dict, team: Optional[str] = None) -> bool:
        """旧工具按阵营回显空中支援状态，保持原有回调和日志格式。"""
        if pb is None:
            return False
        try:
            team_name = self._normalize_team_name(team or self._current_team_name())
            report = air_support_report(state, team_name)
            connected = bool(self.client and self.connected)
            self._publish("AirSupportStatusSync", report.SerializeToString())
            if connected:
                log_air_support(report, team_name, self._is_periodic_publish())
            return True
        except Exception as error:
            print(f"MQTTPublisher: publish AirSupportStatusSync failed - {error}")
            return False

    def _publish_seat_sync(self, state: dict, round_receipt, identity_receipt) -> None:
        """同一次取样的局次和身份确认后才能发出席位数据。"""
        if round_receipt is None or identity_receipt is None:
            return
        try:
            current_round = state["gameStatus"]["current_round"]
            robot_id = self._seat_snapshot_id(state, self.state_manager.robot_ids)
            if type(current_round) is not int or robot_id is None:
                return

            wait_for_seat_receipts(round_receipt, identity_receipt)
            with self._status_publish_lock, self._connection_lock, self._periodic_publish_log_scope():
                if not self._seat_still_current(state, robot_id, current_round, round_receipt, identity_receipt):
                    return
                self._publish_round_reports(state)
                if state.get("robotModulePublishing", True):
                    self._publish_robot_module_status(state)
                if robot_id in _SEAT_IDS:
                    self._publish_seat_reports(state, robot_id, current_round)
        except Exception as error:
            print(f"MQTTPublisher: 跳过本次席位同步 - {error}")

    def _seat_still_current(
        self, state: dict, robot_id: int, current_round: int, round_receipt, identity_receipt
    ) -> bool:
        # 等待时可能已经重连或换局，必须在状态锁和连接锁内比较原回执对象。
        if not self._can_publish_now():
            return False
        return (
            self._last_game_status_ok
            and self._published_round == current_round
            and self._round_status_receipt is round_receipt
            and self._static_identity_receipt is identity_receipt
            and self._snapshot_ready(state)
            and self._seat_snapshot_id(state, self.state_manager.robot_ids) == robot_id
        )

    def _publish_seat_reports(self, state: dict, robot_id: int, current_round: int) -> None:
        self._publish_seat_position(state)
        if robot_id in INFANTRY_IDS:
            try:
                self.state_manager.submit_rune_sample(state, lambda: self._publish_rune_status_sync(state))
            except Exception as error:
                print(f"MQTTPublisher: 跳过 RuneStatusSync - {error}")
            self._publish_performance_sync(state)
            return

        if robot_id in COMMANDER_IDS:
            self._publish_performance_sync(state)
            # 姿态和方式分别保存，停发一项不影响另一项。
            self._publish_seat_sample(
                state, "sentryStatusSample", "SentryStatusSync",
                encode_sentry_status_sample, self.state_manager.submit_sentry_status_sample,
            )

        if robot_id in HEAVY_IDS:
            self._publish_seat_sample(
                state, "techCoreMotionStateSample", "TechCoreMotionStateSync",
                encode_tech_core_motion_state_sample, self.state_manager.submit_tech_core_motion_state_sample,
            )
        else:
            self._publish_seat_sample(
                state, "dartStatusSample", "DartSelectTargetStatusSync",
                encode_dart_status_sample, self.state_manager.submit_dart_status_sample,
            )

    def _send_position(self, owner: int, pose: dict) -> None:
        fields = position_fields(pose)
        if fields:
            message = base_pb.RobotPosition(robot_id=owner, **fields)
            self._publish("RobotPosition", message.SerializeToString(), qos=1)

    def _publish_seat_position(self, state: dict) -> None:
        try:
            self.state_manager.submit_seat_position(state, self._send_position)
        except Exception as error:
            # 坏坐标只影响这一条，不阻断同一快照中的其他席位数据。
            print(f"MQTTPublisher: 跳过席位 RobotPosition - {error}")

    def _report_accepted(self, topic: str, receipt) -> bool:
        if self._publish_accepted(receipt):
            return True
        print(f"MQTTPublisher: {topic} 提交失败 rc={getattr(receipt, 'rc', None)}")
        return False

    def _publish_seat_sample(self, state, key, topic, encode, submit, *, recheck_connection=True) -> bool:
        """一次只处理一项样本。缺项、坏值或样本被替换都不阻断同一快照的其他报告。"""
        sample = state.get(key)
        if sample is None:
            return False
        try:
            payload = encode(sample)

            def enqueue():
                if recheck_connection and not self._can_publish_now():
                    raise ValueError("MQTT 连接已断开")
                # P-009 用 QoS 0，重连后只取新样本。
                return self._publish(topic, payload, qos=0)

            return self._report_accepted(topic, submit(state, enqueue))
        except Exception as error:
            print(f"MQTTPublisher: 跳过 {topic} - {error}")
            return False

    def _publish_performance_sync(self, state: dict) -> bool:
        """调用方已锁定连接和席位。提交前由状态管理器再次核对性能或方式样本代次。"""
        return self._publish_seat_sample(
            state,
            "performanceSample",
            "RobotPerformanceSelectionSync",
            encode_performance_sample,
            self.state_manager.submit_performance_sample,
            recheck_connection=False,
        )

    def _publish_rune_status_sync(self, state: dict) -> bool:
        """在状态锁内只同步当前步兵所属阵营的能量机关读数。"""
        robot_id = self._seat_snapshot_id(state, INFANTRY_IDS)
        if robot_id is None:
            return False
        team = self._current_team_name()
        teams = state.get("refereeInfoByTeam")
        try:
            rune = teams.get(team) if isinstance(teams, dict) else None
            fields = rune_sync_fields(rune)
            if not fields:
                return False
            payload = base_pb.RuneStatusSync(**fields).SerializeToString()
            with self._connection_lock:
                if not self._can_publish_now():
                    return False
                receipt = self._publish("RuneStatusSync", payload, qos=0)
            return self._report_accepted(f"RuneStatusSync {team}", receipt)
        except Exception as error:
            print(f"MQTTPublisher: 跳过 RuneStatusSync {team} - {error}")
            return False

    def finish_rune_activation(self, rune_type, team, expected_round, arms, rings, *, expected_generation=None):
        """返回实际入队的事件编号，动作与成绩均由状态管理器核对局次和代次。"""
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
        # 哨兵演示结果只提交一次，重连后不能把旧结果当作新请求的响应。
        try:
            receipt = self._publish("SentryCtrlResult", payload, qos=0)
        except Exception as exc:
            raise ValueError("哨兵演示结果提交异常，请核对收件记录，不会自动重发") from exc
        if not self._publish_accepted(receipt):
            raise ValueError("本机 MQTT 未接受哨兵演示结果，不会自动重发")

    def _sentry_result_context(self, form: dict):
        required = {"command", "command_id", "result_code", "expected_generation", "expected_mqtt_generation"}
        if set(form) != required:
            raise ValueError("哨兵演示结果字段不完整或含多余字段，请刷新页面后重试")
        context = self.state_manager.request_context()
        generation = form["expected_generation"]
        if type(generation) is not str or generation != context[0]:
            raise ValueError("席位或局次已变化，请重新填写哨兵演示结果")
        return context

    def submit_sentry_ctrl_result(self, form: dict) -> str:
        """手动提交哨兵演示结果。成功返回 submitted，失败抛出 ValueError，不自动重试。"""
        context = self._sentry_result_context(form)
        # 进入时尚未就绪的点击不能因等待锁而补发。拿锁后还要防止席位或连接已切换。
        waiting_on_entry = self._request_wait(context)
        with self._status_publish_lock, self._connection_lock:
            if not self._can_publish_now():
                raise ValueError("MQTT 未连接，未提交哨兵演示结果")
            generation = form["expected_mqtt_generation"]
            if type(generation) is not int or generation != self.connection_generation:
                raise ValueError("MQTT 已重连，请重新填写哨兵演示结果")
            if reason := waiting_on_entry or self._request_wait(context):
                raise ValueError(reason)
            self.state_manager.submit_sentry_result(
                form["command_id"],
                form["result_code"],
                robot_id=self.current_robot_id,
                expected_context=context,
                enqueue=self._enqueue_sentry_result,
            )
        return "submitted"

    def _publish_pending_events(self) -> None:
        if pb is None:
            return
        for event in self.state_manager.get_events():
            event_type = event.get("type")
            if event_type == "robot_respawn_status" or event.get("key") == "rune_activated":
                continue
            if event.get("id") in DIRECT_EVENT_IDS:
                continue
            param = str(event.get("param", event_type or ""))
            self.publish_event(int(event.get("id", 0)), param)

    def publish_pending_warnings(self) -> None:
        """取出排队的判罚样本。离线样本随本次发送机会到期，不跨连接补发。"""
        with self._status_publish_lock:
            penalties = self.state_manager.get_penalty_events()
            if not self.connected:
                return
            for fields in penalties:
                message = base_pb.PenaltyInfo(**fields)
                receipt = self._publish("PenaltyInfo", message.SerializeToString())
                if not self._publish_accepted(receipt):
                    self.state_manager.log("MQTT", "本次判罚未被 MQTT 接受，不跨连接补发", "warning")


    def publish_radar_info_to_client(self, edit, connection_generation, is_high_light=0, *, expires=None):
        """一次性发送已保存坐标，不随周期连接重放。"""
        message = radar_message(edit["robot_ids"], edit["positions"], edit["expected_robot_id"],
                                edit["robot_index"], is_high_light)
        form = dict(edit, expected_mqtt_generation=connection_generation)
        self._submit_sample(form, message, "radar", "雷达位置", self._radar_submit_lock, expires=expires)

    def submit_radar_info(self, form):
        expires = time.monotonic() + RADAR_SUBMIT_SECONDS
        form = dict(form)
        message = radar_sample(form)

        def record(context, fields):
            receipt = radar_receipt(context["expected_robot_id"], fields["robot_info"])
            return self.state_manager.record_radar_info(context, receipt)

        return self._submit_sample(form, message, "radar", "雷达样本", self._radar_submit_lock,
                                   record, expires=expires)

    def _wait_for_radar_context(self, form, expires):
        # 雷达报文没有接收阵营和局次，先等周期报文通告这两项变化。
        deadline_seconds = time.monotonic() + RADAR_SYNC_SECONDS
        if expires is not None:
            deadline_seconds = min(deadline_seconds, expires)
        while time.monotonic() < deadline_seconds:
            with self._status_publish_lock, self._connection_lock:
                self._check_sample_connection_locked(form, "雷达位置")
                self.state_manager.check_sample_context(form, "雷达位置")
                if (self.current_robot_id == form["expected_robot_id"]
                        and self._published_round == form["expected_round"]
                        and self._round_status_receipt is not None and self._round_status_receipt.is_published()
                        and self._static_identity_receipt is not None and self._static_identity_receipt.is_published()):
                    return
            if self._stop_event.wait(RADAR_POLL_SECONDS):
                break
        raise ValueError("雷达位置等待局次或席位同步超时，已跳过本次发布")

if __name__ == "__main__":
    # 独立调试入口。完整模拟器由 server.main 管理启动和退出。
    from .state_manager import StateManager

    publisher = MQTTPublisher(StateManager(), broker_host="127.0.0.1", broker_port=3333)
    try:
        if publisher.start():
            print("按 Ctrl+C 停止...")
            while publisher.running:
                time.sleep(1)
    except KeyboardInterrupt:
        pass
    finally:
        publisher.stop()
