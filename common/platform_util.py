# -*- coding: utf-8 -*-
"""跨平台的小工具：打开文件、系统通知、XDG 目录与会话判断。"""
from __future__ import annotations

import logging
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

log = logging.getLogger(__name__)

IS_WINDOWS = sys.platform.startswith("win")
IS_LINUX = sys.platform.startswith("linux")
IS_MAC = sys.platform == "darwin"


# --------------------------------------------------------------------------- #
# 目录
# --------------------------------------------------------------------------- #
def config_home() -> Path:
    if IS_WINDOWS:
        return Path(os.environ.get("APPDATA") or Path.home())
    return Path(os.environ.get("XDG_CONFIG_HOME") or (Path.home() / ".config"))


def data_home() -> Path:
    if IS_WINDOWS:
        return Path(os.environ.get("APPDATA") or Path.home())
    return Path(os.environ.get("XDG_DATA_HOME") or (Path.home() / ".local" / "share"))


def runtime_dir() -> Path:
    """XDG_RUNTIME_DIR；没有时退到 /tmp 下按用户区分的目录。"""
    path = os.environ.get("XDG_RUNTIME_DIR")
    if path:
        folder = Path(path)
    else:
        uid = os.getuid() if hasattr(os, "getuid") else os.getpid()
        folder = Path("/tmp") / f"xuanci-agent-{uid}"
    try:
        folder.mkdir(parents=True, exist_ok=True)
        if not IS_WINDOWS:
            os.chmod(folder, 0o700)
    except Exception:
        pass
    return folder


# --------------------------------------------------------------------------- #
# 打开文件 / 通知
# --------------------------------------------------------------------------- #
def open_path(path: str | Path) -> None:
    """用系统默认程序打开文件或文件夹。"""
    target = str(path)
    if IS_WINDOWS:
        os.startfile(target)  # type: ignore[attr-defined]
        return
    opener = "open" if IS_MAC else "xdg-open"
    cmd = shutil.which(opener)
    if not cmd:
        raise OSError(f"没有找到 {opener}")
    subprocess.Popen([cmd, target], stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)


def notify(title: str, message: str = "", icon: str | Path | None = None,
           timeout: int = 4500) -> bool:
    """桌面通知。Linux 用 notify-send；Windows 交给托盘气泡。"""
    if not IS_LINUX:
        return False
    exe = shutil.which("notify-send")
    if not exe:
        return False
    cmd = [exe, "-a", "划词助手", "-t", str(int(timeout))]
    if icon:
        cmd += ["-i", str(icon)]
    cmd += [str(title), str(message or "")]
    try:
        subprocess.Popen(cmd, stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=True)
        return True
    except Exception:
        log.debug("发送桌面通知失败", exc_info=True)
        return False


# --------------------------------------------------------------------------- #
# 会话
# --------------------------------------------------------------------------- #
def is_wayland() -> bool:
    if not IS_LINUX:
        return False
    if os.environ.get("XDG_SESSION_TYPE", "").lower() == "wayland":
        return True
    return bool(os.environ.get("WAYLAND_DISPLAY"))


def has_x11() -> bool:
    if not IS_LINUX:
        return False
    return bool(os.environ.get("DISPLAY"))


def desktop_names() -> str:
    raw = " ".join(os.environ.get(name, "") for name in
                   ("XDG_CURRENT_DESKTOP", "DESKTOP_SESSION", "GDMSESSION"))
    return raw.lower()


def is_gnome() -> bool:
    return IS_LINUX and "gnome" in desktop_names()


def which(name: str) -> str | None:
    return shutil.which(name)


# --------------------------------------------------------------------------- #
# 启动命令
# --------------------------------------------------------------------------- #
def entry_script() -> Path:
    """源码运行时真正的入口脚本（用于开机自启 / 桌面快捷键）。"""
    argv0 = Path(sys.argv[0] or "")
    if argv0.suffix.lower() == ".py" and argv0.exists():
        return argv0.resolve()
    here = Path(__file__).resolve().parent
    platform_dir = "windows" if IS_WINDOWS else "linux" if IS_LINUX else "common"
    return here.parent / platform_dir / "run.py"


def launch_argv() -> list[str]:
    """返回可用于自启动 / 桌面快捷键的启动命令（不含附加参数）。"""
    if getattr(sys, "frozen", False):
        return [str(Path(sys.executable).resolve())]
    exe = Path(sys.executable)
    if IS_WINDOWS:
        if exe.name.lower() == "python.exe":
            pyw = exe.with_name("pythonw.exe")
            if pyw.exists():
                exe = pyw
    return [str(exe), str(entry_script())]


def launch_command(*extra: str) -> str:
    return shlex.join(launch_argv() + list(extra))


def desktop_exec(*extra: str) -> str:
    """给 .desktop 的 Exec= 用：按 Desktop Entry 规范用双引号转义。"""
    if not IS_LINUX:
        return launch_command(*extra)
    parts: list[str] = []
    for arg in launch_argv() + list(extra):
        if any(ch in arg for ch in ' \t\n"\'\\><~|&;$*?#()`'):
            escaped = (arg.replace("\\", "\\\\").replace('"', '\\"')
                       .replace("`", "\\`").replace("$", "\\$"))
            arg = '"' + escaped + '"'
        parts.append(arg)
    return " ".join(parts)


def quote_command(*extra: str) -> str:
    """给 GNOME gsettings 用的完整命令字符串。"""
    return launch_command(*extra)
