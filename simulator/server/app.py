#!/usr/bin/env python3
# -*- coding: utf-8 -*-
# SPDX-License-Identifier: MIT
"""
RoboMaster 2026 模拟服务器入口

@file main.py
@brief FastAPI + SocketIO 模拟服务器，用于无硬件时测试客户端
@author Fudan EGA Team
@date 2025-12-07
@copyright Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).

功能说明:
    - StateManager: 管理比赛状态（分数、血量、阶段等）
    - UDPSender: 通过UDP广播协议数据给客户端
    - UDPReceiver: 接收客户端指令
    - VideoStreamer: 模拟视频推流

使用方法:
    python3 main.py --target-ip 127.0.0.1
    浏览器访问 http://localhost:8000 进入Web控制台
"""

# Assembly is local to the simulator; RM26 event handlers below are preserved.
import asyncio
import hmac
import ipaddress
import logging
import os
import shutil
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace

import socketio
from fastapi import FastAPI, File, HTTPException, Request, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

from .mqtt_publisher import ELIMINATION_ROBOT_IDS, TRIGGERED_EVENT_IDS, MQTTPublisher
from .match_simulation_engine import MatchSimulationEngine
from .state_manager import StateManager
from .udp_receiver import UDPReceiver
from .udp_sender import UDPSender
from .video_streamer import VideoStreamer
from .industrial_camera_streamer import IndustrialCameraStreamer

LOGGER = logging.getLogger(__name__)


def create_app(args):
    """Assemble the preserved upstream server without starting I/O on import."""
    state_manager = StateManager()
    state_manager.select_robot(args.current_robot_id)
    mqtt_publisher = udp_sender = udp_receiver = None
    video_streamer = industrial_camera_streamer = None
    match_simulation_engine = MatchSimulationEngine(state_manager)
    resources = SimpleNamespace(
        state_manager=state_manager, match_simulation_engine=match_simulation_engine,
        mqtt_publisher=None, udp_sender=None, udp_receiver=None,
        video_streamer=None, industrial_camera_streamer=None,
    )

    @asynccontextmanager
    async def lifespan(application):
        nonlocal mqtt_publisher, udp_sender, udp_receiver
        nonlocal video_streamer, industrial_camera_streamer
        tasks = []
        try:
            mqtt_publisher = MQTTPublisher(
                state_manager, broker_host=args.mqtt_host, broker_port=args.mqtt_port,
                current_robot_id=args.current_robot_id,
                client_id=f"rm27_simulator_{os.getpid()}",
            )
            resources.mqtt_publisher = mqtt_publisher
            video_streamer = VideoStreamer(target_ip=args.target_ip)
            resources.video_streamer = video_streamer
            industrial_camera_streamer = IndustrialCameraStreamer(mqtt_publisher=mqtt_publisher)
            resources.industrial_camera_streamer = industrial_camera_streamer
            if args.enable_udp_sender:
                udp_sender = UDPSender(state_manager, host=args.target_ip,
                                       current_robot_id=args.current_robot_id)
                resources.udp_sender = udp_sender
            if args.enable_receiver:
                udp_receiver = UDPReceiver(state_manager, host=args.web_host)
                resources.udp_receiver = udp_receiver
            if not await asyncio.to_thread(mqtt_publisher.start):
                print("MQTT unavailable; console is running. Start the Broker and restart the simulator.")
            match_simulation_engine.mqtt_publisher = mqtt_publisher
            state_manager.start()
            for component in (udp_sender, udp_receiver, video_streamer, industrial_camera_streamer):
                if component is not None:
                    component.start()
            tasks = [asyncio.create_task(broadcast_state()),
                     asyncio.create_task(run_match_simulation())]
            yield
        finally:
            for task in tasks:
                task.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            try:
                await sio.shutdown()
            except Exception:
                LOGGER.exception("Socket.IO shutdown failed")
            for component in (industrial_camera_streamer, video_streamer, udp_receiver,
                              udp_sender, mqtt_publisher, state_manager):
                if component is not None:
                    try:
                        await asyncio.to_thread(component.stop)
                    except Exception:
                        LOGGER.exception("Could not stop %s", type(component).__name__)

    def _build_console_state():
        """构造 Web 控制台统一状态，确保视频与工业相机状态总是一起返回。"""
        state = state_manager.get_state()
        state["mqttConnected"] = bool(mqtt_publisher and mqtt_publisher.connected)
        state["eliminationRobotIds"] = ELIMINATION_ROBOT_IDS
        state["videos"] = video_streamer.get_available_videos()
        state["videoStatus"] = video_streamer.get_status()
        state["industrialCameraStatus"] = industrial_camera_streamer.get_status()
        return state


    def _normalize_team_name(team: object) -> str:
        return "blue" if str(team).strip().lower() == "blue" else "red"


    def _current_operator_team() -> str:
        current_robot_id = getattr(state_manager, "current_robot_id", args.current_robot_id)
        return "blue" if int(current_robot_id or 1) >= 100 else "red"


    def _apply_rune_scenario(data):
        action = data.get("action")
        if action not in ("begin", "start", "end"):
            raise ValueError("请指定开启场景、开始激活或退出场景")
        fields = {"command", "action", "expected_round", "expected_generation"}
        if action == "start":
            fields.update(("team", "rune_type"))
        if data.keys() != fields:
            raise ValueError("机关场景请求字段不完整或含多余字段，请刷新后重试")
        context = dict(expected_round=data["expected_round"], expected_generation=data["expected_generation"])
        if action == "begin":
            state_manager.begin_rune_scenario(**context)
        elif action == "start":
            state_manager.start_scenario_rune(data["rune_type"], data["team"], **context)
        else:
            state_manager.end_rune_scenario(**context)


    def _get_team_base_health(global_unit_status: dict, team: str) -> int:
        team_name = _normalize_team_name(team)
        if team_name == "blue":
            return int(
                global_unit_status.get("blue_base_health", global_unit_status.get("base_health", 0))
            )
        return int(
            global_unit_status.get("red_base_health", global_unit_status.get("base_health", 0))
        )


    # 初始化 FastAPI 和 SocketIO
    # 创建异步 SocketIO 服务器，允许跨域
    sio = socketio.AsyncServer(async_mode="asgi", cors_allowed_origins="*")
    # 创建 FastAPI 应用
    app = FastAPI(title="RM27 basic data simulator (legacy tools retained)", lifespan=lifespan)
    app.state.simulator = resources

    # 配置 CORS 中间件，允许所有来源访问
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # 将 SocketIO 应用挂载到 FastAPI
    socket_app = socketio.ASGIApp(sio, app)

    # 挂载静态文件目录，用于提供 Web 控制台页面
    static_dir = os.path.join(os.path.dirname(__file__), "static")
    project_root = str(Path(__file__).resolve().parents[1])


    @app.post("/upload")
    async def upload_video(file: UploadFile = File(...)):
        """
        处理视频文件上传接口
        将上传的视频保存到 resources/videos 目录，并通知前端更新视频列表
        """
        try:
            video_resource_dir = video_streamer.video_resource_path
            os.makedirs(video_resource_dir, exist_ok=True)
            safe_name = Path((file.filename or "").replace("\\", "/")).name
            if safe_name in {"", ".", ".."}:
                raise HTTPException(status_code=400, detail="Invalid video filename")
            file_location = os.path.join(video_resource_dir, safe_name)
            with open(file_location, "wb+") as file_object:
                shutil.copyfileobj(file.file, file_object)

            # 广播完整状态，避免前端把局部 update 当成全量状态导致页面崩溃。
            await sio.emit("update", _build_console_state())

            try:
                rel_path = os.path.relpath(file_location, project_root)
            except ValueError:
                rel_path = os.path.abspath(file_location)
            return {"info": f"文件 '{safe_name}' 已保存至 '{rel_path}'"}
        except HTTPException:
            raise
        except Exception as e:
            return {"error": str(e)}


    @sio.event
    async def connect(sid, environ):
        """
        SocketIO 客户端连接事件
        当 Web 控制台连接时，发送当前的完整状态和视频列表
        """
        print(f"客户端已连接: {sid}")
        await sio.emit("update", _build_console_state(), to=sid)
        await sio.emit(
            "simulation_status",
            match_simulation_engine.get_status(),
            to=sid,
        )


    @sio.event
    async def disconnect(sid):
        """
        SocketIO 客户端断开连接事件
        """
        print(f"客户端已断开: {sid}")


    @sio.event
    async def simulation_control(sid, data):
        """控制可选的确定性赛事演示引擎。"""
        payload = data if isinstance(data, dict) else {}
        try:
            status = match_simulation_engine.control(
                action=payload.get("action"),
                mode=payload.get("mode"),
                speed=payload.get("speed"),
                features=payload.get("features"),
            )
        except (TypeError, ValueError) as exc:
            status = match_simulation_engine.get_status()
            status["error"] = str(exc)
            await sio.emit("simulation_status", status, to=sid)
            return status

        state_manager.log(
            "MatchSimulation",
            "Control: action=%s mode=%s speed=%s status=%s"
            % (
                payload.get("action"),
                status.get("mode"),
                status.get("speed"),
                status.get("status"),
            ),
            type="command",
        )
        await sio.emit("simulation_status", status)
        await sio.emit("update", _build_console_state())
        return status


    @sio.event
    async def referee_command(sid, data=None, *extra):
        try:
            if extra or not isinstance(data, dict):
                raise ValueError("控制台请求格式有误，请刷新页面后重试")
            details = await _apply_referee_command(sid, data)
            return {"ok": True, **details}
        except (TypeError, ValueError, OverflowError) as error:
            state_manager.log("WebConsole", str(error), type="error")
            return {"ok": False, "error": str(error)}

    async def _apply_referee_command(sid, data):
        """
        处理来自 Web 控制台的裁判指令
        根据指令类型调用相应的组件方法
        """
        details = {}
        cmd = data.get("command")
        print(f"收到指令: {cmd}, 数据: {data}")
        state_manager.log("WebConsole", f"Command: {cmd}", type="command")

        if cmd == "start":
            state_manager.start_match()  # 开始比赛
        elif cmd == "pause":
            state_manager.pause_match()  # 暂停比赛
        elif cmd == "resume":
            state_manager.resume_match()  # 恢复比赛
        elif cmd == "end":
            state_manager.end_match()  # 结束比赛
        elif cmd == "set_hp":
            # 设置机器人血量
            state_manager.set_robot_hp(data.get("robot_id"), data.get("hp"))
        elif cmd == "set_base_hp":
            # 设置基地血量
            team = _normalize_team_name(data.get("team", "red"))
            before_status = state_manager.get_state().get("globalUnitStatus", {})
            previous_hp = _get_team_base_health(before_status, team)
            next_hp = int(data.get("hp", previous_hp))
            state_manager.set_base_hp(next_hp, team)
            if team == _current_operator_team() and previous_hp > 0 and next_hp <= 0:
                state_manager.log(
                    "Referee",
                    f"Ally base destroyed: team={team.upper()}, hp={previous_hp} -> {next_hp}, event=11",
                )
                if mqtt_publisher:
                    mqtt_publisher.publish_event(11, "")
        elif cmd == "adjust_base_hp":
            # 基地血量增减（推荐 50 步长）
            team = _normalize_team_name(data.get("team", "red"))
            before_status = state_manager.get_state().get("globalUnitStatus", {})
            previous_hp = _get_team_base_health(before_status, team)
            delta = int(data.get("delta", 0))
            next_hp = max(0, previous_hp + delta)
            state_manager.adjust_base_hp(delta, team)
            if team == _current_operator_team() and previous_hp > 0 and next_hp <= 0:
                state_manager.log(
                    "Referee",
                    f"Ally base destroyed: team={team.upper()}, hp={previous_hp} -> {next_hp}, event=11",
                )
                if mqtt_publisher:
                    mqtt_publisher.publish_event(11, "")
        elif cmd in ("set_outpost_hp", "adjust_outpost_hp"):
            if mqtt_publisher is None:
                raise ValueError("MQTT 未启动，无法提交前哨站血量修改")
            relative = cmd == "adjust_outpost_hp"
            destroyed = mqtt_publisher.update_outpost_health(
                data.get("team", "red"), data.get("delta" if relative else "hp"),
                relative=relative, expected_round=data.get("expected_round"))
            details["destroyed"] = destroyed
        elif cmd in ("set_outpost_status", "trigger_outpost_stopped"):
            if mqtt_publisher is None:
                raise ValueError("MQTT 未启动，无法提交前哨站状态修改")
            if data.get("param", "") != "":
                raise ValueError("前哨站停转事件无参数")
            status = 2 if cmd == "trigger_outpost_stopped" else data.get("status")
            details["outcome"] = mqtt_publisher.update_outpost_status(
                data.get("team"), status, expected_round=data.get("expected_round"),
                expected_robot_id=data.get("expected_robot_id"))
        elif cmd == "adjust_robot_hp":
            # 增减机器人血量
            state_manager.adjust_robot_hp(data.get("robot_id"), data.get("delta", 0))
        elif cmd == "set_score":
            # 设置比分
            state_manager.set_score(data.get("team", "red"), data.get("score", 0))
        elif cmd == "adjust_score":
            # 比分增减
            state_manager.adjust_score(data.get("team", "red"), data.get("delta", 0))
        elif cmd == "set_round_config":
            state_manager.set_round_config(
                total_rounds=data.get("total_rounds"),
                current_round=data.get("current_round"),
            )
        elif cmd == "set_match_stage":
            state_manager.set_match_stage(
                data.get("stage", 0),
                data.get("countdown_sec"),
            )
        elif cmd == "set_base_game_status":
            state_manager.set_base_game_status(data)
        elif cmd == "set_basic_robot_values":
            state_manager.set_basic_robot_values(data.get("robot_index"), data)
        elif cmd == "set_economy":
            # 设置经济
            state_manager.set_economy(data.get("team", "red"), data.get("economy", 0))
        elif cmd == "adjust_economy":
            # 经济增减
            state_manager.adjust_economy(data.get("team", "red"), data.get("delta", 0))
        elif cmd == "set_logistics_protocol_state":
            state_manager.set_logistics_protocol_state(
                data.get("team", "red"),
                total_economy_obtained=data.get("total_economy_obtained"),
                total_damage=data.get("total_damage"),
                tech_level=data.get("tech_level"),
                encryption_level=data.get("encryption_level"),
            )
        elif cmd == "set_position":
            # 设置机器人位置
            was_simulation_running, simulation_status = (
                match_simulation_engine.pause_for_manual_override()
            )
            robot_index = data.get("robot_id")
            x = data.get("x")
            y = data.get("y")
            angle = data.get("angle")

            # 拖拽位置先写入统一状态，再立即通过 MQTT 发布雷达位置。
            state_manager.set_robot_position(robot_index, x, y, angle)

            if mqtt_publisher:
                angle = 0.0
                # 当前模拟器统一使用左下角为原点，前后端保持同一坐标系。
                y_for_mqtt = y
                try:
                    idx = int(robot_index)
                    x = float(x)
                    y = float(y)
                    y_for_mqtt = y
                    poses = state_manager.get_positions()
                    if 0 <= idx < len(poses):
                        angle = float(poses[idx].get("angle", 0.0))
                except Exception:
                    angle = 0.0
                    y_for_mqtt = y

                ok = mqtt_publisher.publish_radar_info_to_client(
                    robot_index=robot_index,
                    x=x,
                    y=y_for_mqtt,
                    angle=angle,
                    is_high_light=0,
                )

                print(
                    f"set_position mqtt publish: radar_ok={ok} "
                    f"pose={{'robot_index': {robot_index}, 'x': {x}, 'y_web': {y}, 'y_mqtt': {y_for_mqtt}, 'angle': {angle}}}"
                )
            if was_simulation_running:
                state_manager.log(
                    "MatchSimulation",
                    "Paused because a robot position was changed manually",
                )
                await sio.emit("simulation_status", simulation_status)
        elif cmd == "penalty":
            # 实施判罚
            state_manager.apply_penalty(data.get("robot_id"), data.get("damage"))
        elif cmd == "referee_warning":
            # 裁判警告（黄牌/红牌/双方黄牌）
            state_manager.issue_referee_warning(data.get("level", 2), data.get("robot_id"))
            if mqtt_publisher:
                # 触发式发送 PenaltyInfo，立即通知客户端
                mqtt_publisher.publish_pending_warnings()
        elif cmd == "set_robot_detail":
            # 设置机器人详细状态（等级、热量、功率、射速）
            state_manager.set_robot_detail(
                data.get("robot_id"),
                data.get("level"),
                data.get("heat"),
                data.get("power"),
                bullets=data.get("bullets", 0),
                hold_heat=data.get("hold_heat", False),
                **({"fire_rate": data["fire_rate"]} if "fire_rate" in data else {}),
            )
        elif cmd == "set_tech_core_motion_state":
            state_manager.set_tech_core_motion_state(
                maximum_difficulty_level=data.get("maximum_difficulty_level"),
                basic_state=data.get("basic_state"),
                status=data.get("status"),
                putin_state=data.get("putin_state"),
                move_state=data.get("move_state"),
                rotate_state=data.get("rotate_state"),
                enemy_core_status=data.get("enemy_core_status"),
                remain_time_all=data.get("remain_time_all"),
                remain_time_step=data.get("remain_time_step"),
            )
            # RM27 Event 14 reports a heavy robot's temporary activation after
            # defeat. The legacy opponent-core control cannot establish it.

        elif cmd == "set_global_special_mechanism":
            state_manager.set_global_special_mechanism(
                data.get("mechanism_id"), data.get("mechanism_time_sec"), data.get("expected_generation")
            )
        elif cmd == "set_global_special_mechanism_publishing":
            state_manager.set_global_special_mechanism_publishing(
                data.get("enabled"), data.get("expected_generation")
            )

        elif cmd == "set_robot_injury_stat":
            fields = {k: v for k, v in data.items()
                      if k not in ("command", "robot_id", "expected_generation")}
            state_manager.set_robot_injury_stat(
                data.get("robot_id"), expected_generation=data.get("expected_generation"), **fields
            )
        elif cmd == "set_robot_respawn_status":
            fields = {k: v for k, v in data.items()
                      if k not in ("command", "robot_id", "expected_generation")}
            state_manager.set_robot_respawn_status(
                data.get("robot_id"), expected_generation=data.get("expected_generation"), **fields
            )
        elif cmd == "set_robot_respawn_publishing":
            state_manager.set_robot_respawn_publishing(data.get("enabled"))
        elif cmd == "set_robot_injury_publishing":
            state_manager.set_robot_injury_publishing(data.get("enabled"))

        elif cmd == "set_robot_path_plan":
            state_manager.set_robot_path_plan(
                intention=data.get("intention", 0),
                start_pos_x=data.get("start_pos_x", 0),
                start_pos_y=data.get("start_pos_y", 0),
                offset_x=data.get("offset_x", []),
                offset_y=data.get("offset_y", []),
                sender_id=data.get("sender_id", 0),
            )
            if mqtt_publisher:
                mqtt_publisher._publish_robot_path_plan_info(state_manager.get_state())
        elif cmd == "send_robot_static_status":
            # The 1 Hz worker publishes the saved snapshot for both static editors.
            state_manager.set_robot_static_status(data)
        elif cmd == "send_robot_dynamic_status":
            state_manager.set_robot_dynamic_status(data)
            # The 10 Hz worker publishes the saved sample, including manual heat edits.
        elif cmd == "send_robot_module_status":
            state_manager.set_robot_module_status(data)
            # Save a fixture; the existing 1 Hz worker is the only publish path
            # for the console, so repeated clicks cannot exceed the frequency.
        elif cmd == "set_robot_module_publishing":
            state_manager.set_robot_module_publishing(data.get("enabled"))
        elif cmd == "set_performance_sample":
            # Only an explicit null clears the sample. {} is a configured empty report.
            if data.keys() != {"command", "sample", "expected_robot_id", "expected_round", "expected_generation"}:
                raise ValueError("性能同步请求字段不完整或含多余字段，请核对后重试")
            details["performanceGeneration"] = state_manager.set_performance_sample(
                data["sample"], expected_robot_id=data["expected_robot_id"],
                expected_round=data["expected_round"], expected_generation=data["expected_generation"],
            )
        elif cmd == "set_robot_performance_selection_sync":
            state_manager.set_robot_performance_selection_sync(
                shooter=data.get("shooter", 1),
                chassis=data.get("chassis", 1),
                sentry_control=data.get("sentry_control", 0),
            )

        elif cmd == "set_sentry_status_sample":
            if data.keys() != {"command", "sample", "expected_robot_id", "expected_round", "expected_generation"}:
                raise ValueError("哨兵姿态请求字段不完整或含多余字段，请核对后重试")
            details["sentryStatusGeneration"] = state_manager.set_sentry_status_sample(
                data["sample"], expected_robot_id=data["expected_robot_id"],
                expected_round=data["expected_round"], expected_generation=data["expected_generation"],
            )
        elif cmd == "set_sentry_status_sync":
            state_manager.set_sentry_status_sync(
                posture_id=data.get("posture_id", 0),
                is_weakened=data.get("is_weakened", False),
                is_powered=data.get("is_powered", False),
            )

        elif cmd == "send_sentry_ctrl_result":
            command_id = int(data.get("command_id", 0))
            result_code = int(data.get("result_code", 0))
            if result_code == 0:
                sentry_effect = state_manager.apply_sentry_command(command_id)
                result_code = int(sentry_effect.get("result_code", 0))
            state_manager.push_sentry_ctrl_result(
                command_id=command_id,
                result_code=result_code,
            )
            if mqtt_publisher:
                mqtt_publisher.publish_sentry_ctrl_result(
                    command_id=command_id,
                    result_code=result_code,
                )

        elif cmd == "send_custom_byte_block":
            try:
                encoding = str(data.get("encoding", "hex")).strip().lower()
                if encoding == "utf8":
                    payload_bytes = str(data.get("text_data", "")).encode("utf-8")
                else:
                    hex_data = str(data.get("hex_data", "")).replace(",", " ")
                    hex_data = "".join(hex_data.split())
                    payload_bytes = bytes.fromhex(hex_data) if hex_data else b""
                state_manager.set_custom_byte_block(
                    payload_bytes,
                    encoding=encoding,
                    hex_data=data.get("hex_data", ""),
                    text_data=data.get("text_data", ""),
                )
                if mqtt_publisher:
                    mqtt_publisher.publish_custom_byte_block(payload_bytes)
            except Exception as exc:
                state_manager.log("Referee", f"Publish CustomByteBlock failed: {exc}", "error")
        elif cmd == "send_event":
            event_id = int(str(data.get("event_id", "")))
            param = data.get("param", "")
            if event_id == 3:
                raise ValueError("请在能量机关控制区填写大机关结果并完成激活")
            if event_id == 12:
                raise ValueError("事件 12 无参数，请在前哨站状态区设置指定阵营的停转")
            if event_id == 13:
                raise ValueError("事件 13 无参数，请在基地护甲状态区选择阵营并展开护甲")
            if event_id in TRIGGERED_EVENT_IDS and type(data.get("expected_round")) is not int:
                raise ValueError("请使用全局事件通知表单并提交当前局次")
            if mqtt_publisher is None:
                raise ValueError("MQTT 未启动，无法发送事件")
            mqtt_publisher.publish_event(event_id, param if event_id in TRIGGERED_EVENT_IDS else str(param),
                                         expected_round=data.get("expected_round"))
            state_manager.set_last_event_command(event_id, param)
            state_manager.log_event_publish(event_id, param)
        elif cmd == "send_buff":
            try:
                robot_id = int(data.get("robot_id", args.current_robot_id))
                if robot_id <= 0:
                    robot_id = int(getattr(state_manager, "current_robot_id", args.current_robot_id) or args.current_robot_id)
                buff_type = int(data.get("buff_type", 0))
                buff_level = int(data.get("buff_level", 1))
                buff_max_time = int(data.get("buff_max_time", 0))
                buff_left_time = int(data.get("buff_left_time", 0))

                state_manager.set_buff_status(
                    robot_id,
                    buff_type,
                    buff_level,
                    buff_max_time,
                    buff_left_time,
                )
                state_manager.log_buff_publish(
                    robot_id,
                    buff_type,
                    buff_level,
                    buff_max_time,
                    buff_left_time,
                )
                if mqtt_publisher:
                    if buff_left_time != 0:
                        mqtt_publisher.publish_buff(
                            robot_id,
                            buff_type,
                            buff_level,
                            buff_max_time,
                            buff_left_time,
                        )
            except Exception as exc:
                state_manager.log("Referee", f"Publish Buff failed: {exc}", "error")
        elif cmd == "set_deploy_mode_status":
            try:
                status = 1 if int(data.get("status", 0)) == 1 else 0
                team = _normalize_team_name(data.get("team", _current_operator_team()))
                state_manager.set_deploy_mode_status(status, team)
                state_manager.log_deploy_mode_publish(status, team=team)
                if mqtt_publisher:
                    try:
                        mqtt_publisher.publish_deploy_mode_status_sync(status, team=team)
                    except Exception as exc:
                        state_manager.log("Referee", f"Publish DeployModeStatusSync via MQTT failed: {exc}", "error")
            except Exception as exc:
                state_manager.log(
                    "Referee",
                    f"Publish DeployModeStatusSync failed: {exc}",
                    "error",
                )
        elif cmd == "set_stage_countdown":
            state_manager.set_stage_countdown(data.get("seconds", 0))
        elif cmd == "set_base_protocol_state":
            if mqtt_publisher is None:
                raise ValueError("MQTT 未启动，无法提交基地护甲状态修改")
            if data.get("param", "") != "":
                raise ValueError("基地护甲展开事件无参数")
            details["outcome"] = mqtt_publisher.update_base_protocol_state(
                data.get("team"), data.get("status"), data.get("shield"),
                expected_round=data.get("expected_round"),
                expected_robot_id=data.get("expected_robot_id"))

        elif cmd == "skip_to_battle":
            state_manager.skip_to_battle()
        elif cmd == "set_video":
            # 切换当前播放的视频文件
            video_streamer.set_video_file(data.get("filename"))
        elif cmd == "video_control":
            # 视频推流控制（开始、暂停、停止）
            action = data.get("action")
            if action == "start":
                video_streamer.start_streaming()
            elif action == "pause":
                video_streamer.pause()
            elif action == "resume":
                video_streamer.resume()
            elif action == "stop":
                video_streamer.stop_streaming()
        elif cmd == "set_custom_url":
            # 设置自定义视频源 URL/路径
            url = data.get("url", "")
            if url:
                video_streamer.set_video_file(url)
        elif cmd == "set_current_robot":
            previous_robot_id = int(
                getattr(state_manager, "current_robot_id", args.current_robot_id)
                or args.current_robot_id
            )
            robot_id = data.get("robot_id")
            if type(robot_id) is not int or robot_id not in state_manager.robot_ids:
                raise ValueError("请从当前机器人列表中选择有效的整数编号")
            simulation_status = match_simulation_engine.get_status()
            crosses_team = (previous_robot_id >= 100) != (robot_id >= 100)
            if crosses_team and simulation_status.get("status") in ("running", "paused"):
                robot_id = previous_robot_id
                blocked_status = dict(simulation_status)
                blocked_status["message"] = (
                    "赛事演示运行期间不能跨阵营切换当前机器人，请先停止并复位"
                )
                state_manager.log(
                    "MatchSimulation",
                    "Rejected cross-team operator switch while demonstration is active",
                    type="error",
                )
                await sio.emit("simulation_status", blocked_status, to=sid)
            args.current_robot_id = robot_id
            if mqtt_publisher:
                mqtt_publisher.select_robot(robot_id)
            else:
                state_manager.select_robot(robot_id)
            if udp_sender:
                udp_sender.current_robot_id = robot_id
            state_manager.log(
                "WebConsole",
                "Current robot set: "
                f"robot_id={robot_id}, "
                f"state_manager={state_manager.current_robot_id}, "
                f"mqtt={getattr(mqtt_publisher, 'current_robot_id', robot_id)}, "
                f"udp={getattr(udp_sender, 'current_robot_id', robot_id) if udp_sender else 'disabled'}",
            )
        elif cmd == "set_industrial_video":
            # 切换工业相机当前播放的视频文件
            industrial_camera_streamer.set_video_file(data.get("filename"))
        elif cmd == "industrial_camera_control":
            # 工业相机推流控制（开始、暂停、恢复、停止）
            action = data.get("action")
            if action == "start":
                industrial_camera_streamer.start_streaming()
            elif action == "pause":
                industrial_camera_streamer.pause()
            elif action == "resume":
                industrial_camera_streamer.resume()
            elif action == "stop":
                industrial_camera_streamer.stop_streaming()
        elif cmd == "kick_all":
            state_manager.kick_all()
        elif cmd == "reset_all":
            state_manager.reset_all()
        elif cmd == "rune_scenario":
            _apply_rune_scenario(data)
        elif cmd in ("activate_rune", "reset_activate_rune", "set_rune_metrics", "finish_activate_rune"):
            team = data.get("team")
            if team not in ("red", "blue"):
                raise ValueError("请明确选择红方或蓝方能量机关")
            expected_round = data.get("expected_round")
            if "expected_round" in data and type(expected_round) is not int:
                raise ValueError("请核对当前局次后重新操作能量机关")
            generation = data.get("expected_generation")
            if "expected_generation" in data and (not isinstance(generation, str) or not generation):
                raise ValueError("请核对当前机关场景后重新操作")
            if cmd == "set_rune_metrics":
                state_manager.set_rune_metrics(
                    data.get("activated_arms"), data.get("average_rings"),
                    team, expected_round=expected_round, expected_generation=generation,
                )
            elif cmd == "finish_activate_rune":
                if mqtt_publisher is None:
                    raise ValueError("MQTT 未启动，无法发送事件")
                details["submitted_events"] = mqtt_publisher.finish_rune_activation(
                    data.get("rune_type"), team, expected_round,
                    data.get("activated_arms"), data.get("average_rings"), expected_generation=generation)
            else:
                rune_type = data.get("rune_type")
                if type(rune_type) is not int or rune_type not in (1, 2):
                    raise ValueError("请指定小能量机关或大能量机关")
                apply = state_manager.activate_rune if cmd == "activate_rune" else state_manager.reset_activate_rune
                apply(rune_type, team, expected_round=expected_round, expected_generation=generation)
        elif cmd == "set_dart_target":
            target_id = int(data.get("target_id", 2))
            team_name = _normalize_team_name(data.get("team", "red"))
            current_dart_status = state_manager.get_dart_status(team_name)
            state_manager.set_dart_status_sync(
                target_id,
                int(current_dart_status.get("open", 0)),
                team_name,
            )
            if mqtt_publisher:
                hit_team = 1 if team_name == "red" else 2
                mqtt_publisher.publish_event(9, f"{hit_team},{target_id}")
        elif cmd in ("set_dart_gate_status", "set_ally_dart_gate_status"):
            target_id = int(data.get("target_id", 2))
            open_state = int(data.get("open_state", 2))
            team_name = _normalize_team_name(data.get("team", "red"))
            state_manager.set_dart_status_sync(target_id, open_state, team_name)
            state_manager.log(
                "Referee",
                f"{str(team_name).upper()} dart gate status sync: target_id={target_id}, open={open_state}",
            )
            if mqtt_publisher:
                if open_state == 2 and team_name != _current_operator_team():
                    mqtt_publisher.publish_event(10, "")
        elif cmd == "trigger_base_under_attack":
            state_manager.log("Referee", "Base under attack event sent")
            if mqtt_publisher:
                mqtt_publisher.publish_event(11, "")
        elif cmd == "trigger_air_support_countered":
            team = str(data.get("team", "red")).strip().lower()
            state_manager.counter_air_support(team)

        elif cmd == "trigger_hero_snipe":
            raise ValueError("旧版狙击事件已停用，RM27 事件 5、6 表示前哨阵地控制变化")
        elif cmd == "set_air_support_status_sync":
            team = str(data.get("team", "red")).strip().lower()
            state_manager.set_air_support_status_sync(
                team=team,
                airsupport_status=data.get("airsupport_status"),
                left_time=data.get("left_time"),
                cost_coins=data.get("cost_coins"),
                is_being_targeted=data.get("is_being_targeted"),
                shooter_status=data.get("shooter_status"),
            )
        elif cmd == "start_air_support":
            team = str(data.get("team", "red")).strip().lower()
            state_manager.start_air_support(
                team,
                data.get("mode", "free"),
                data.get("duration_sec"),
            )
        elif cmd == "set_air_support_duration":
            team = str(data.get("team", "red")).strip().lower()
            state_manager.set_air_support_duration(team, data.get("duration_sec", 30))
        elif cmd == "reset_air_support_cost":
            team = str(data.get("team", "red")).strip().lower()
            state_manager.reset_air_support_cost(team)
        elif cmd == "stop_air_support":
            state_manager.stop_air_support(data.get("team"))
        else:
            raise ValueError("控制台指令缺失或无法识别，请刷新后重试")

        # 指令执行后立即广播最新状态
        await sio.emit("update", _build_console_state())
        return details

    @sio.event
    async def common_command(sid, data):
        """
        处理来自客户端的 CommonCommand（用于 QML 中的 sendCommonCommand）
        预期 data: {"cmd_type": int, "param": int}
        cmd_type 4 -> exchange_immediate_respawn
        cmd_type 3 -> confirm respawn (if completed)
        """
        try:
            cmd_type = int(data.get("cmd_type", -1))
            param = data.get("param", None)
        except Exception:
            await sio.emit(
                "common_command_response",
                {"success": False, "error": "invalid_payload"},
                to=sid,
            )
            return

        # 处理命令
        if cmd_type == 4:
            # 尝试将 param 解析为 robot_index 或 robot_id
            robot_index = None
            try:
                robot_index = int(param)
            except Exception:
                robot_index = None
            if robot_index is not None and robot_index > 50:
                try:
                    robot_index = state_manager.robot_ids.index(robot_index)
                except Exception:
                    robot_index = None

            success = False
            try:
                if robot_index is None:
                    # 找到第一个 pending 的机器人
                    for rid, info in state_manager.respawn_info.items():
                        if info.get("is_pending"):
                            robot_index = state_manager.robot_ids.index(rid)
                            break
                if robot_index is not None:
                    success = state_manager.exchange_immediate_respawn(robot_index)
            except Exception as e:
                state_manager.log("SocketIO", f"common_command exchange error: {e}")

            await sio.emit("common_command_response", {"success": bool(success)}, to=sid)
            await sio.emit("update", _build_console_state())

        elif cmd_type == 3:
            # 确认复活：若完成则触发
            robot_index = None
            try:
                robot_index = int(param)
            except Exception:
                robot_index = None
            if robot_index is not None and robot_index > 50:
                try:
                    robot_index = state_manager.robot_ids.index(robot_index)
                except Exception:
                    robot_index = None

            applied = False
            try:
                if robot_index is not None:
                    rid = state_manager.robot_ids[robot_index]
                    info = state_manager.respawn_info.get(rid, {})
                    if info.get("is_pending") and info.get(
                        "current_progress", 0
                    ) >= info.get("total_progress", 0):
                        max_hp = state_manager.global_unit_status["robot_max_hp"][robot_index]
                        state_manager.global_unit_status["robot_health"][robot_index] = (max_hp + 5) // 10
                        info["is_dead"] = False
                        info["is_pending"] = False
                        info["current_progress"] = info.get("total_progress", 0)
                        state_manager.event_queue.append(
                            {
                                "id": 201,
                                "robot_id": rid,
                                "robot_index": robot_index,
                                "is_pending": False,
                                "type": "robot_respawn_status",
                            }
                        )
                        state_manager.log(
                            "SocketIO",
                            f"common_command confirm respawn applied robot_index={robot_index}",
                        )
                        applied = True
            except Exception as e:
                state_manager.log("SocketIO", f"common_command confirm error: {e}")

            await sio.emit("common_command_response", {"success": bool(applied)}, to=sid)
            await sio.emit("update", _build_console_state())

        else:
            await sio.emit(
                "common_command_response",
                {"success": False, "error": "unsupported_cmd"},
                to=sid,
            )


    # 后台状态广播循环
    async def broadcast_state():
        """
        定期向 Web 控制台广播当前状态 (2Hz)
        """
        while True:
            await sio.sleep(0.5)
            await sio.emit("update", _build_console_state())


    async def run_match_simulation():
        """以 10 Hz 推进并广播可选的一键赛事演示。"""
        last_status = match_simulation_engine.get_status().get("status")
        while True:
            await sio.sleep(1.0 / MatchSimulationEngine.TICK_HZ)
            try:
                frame = match_simulation_engine.tick()
                if frame is not None:
                    await sio.emit("simulation_frame", frame)

                status = match_simulation_engine.get_status()
                current_status = status.get("status")
                if current_status != last_status:
                    await sio.emit("simulation_status", status)
                last_status = current_status
            except Exception as exc:
                state_manager.log(
                    "MatchSimulation",
                    f"Engine tick failed: {exc}",
                    "error",
                )
                match_simulation_engine.pause(reason="engine_error")
                await sio.emit(
                    "simulation_status",
                    match_simulation_engine.get_status(),
                )



    @app.get("/api/health")
    async def health():
        return {
            "status": "ok", "protocol": "rm27-base-v1.0.0+legacy-tools",
            "basicTopics": ["GameStatus", "GlobalUnitStatus", "GlobalLogisticsStatus",
                            "RobotStaticStatus", "RobotDynamicStatus", "RobotModuleStatus",
                            "RobotInjuryStat", "RobotRespawnStatus", "GlobalSpecialMechanism"],
            "triggeredTopics": {"Event": list(TRIGGERED_EVENT_IDS)},
            "instanceId": os.getenv("RM_SIM_INSTANCE_ID", ""),
            "mqttConnected": bool(mqtt_publisher and mqtt_publisher.connected),
            "currentRobotId": state_manager.current_robot_id,
            "transports": {"mqtt": f"{args.mqtt_host}:{args.mqtt_port}",
                           "udpEnabled": args.enable_udp_sender},
        }

    @app.get("/api/state")
    async def state():
        return _build_console_state()

    @app.post("/api/shutdown")
    async def shutdown(request: Request):
        token = os.getenv("RM_SIM_SHUTDOWN_TOKEN", "")
        peer = request.client.host if request.client else ""
        try:
            local = ipaddress.ip_address(peer).is_loopback
        except ValueError:
            local = False
        if not token or not local or not hmac.compare_digest(
            request.headers.get("X-Simulator-Token", ""), token,
        ):
            raise HTTPException(status_code=403, detail="Invalid local shutdown request")
        request_exit = getattr(app.state, "request_exit", None)
        if request_exit is None:
            raise HTTPException(status_code=409, detail="No managed server lifecycle")
        asyncio.get_running_loop().call_soon(request_exit)
        return {"status": "stopping"}

    # Register root static files last so uploads and management routes remain reachable.
    app.mount("/", StaticFiles(directory=static_dir, html=True), name="static")
    socket_app.fastapi_app = app
    return socket_app
