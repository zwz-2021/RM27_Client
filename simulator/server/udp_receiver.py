# SPDX-License-Identifier: MIT
# Copyright (c) 2025 Fudan University EGA Team (复旦大学星云 EGA 机器人战队).
"""可选的旧 UDP 3333 调试接收器，仅记录命令，不控制客户端或机器人。"""

import socket
import struct
import threading

from . import protocol


_RECEIVE_BYTES = 1024
_RECEIVE_TIMEOUT_SEC = 0.2
_JOIN_TIMEOUT_SEC = 2


class UDPReceiver:
    def __init__(self, state_manager, host="0.0.0.0", port=3333):
        self.state_manager = state_manager
        self.host = host
        self.port = port
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            self.sock.bind((host, port))
            self.sock.settimeout(_RECEIVE_TIMEOUT_SEC)
        except OSError:
            self.sock.close()
            raise
        self.running = False
        self._worker = None
        print(f"UDP Receiver listening on {host}:{port}")

    def start(self) -> None:
        if not self.running:
            self.running = True
            self._worker = threading.Thread(target=self._receive_loop, daemon=True)
            self._worker.start()

    def stop(self) -> None:
        """关闭套接字解除接收等待，已停止的实例不再复用。"""
        self.running = False
        self.sock.close()
        if self._worker is not None and self._worker is not threading.current_thread():
            self._worker.join(timeout=_JOIN_TIMEOUT_SEC)

    def _receive_loop(self) -> None:
        while self.running:
            try:
                data, _ = self.sock.recvfrom(_RECEIVE_BYTES)
                if self.running:
                    self._process_packet(data)
            except socket.timeout:
                continue
            except Exception as error:
                if self.running:
                    print(f"UDP Receive Error: {error}")

    def _process_packet(self, data: bytes) -> None:
        try:
            command = protocol.unpack_frame(data)
        except ValueError as error:
            print(error)
            return
        if command is not None:
            self._record_command(*command)

    def _record_command(self, cmd_id: int, payload: bytes) -> None:
        if cmd_id == protocol.CmdID.ROBOT_CONTROL:
            action, target_id = struct.unpack(protocol.ROBOT_CONTROL_FMT, payload)
            message = f"Robot Control: Type={action}, ID={target_id}"
            print(f"Received {message}")
        elif cmd_id == protocol.CmdID.MAP_INTERACTION:
            x, y, mark_type = struct.unpack(protocol.MAP_INTERACTION_FMT, payload)
            print(f"Received Map Interaction: X={x}, Y={y}, Type={mark_type}")
            message = f"Map Mark: X={x:.2f}, Y={y:.2f}, Type={mark_type}"
        else:
            return
        self.state_manager.log("UDP", message)
