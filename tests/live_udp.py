"""Coordinate loopback video ports across simultaneous Windows live checks."""
from contextlib import contextmanager
import ctypes
from ctypes import wintypes
import errno
import random
import socket


def exclusive_udp(port):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind(("127.0.0.1", port))
        return sock
    except OSError:
        sock.close()
        raise


def _candidates():
    ports = list(range(49152, 65536))
    random.shuffle(ports)
    return ports


@contextmanager
def _claim(port):
    # Only existence matters. No thread owns the mutex and child processes
    # don't inherit the handle. Windows removes it when the last handle closes.
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    create = kernel.CreateMutexW
    create.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
    create.restype = wintypes.HANDLE
    close = kernel.CloseHandle
    close.argtypes = (wintypes.HANDLE,)
    close.restype = wintypes.BOOL
    ctypes.set_last_error(0)
    handle = create(None, False, rf"Local\RM27.Live.UDP.127.0.0.1.{port}")
    if not handle:
        raise ctypes.WinError(ctypes.get_last_error())
    try:
        yield ctypes.get_last_error() != 183  # ERROR_ALREADY_EXISTS
    finally:
        if not close(handle):
            raise ctypes.WinError(ctypes.get_last_error())


@contextmanager
def live_udp_port():
    """Enter before opening Qt and leave after closing its window."""
    for port in _candidates():
        # Claim before probing. Even a short bind(0) could otherwise take a
        # port just released by another window before its final rebind check.
        with _claim(port) as available:
            if not available:
                continue
            try:
                with exclusive_udp(port):
                    pass
            except OSError as error:
                if error.winerror not in (errno.WSAEADDRINUSE, errno.WSAEACCES):
                    raise
                continue
            try:
                yield port
            finally:
                # Keep the claim through this check. A busy port here is a
                # failure, never a reason to retry with a different port.
                with exclusive_udp(port):
                    pass
            return
    raise OSError(errno.EADDRINUSE, "No available UDP video port for the live check")
