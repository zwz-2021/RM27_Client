"""模拟器后台宿主。Windows 退出时只回收当前作业中的子进程，包括 FFmpeg。"""

import ctypes
from ctypes import wintypes
import json
import os
from pathlib import Path
import subprocess
import sys


_JOB_OBJECT_EXTENDED_LIMIT_INFORMATION = 9
_JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE = 0x00002000
_job_handle = None


# 下面三个布局需与 Windows 的 JOBOBJECT_EXTENDED_LIMIT_INFORMATION 一致。
class _BasicLimits(ctypes.Structure):
    _fields_ = [
        ("process_time", ctypes.c_int64),
        ("job_time", ctypes.c_int64),
        ("flags", wintypes.DWORD),
        ("min_working_set", ctypes.c_size_t),
        ("max_working_set", ctypes.c_size_t),
        ("active_processes", wintypes.DWORD),
        ("affinity", ctypes.c_size_t),
        ("priority", wintypes.DWORD),
        ("scheduling", wintypes.DWORD),
    ]


class _IoCounters(ctypes.Structure):
    _fields_ = [
        (name, ctypes.c_uint64)
        for name in ("read_ops", "write_ops", "other_ops", "read_bytes", "write_bytes", "other_bytes")
    ]


class _ExtendedLimits(ctypes.Structure):
    _fields_ = [
        ("basic", _BasicLimits),
        ("io", _IoCounters),
        ("process_memory", ctypes.c_size_t),
        ("job_memory", ctypes.c_size_t),
        ("peak_process", ctypes.c_size_t),
        ("peak_job", ctypes.c_size_t),
    ]


def _job_api():
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.CreateJobObjectW.argtypes = [ctypes.c_void_p, wintypes.LPCWSTR]
    kernel.CreateJobObjectW.restype = wintypes.HANDLE
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    kernel.SetInformationJobObject.argtypes = [wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel.SetInformationJobObject.restype = wintypes.BOOL
    kernel.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    kernel.AssignProcessToJobObject.restype = wintypes.BOOL
    kernel.CloseHandle.argtypes = [wintypes.HANDLE]
    kernel.CloseHandle.restype = wintypes.BOOL
    return kernel


def _own_windows_children() -> None:
    global _job_handle
    if os.name != "nt":
        return

    kernel = _job_api()
    handle = kernel.CreateJobObjectW(None, None)
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())

    limits = _ExtendedLimits()
    limits.basic.flags = _JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    configured = kernel.SetInformationJobObject(
        handle, _JOB_OBJECT_EXTENDED_LIMIT_INFORMATION, ctypes.byref(limits), ctypes.sizeof(limits),
    )
    if not configured or not kernel.AssignProcessToJobObject(handle, kernel.GetCurrentProcess()):
        error = ctypes.get_last_error()
        kernel.CloseHandle(handle)
        raise ctypes.WinError(error)

    # 句柄不传给子进程。宿主存活期间必须保持打开，进程结束时由系统关闭。
    _job_handle = handle


def _spawn(request_path: Path) -> None:
    """接收 PowerShell 的启动请求，标准输出只报告启动器 PID。"""
    request = json.loads(request_path.read_text(encoding="utf-8-sig"))
    command = [sys.executable, "-u", "-m", "simulator.scripts.process_host", *request["arguments"]]
    # 后台进程不继承终端管道，避免 IDE 一直等到模拟器退出。
    with open(request["stdout"], "wb") as output, open(request["stderr"], "wb") as error:
        process = subprocess.Popen(
            command,
            cwd=request["cwd"],
            stdin=subprocess.DEVNULL,
            stdout=output,
            stderr=error,
            close_fds=True,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
    print(json.dumps({"pid": process.pid}), flush=True)


def _report_host() -> None:
    # 虚拟环境启动器可能另起解释器，握手时上报实际持有作业的 PID。
    record = os.getenv("RM_SIM_HOST_RECORD")
    if record:
        identity = {"pid": os.getpid(), "instanceId": os.getenv("RM_SIM_INSTANCE_ID", "")}
        Path(record).write_text(json.dumps(identity), encoding="utf-8")


def main() -> None:
    if len(sys.argv) < 2:
        raise SystemExit("Start the simulator with simulator/scripts/start.ps1")
    if sys.argv[1] == "--spawn":
        if len(sys.argv) != 3:
            raise SystemExit("--spawn requires a JSON request path")
        _spawn(Path(sys.argv[2]))
        return

    _own_windows_children()
    _report_host()
    # 先报告真实宿主，再加载服务依赖。网页负责选择和管理视频源。
    from simulator.server.main import main as run_server

    raise SystemExit(run_server())


if __name__ == "__main__":
    main()
