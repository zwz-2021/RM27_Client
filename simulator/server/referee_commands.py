# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""控制台裁判命令的共同应答。命令名和结果键与旧网页兼容。"""

from .common_command import parse_common_command_data
from .dart_commands import apply_dart_command
from .downlink_commands import apply_downlink_command
from .legacy_role_commands import apply_legacy_role_command
from .map_commands import MapCommands
from .match_commands import apply_match_command
from .resource_commands import apply_resource_command
from .robot_commands import apply_robot_command
from .rune_commands import apply_rune_command
from .seat_commands import apply_seat_command
from .structure_commands import apply_structure_command
from .video_commands import apply_video_command


_COMMAND_HANDLERS = (
    apply_structure_command,
    apply_robot_command,
    apply_seat_command,
    apply_video_command,
    apply_rune_command,
    apply_dart_command,
    apply_legacy_role_command,
)


def register_console_commands(sio, resources, console, simulation, args) -> None:
    """按应用实例绑定命令。处理器返回 None 表示不识别，空字典也是一次成功处理。"""
    state = resources.state_manager
    map_commands = MapCommands(resources, sio)

    async def dispatch(sid, cmd, data) -> dict:
        if apply_match_command(state, cmd, data):
            return {}
        for handler in _COMMAND_HANDLERS:
            result = handler(resources, cmd, data)
            if result is not None:
                return result

        result = await map_commands.apply(cmd, data)
        if result is not None:
            return result
        result = apply_downlink_command(resources, cmd, data, sio=sio, sid=sid)
        if result is not None:
            return result

        if cmd == "set_current_robot":
            await simulation.select_robot(sid, data.get("robot_id"), args)
        elif cmd == "kick_all":
            state.kick_all()
        elif cmd == "reset_all":
            state.reset_all()
        else:
            raise ValueError("控制台指令缺失或无法识别，请刷新后重试")
        return {}

    register_referee_commands(sio, state, console, dispatch)

    @sio.event
    async def common_command(sid, data):
        """只向发起的网页返回工具结果，资源处理完再广播状态。"""
        try:
            command = parse_common_command_data(data)
        except ValueError:
            await sio.emit("common_command_response", {"success": False, "error": "invalid_payload"}, to=sid)
            return

        try:
            applied = apply_resource_command(state, command)
        except ValueError as error:
            await sio.emit("common_command_response", {"success": False, "error": str(error)}, to=sid)
            return
        except Exception as error:
            state.log("SocketIO", f"common_command 执行失败。{error}")
            applied = False
        await sio.emit("common_command_response", {"success": applied}, to=sid)
        await sio.emit("update", console.snapshot())


def register_referee_commands(sio, state, console, dispatch) -> None:
    """一次请求只派发一次。成功才广播新快照，输入错误仅通过本次调用返回给发起页。"""

    @sio.event
    async def referee_command(sid, data=None, *extra):
        try:
            if extra or not isinstance(data, dict):
                raise ValueError("控制台请求格式有误，请刷新页面后重试")
            cmd = data.get("command")
            if cmd not in (
                "send_custom_byte_block", "start_custom_byte_stream", "set_robot_path_plan",
                "set_robot_path_preview", "set_map_click_info", "set_radar_info",
            ):
                print(f"收到指令: {cmd}, 数据: {data}")
            state.log("WebConsole", f"Command: {cmd}", type="command")
            details = await dispatch(sid, cmd, data)
            await sio.emit("update", console.snapshot())
            return {"ok": True, **details}
        except (TypeError, ValueError, OverflowError) as error:
            state.log("WebConsole", str(error), type="error")
            return {"ok": False, "error": str(error)}
