# -*- coding: utf-8 -*-
"""单实例与进程间命令（Linux 用 Unix socket）。

第二次启动时把 `--explain-selection` / `--settings` 等命令转给已在运行的实例，
避免出现两个划词助手同时抢快捷键。
"""
from __future__ import annotations

import logging
import os
import socket
import threading
from pathlib import Path
from typing import Callable

import platform_util

log = logging.getLogger(__name__)

SOCKET_NAME = "xuanci-agent.sock"


def socket_path() -> Path:
    return platform_util.runtime_dir() / SOCKET_NAME


class CommandServer:
    def __init__(self, handler: Callable[[str], None]):
        self.handler = handler
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stop = threading.Event()

    def start(self) -> bool:
        if not platform_util.IS_LINUX:
            return False
        path = socket_path()
        if path.exists():
            if self._probe(path):
                log.info("已有实例在运行：%s", path)
                return False
            try:
                path.unlink()
            except OSError:
                pass
        sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        try:
            sock.bind(str(path))
            os.chmod(path, 0o600)
            sock.listen(8)
            sock.settimeout(0.5)
        except OSError:
            try:
                sock.close()
            except OSError:
                pass
            return False
        self._sock = sock
        self._thread = threading.Thread(target=self._run, name="IPC", daemon=True)
        self._thread.start()
        return True

    @staticmethod
    def _probe(path: Path) -> bool:
        try:
            with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
                probe.settimeout(0.25)
                probe.connect(str(path))
                return True
        except OSError:
            return False

    def _run(self) -> None:
        assert self._sock is not None
        while not self._stop.is_set():
            try:
                conn, _addr = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                conn.settimeout(1.0)
                data = conn.recv(512)
                command = data.decode("utf-8", "ignore").strip().splitlines()
                if command:
                    try:
                        self.handler(command[0])
                    except Exception:
                        log.exception("处理 IPC 命令失败：%r", command[0])
            except Exception:
                log.debug("读取 IPC 命令失败", exc_info=True)
            finally:
                try:
                    conn.close()
                except OSError:
                    pass

    def stop(self) -> None:
        self._stop.set()
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        try:
            socket_path().unlink(missing_ok=True)
        except OSError:
            pass


def send(command: str, timeout: float = 0.8) -> bool:
    if not platform_util.IS_LINUX:
        return False
    path = socket_path()
    if not path.exists():
        return False
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect(str(path))
            sock.sendall((command.strip() + "\n").encode("utf-8"))
        return True
    except OSError:
        return False


def command_from_args(argv: list[str]) -> str:
    if "--explain-selection" in argv:
        return "explain_selection"
    if "--explain-clipboard" in argv:
        return "clipboard"
    if "--history" in argv:
        return "history"
    if "--toggle" in argv:
        return "toggle"
    if "--quit" in argv:
        return "quit"
    return "settings"
