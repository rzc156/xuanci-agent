# -*- coding: utf-8 -*-
"""Linux 上的「托盘」替代：全局快捷键 + 桌面通知。

Ubuntu GNOME 不支持 XEmbed 托盘图标，因此 Linux 版不再显示托盘菜单：
- X11 会话：用 XGrabKey 注册全局快捷键（x11.HotkeyGrabber）。
- Wayland 会话：把快捷键写进 GNOME 的「自定义快捷键」，由系统唤起
  单次命令（main.py --explain-selection 等），命令再通过 IPC 交给已运行实例。
设置、历史、暂停、退出都在设置窗口里完成。
"""
from __future__ import annotations

import ast
import logging
import shutil
import subprocess
import threading
from pathlib import Path

import hotkeys as hotkeymod
import ipc
import platform_util
import x11

log = logging.getLogger(__name__)

MEDIA_KEYS_SCHEMA = "org.gnome.settings-daemon.plugins.media-keys"
CUSTOM_SCHEMA = "org.gnome.settings-daemon.plugins.media-keys.custom-keybinding"
CUSTOM_ROOT = "/org/gnome/settings-daemon/plugins/media-keys/custom-keybindings/"
SLOT_PREFIX = "xuanci-agent-"

# config_key -> (显示名称, on_action 动作, 命令行参数)
BINDINGS = {
    "explain_selection": ("解释选中文字", "explain_selection", "--explain-selection"),
    "explain_clipboard": ("解释剪贴板", "clipboard", "--explain-clipboard"),
    "open_settings": ("打开设置", "settings", "--settings"),
}

_NAMED_KEYSYMS = {
    0x20: "space", 0x09: "Tab", 0x0D: "Return", 0x1B: "Escape",
    0x08: "BackSpace", 0x2E: "Delete", 0x2D: "Insert", 0x24: "Home",
    0x23: "End", 0x21: "Page_Up", 0x22: "Page_Down", 0x26: "Up",
    0x28: "Down", 0x25: "Left", 0x27: "Right", 0xBD: "minus",
    0xBB: "equal", 0xBC: "comma", 0xBE: "period", 0xBF: "slash",
    0xDC: "backslash", 0xBA: "semicolon", 0xDE: "apostrophe",
    0xDB: "bracketleft", 0xDD: "bracketright", 0xC0: "grave",
}


def _gnome_binding(text: str | None) -> str | None:
    """把 'Ctrl+Alt+E' 转成 GNOME 的 '<Control><Alt>e'。"""
    parsed = hotkeymod.parse(text)
    if not parsed:
        return None
    mods, code = parsed
    out = ""
    if mods & hotkeymod.MOD_CONTROL:
        out += "<Control>"
    if mods & hotkeymod.MOD_ALT:
        out += "<Alt>"
    if mods & hotkeymod.MOD_SHIFT:
        out += "<Shift>"
    if mods & hotkeymod.MOD_WIN:
        out += "<Super>"
    if 0x41 <= code <= 0x5A:
        key = chr(code).lower()
    elif 0x30 <= code <= 0x39:
        key = chr(code)
    elif 0x70 <= code <= 0x87:
        key = f"F{code - 0x6F}"
    else:
        key = _NAMED_KEYSYMS.get(code)
    if not key:
        return None
    return out + key


def _gvariant_string(value: str) -> str:
    escaped = value.replace("\\", "\\\\").replace("'", "\\'")
    return "'" + escaped + "'"


def _gvariant_list(values: list[str]) -> str:
    return "[" + ", ".join(_gvariant_string(v) for v in values) + "]"


def _gsettings(*args: str) -> tuple[bool, str]:
    exe = shutil.which("gsettings")
    if not exe:
        return False, ""
    try:
        out = subprocess.run([exe, *args], capture_output=True, timeout=4)
        text = out.stdout.decode("utf-8", "replace")
        if out.returncode != 0:
            log.debug("gsettings %s 失败：%s", args, out.stderr.decode("utf-8", "replace"))
            return False, text
        return True, text
    except Exception:
        log.debug("执行 gsettings 失败", exc_info=True)
        return False, ""


def _read_custom_paths() -> list[str]:
    ok, raw = _gsettings("get", MEDIA_KEYS_SCHEMA, "custom-keybindings")
    if not ok:
        return []
    raw = raw.strip()
    if raw.startswith("@as "):
        raw = raw[4:]
    try:
        value = ast.literal_eval(raw)
    except Exception:
        return []
    return [str(item) for item in value] if isinstance(value, list) else []


class TrayIcon:
    """Linux 版兼容接口：托盘图标不可用，但保留热键、提示与通知。"""

    def __init__(self, icon_path: Path, on_action, get_enabled, get_autostart,
                 title="划词助手", hotkeys=None, get_hotkeys=None):
        self.icon_path = str(icon_path)
        self.on_action = on_action
        self.get_enabled = get_enabled
        self.get_autostart = get_autostart
        self.get_hotkeys = get_hotkeys
        self.title = title
        self.last_failures: list[str] = []
        self.mode = "unsupported"
        self._lock = threading.Lock()
        self._grabber: x11.HotkeyGrabber | None = None
        self._hotkeys = dict(hotkeys or hotkeymod.DEFAULTS)
        self._tooltip = title
        self._suspended = False
        self._running = False

    # ---------------------------------------------------------------- #
    def start(self) -> bool:
        # Wayland + GNOME 优先用系统自定义快捷键：XWayland 的 XGrabKey
        # 收不到原生 Wayland 窗口里的按键。
        if platform_util.is_wayland() and platform_util.is_gnome():
            self.mode = "gnome"
            ok = self._install()
            self._running = ok
            return ok
        if platform_util.has_x11() and x11.available():
            self.mode = "x11"
            self._grabber = x11.HotkeyGrabber(self._dispatch, self._current_hotkeys())
            ok = self._grabber.start()
            self.last_failures = list(self._grabber.last_failures)
            self._running = ok
            if ok:
                log.info("已通过 X11 注册全局快捷键")
                return True
            log.warning("X11 快捷键注册失败")
            self._grabber = None
        self.mode = "unsupported"
        log.warning("当前桌面不支持全局快捷键（需要 X11 或 GNOME Wayland）")
        return False

    def stop(self) -> None:
        self._running = False
        if self._grabber is not None:
            self._grabber.stop()
            self._grabber = None
        # Wayland 下保留系统快捷键，这样退出后仍可用快捷键重新唤起。

    # ---------------------------------------------------------------- #
    def set_hotkeys(self, hotkeys: dict | None) -> list[str]:
        with self._lock:
            self._hotkeys = dict(hotkeys or {})
        self.reload_hotkeys()
        return list(self.last_failures)

    def suspend_hotkeys(self) -> None:
        """录制新组合键时临时让出快捷键。"""
        self._suspended = True
        if self._grabber is not None:
            self._grabber.suspend_hotkeys()
        elif self.mode == "gnome":
            self._remove_custom_paths()

    def reload_hotkeys(self) -> None:
        self._suspended = False
        if self._grabber is not None:
            self.last_failures = self._grabber.set_hotkeys(self._current_hotkeys())
            return
        if self.mode == "gnome":
            self._install()

    # ---------------------------------------------------------------- #
    def set_tooltip(self, text: str) -> None:
        self._tooltip = text

    def balloon(self, title: str, message: str) -> None:
        try:
            platform_util.notify(title, message, self.icon_path)
        except Exception:
            log.debug("桌面通知失败", exc_info=True)

    # ---------------------------------------------------------------- #
    def _current_hotkeys(self) -> dict:
        with self._lock:
            if self._hotkeys:
                return dict(self._hotkeys)
        if self.get_hotkeys:
            try:
                return dict(self.get_hotkeys() or {})
            except Exception:
                log.exception("读取快捷键配置失败")
        return {}

    def _dispatch(self, action: str) -> None:
        try:
            self.on_action(action)
        except Exception:
            log.exception("快捷键回调失败")

    # ---------------------------------------------------------------- #
    # GNOME 自定义快捷键
    # ---------------------------------------------------------------- #
    def _slot_path(self, config_key: str) -> str:
        return CUSTOM_ROOT + SLOT_PREFIX + config_key.replace("_", "-") + "/"

    def _remove_custom_paths(self) -> None:
        current = _read_custom_paths()
        kept = [p for p in current if SLOT_PREFIX not in p]
        if kept != current:
            _gsettings("set", MEDIA_KEYS_SCHEMA, "custom-keybindings",
                       _gvariant_list(kept))
        for config_key in BINDINGS:
            _gsettings("reset", CUSTOM_SCHEMA + ":" + self._slot_path(config_key), "name")
            _gsettings("reset", CUSTOM_SCHEMA + ":" + self._slot_path(config_key), "command")
            _gsettings("reset", CUSTOM_SCHEMA + ":" + self._slot_path(config_key), "binding")

    def _install(self) -> bool:
        if not shutil.which("gsettings"):
            self.last_failures = [name for name, _a, _c in BINDINGS.values()]
            log.warning("找不到 gsettings，无法安装 GNOME 自定义快捷键")
            return False
        values = self._current_hotkeys()
        failures: list[str] = []
        wanted: list[str] = []
        for config_key, (name, _action, flag) in BINDINGS.items():
            raw = values.get(config_key)
            label = hotkeymod.normalize(raw) or (raw or "未设置")
            binding = _gnome_binding(raw)
            if not binding:
                failures.append(str(label))
                log.warning("快捷键 %s 未设置或格式不正确：%r", config_key, raw)
                continue
            path = self._slot_path(config_key)
            ok = _gsettings("set", CUSTOM_SCHEMA + ":" + path, "name",
                            _gvariant_string(f"划词助手：{name}"))
            ok = _gsettings("set", CUSTOM_SCHEMA + ":" + path, "command",
                            _gvariant_string(platform_util.launch_command(flag))) and ok
            ok = _gsettings("set", CUSTOM_SCHEMA + ":" + path, "binding",
                            _gvariant_string(binding)) and ok
            if not ok:
                failures.append(str(label))
                continue
            wanted.append(path)
            log.info("已写入 GNOME 快捷键 %s -> %s（%s）", label, binding, flag)

        current = [p for p in _read_custom_paths() if SLOT_PREFIX not in p]
        merged = current + [p for p in wanted if p not in current]
        if not _gsettings("set", MEDIA_KEYS_SCHEMA, "custom-keybindings",
                          _gvariant_list(merged)):
            failures.extend(str(hotkeymod.normalize(values.get(k)) or k)
                            for k in BINDINGS)
        self.last_failures = failures
        return not failures
