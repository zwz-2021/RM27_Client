# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""控制台裁判命令的共同应答。命令名和结果键与旧网页兼容。"""


def register_referee_commands(sio, state, console, dispatch) -> None:
    """一次请求只派发一次。成功才广播新快照，输入错误仅通过本次调用返回给发起页。"""

    @sio.event
    async def referee_command(sid, data=None, *extra):
        try:
            if extra or not isinstance(data, dict):
                raise ValueError("控制台请求格式有误，请刷新页面后重试")
            cmd = data.get("command")
            print(f"收到指令: {cmd}, 数据: {data}")
            state.log("WebConsole", f"Command: {cmd}", type="command")
            details = await dispatch(sid, cmd, data)
            await sio.emit("update", console.snapshot())
            return {"ok": True, **details}
        except (TypeError, ValueError, OverflowError) as error:
            state.log("WebConsole", str(error), type="error")
            return {"ok": False, "error": str(error)}
