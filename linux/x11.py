# -*- coding: utf-8 -*-
"""Linux/X11 支持：光标与工作区查询、全局快捷键（XGrabKey）。

不依赖第三方 Python 包，只用 ctypes 调用系统里的 libX11 / libXinerama。
Wayland 会话下的全局快捷键由 linux/tray.py 通过 GNOME 自定义快捷键安装。
"""
from __future__ import annotations

import ctypes
import logging
import os
import select
import threading
import time

import hotkeys as hotkeymod
import platform_util

log = logging.getLogger(__name__)

c_void_p = ctypes.c_void_p
c_int = ctypes.c_int
c_uint = ctypes.c_uint
c_ulong = ctypes.c_ulong
c_long = ctypes.c_long
c_bool = ctypes.c_int
c_char_p = ctypes.c_char_p


class XKeyEvent(ctypes.Structure):
    _fields_ = [
        ("type", c_int),
        ("serial", c_ulong),
        ("send_event", c_bool),
        ("display", c_void_p),
        ("window", c_ulong),
        ("root", c_ulong),
        ("subwindow", c_ulong),
        ("time", c_ulong),
        ("x", c_int),
        ("y", c_int),
        ("x_root", c_int),
        ("y_root", c_int),
        ("state", c_uint),
        ("keycode", c_uint),
        ("same_screen", c_bool),
    ]


class XEvent(ctypes.Union):
    _fields_ = [
        ("type", c_int),
        ("xkey", XKeyEvent),
        ("pad", c_long * 24),
    ]


class XErrorEvent(ctypes.Structure):
    _fields_ = [
        ("type", c_int),
        ("display", c_void_p),
        ("resourceid", c_ulong),
        ("serial", c_ulong),
        ("error_code", ctypes.c_ubyte),
        ("request_code", ctypes.c_ubyte),
        ("minor_code", ctypes.c_ubyte),
    ]


class XineramaScreenInfo(ctypes.Structure):
    _fields_ = [
        ("screen_number", c_int),
        ("x_org", ctypes.c_short),
        ("y_org", ctypes.c_short),
        ("width", ctypes.c_short),
        ("height", ctypes.c_short),
    ]


ERROR_HANDLER = ctypes.CFUNCTYPE(c_int, c_void_p, ctypes.POINTER(XErrorEvent))

KeyPress = 2
MappingNotify = 34
GrabModeAsync = 1
BadAccess = 10

ShiftMask = 1 << 0
LockMask = 1 << 1
ControlMask = 1 << 2
Mod1Mask = 1 << 3
Mod2Mask = 1 << 4
Mod4Mask = 1 << 6

_NET_WORKAREA = b"_NET_WORKAREA"
_XA_CARDINAL = 6

_lib = None
_lib_error = ""
_error_codes: list[int] = []
_error_handler_ref = None


def _error_handler(_display, event):
    try:
        _error_codes.append(int(event.contents.error_code))
    except Exception:
        pass
    return 0


def load() -> bool:
    """加载 libX11（以及可选的 libXinerama），失败返回 False。"""
    global _lib, _lib_error, _error_handler_ref
    if _lib is not None:
        return True
    if not platform_util.has_x11():
        _lib_error = "当前会话没有 DISPLAY（可能是 Wayland）"
        return False
    try:
        lib = ctypes.CDLL("libX11.so.6")
    except OSError as exc:
        _lib_error = str(exc)
        return False

    lib.XOpenDisplay.argtypes = [c_char_p]
    lib.XOpenDisplay.restype = c_void_p
    lib.XCloseDisplay.argtypes = [c_void_p]
    lib.XDefaultRootWindow.argtypes = [c_void_p]
    lib.XDefaultRootWindow.restype = c_ulong
    lib.XDefaultScreen.argtypes = [c_void_p]
    lib.XDefaultScreen.restype = c_int
    lib.XDisplayWidth.argtypes = [c_void_p, c_int]
    lib.XDisplayWidth.restype = c_int
    lib.XDisplayHeight.argtypes = [c_void_p, c_int]
    lib.XDisplayHeight.restype = c_int
    lib.XQueryPointer.argtypes = [
        c_void_p, c_ulong, ctypes.POINTER(c_ulong), ctypes.POINTER(c_ulong),
        ctypes.POINTER(c_int), ctypes.POINTER(c_int),
        ctypes.POINTER(c_int), ctypes.POINTER(c_int), ctypes.POINTER(c_uint),
    ]
    lib.XQueryPointer.restype = c_bool
    lib.XInternAtom.argtypes = [c_void_p, c_char_p, c_bool]
    lib.XInternAtom.restype = c_ulong
    lib.XGetWindowProperty.argtypes = [
        c_void_p, c_ulong, c_ulong, c_long, c_long, c_bool, c_ulong,
        ctypes.POINTER(c_ulong), ctypes.POINTER(c_int), ctypes.POINTER(c_ulong),
        ctypes.POINTER(c_ulong), ctypes.POINTER(ctypes.POINTER(ctypes.c_ubyte)),
    ]
    lib.XGetWindowProperty.restype = c_int
    lib.XFree.argtypes = [c_void_p]
    lib.XKeysymToKeycode.argtypes = [c_void_p, c_ulong]
    lib.XKeysymToKeycode.restype = ctypes.c_ubyte
    lib.XGrabKey.argtypes = [c_void_p, c_int, c_uint, c_ulong, c_bool, c_int, c_int]
    lib.XGrabKey.restype = c_int
    lib.XUngrabKey.argtypes = [c_void_p, c_int, c_uint, c_ulong]
    lib.XSelectInput.argtypes = [c_void_p, c_ulong, c_long]
    lib.XSync.argtypes = [c_void_p, c_bool]
    lib.XFlush.argtypes = [c_void_p]
    lib.XPending.argtypes = [c_void_p]
    lib.XPending.restype = c_int
    lib.XNextEvent.argtypes = [c_void_p, ctypes.POINTER(XEvent)]
    lib.XConnectionNumber.argtypes = [c_void_p]
    lib.XConnectionNumber.restype = c_int
    lib.XSetErrorHandler.argtypes = [ERROR_HANDLER]
    lib.XSetErrorHandler.restype = c_void_p
    lib.XRefreshKeyboardMapping.argtypes = [ctypes.POINTER(XEvent)]

    _error_handler_ref = ERROR_HANDLER(_error_handler)
    lib.XSetErrorHandler(_error_handler_ref)
    _lib = lib
    return True


def _open_display():
    if not load():
        return None
    try:
        return _lib.XOpenDisplay(None)
    except Exception:
        log.exception("打开 X11 Display 失败")
        return None


def open_display():
    return _open_display()


def close_display(disp) -> None:
    if disp and _lib is not None:
        try:
            _lib.XCloseDisplay(disp)
        except Exception:
            pass


def query_pointer(disp) -> tuple[int, int, int] | None:
    """返回 (x, y, 按钮/修饰键掩码)。"""
    if not disp or _lib is None:
        return None
    try:
        root = _lib.XDefaultRootWindow(disp)
        root_ret = c_ulong()
        child_ret = c_ulong()
        rx, ry = c_int(), c_int()
        wx, wy = c_int(), c_int()
        mask = c_uint()
        if _lib.XQueryPointer(disp, root, ctypes.byref(root_ret),
                              ctypes.byref(child_ret), ctypes.byref(rx),
                              ctypes.byref(ry), ctypes.byref(wx),
                              ctypes.byref(wy), ctypes.byref(mask)):
            return int(rx.value), int(ry.value), int(mask.value)
    except Exception:
        log.debug("查询鼠标状态失败", exc_info=True)
    return None


def available() -> bool:
    return load()


# --------------------------------------------------------------------------- #
# 光标 / 工作区
# --------------------------------------------------------------------------- #
def cursor_pos() -> tuple[int, int]:
    disp = _open_display()
    if not disp:
        return 0, 0
    try:
        root = _lib.XDefaultRootWindow(disp)
        root_ret = c_ulong()
        child_ret = c_ulong()
        rx, ry = c_int(), c_int()
        wx, wy = c_int(), c_int()
        mask = c_uint()
        if _lib.XQueryPointer(disp, root, ctypes.byref(root_ret),
                              ctypes.byref(child_ret), ctypes.byref(rx),
                              ctypes.byref(ry), ctypes.byref(wx),
                              ctypes.byref(wy), ctypes.byref(mask)):
            return int(rx.value), int(ry.value)
    except Exception:
        log.debug("读取光标位置失败", exc_info=True)
    finally:
        _lib.XCloseDisplay(disp)
    return 0, 0


def _workarea_full(disp) -> tuple[int, int, int, int] | None:
    try:
        root = _lib.XDefaultRootWindow(disp)
        atom = _lib.XInternAtom(disp, _NET_WORKAREA, False)
        if not atom:
            return None
        actual_type = c_ulong()
        actual_format = c_int()
        nitems = c_ulong()
        after = c_ulong()
        prop = ctypes.POINTER(ctypes.c_ubyte)()
        status = _lib.XGetWindowProperty(
            disp, root, atom, 0, 16, False, _XA_CARDINAL,
            ctypes.byref(actual_type), ctypes.byref(actual_format),
            ctypes.byref(nitems), ctypes.byref(after), ctypes.byref(prop),
        )
        if status != 0 or not prop:
            return None
        try:
            if int(nitems.value) < 4:
                return None
            values = ctypes.cast(prop, ctypes.POINTER(c_ulong))
            x, y, w, h = (int(values[i]) for i in range(4))
            if w > 0 and h > 0:
                return x, y, x + w, y + h
        finally:
            _lib.XFree(prop)
    except Exception:
        log.debug("读取 _NET_WORKAREA 失败", exc_info=True)
    return None


def _monitors(disp) -> list[tuple[int, int, int, int]]:
    try:
        xinerama = ctypes.CDLL("libXinerama.so.1")
        xinerama.XineramaIsActive.argtypes = [c_void_p]
        xinerama.XineramaIsActive.restype = c_bool
        xinerama.XineramaQueryScreens.argtypes = [c_void_p, ctypes.POINTER(c_int)]
        xinerama.XineramaQueryScreens.restype = ctypes.POINTER(XineramaScreenInfo)
        if xinerama.XineramaIsActive(disp):
            count = c_int()
            screens = xinerama.XineramaQueryScreens(disp, ctypes.byref(count))
            if screens and count.value > 0:
                data = [(int(screens[i].x_org), int(screens[i].y_org),
                         int(screens[i].x_org) + int(screens[i].width),
                         int(screens[i].y_org) + int(screens[i].height))
                        for i in range(int(count.value))]
                _lib.XFree(screens)
                if data:
                    return data
    except Exception:
        log.debug("Xinerama 查询失败", exc_info=True)
    try:
        screen = _lib.XDefaultScreen(disp)
        w = int(_lib.XDisplayWidth(disp, screen))
        h = int(_lib.XDisplayHeight(disp, screen))
        return [(0, 0, w, h)]
    except Exception:
        return []


def workarea_at(x: int, y: int) -> tuple[int, int, int, int]:
    """返回 (left, top, right, bottom)，尽量排除任务栏。"""
    disp = _open_display()
    if not disp:
        return 0, 0, 1280, 720
    try:
        monitors = _monitors(disp)
        target = None
        for rect in monitors:
            if rect[0] <= x <= rect[2] and rect[1] <= y <= rect[3]:
                target = rect
                break
        if target is None:
            target = monitors[0] if monitors else (0, 0, 1280, 720)
        full = _workarea_full(disp)
        if full:
            left = max(target[0], full[0])
            top = max(target[1], full[1])
            right = min(target[2], full[2])
            bottom = min(target[3], full[3])
            if right > left and bottom > top:
                return left, top, right, bottom
        return target
    finally:
        _lib.XCloseDisplay(disp)


def screen_size() -> tuple[int, int]:
    wa = workarea_at(0, 0)
    return wa[2], wa[3]


# --------------------------------------------------------------------------- #
# 快捷键
# --------------------------------------------------------------------------- #
_MODS = {
    hotkeymod.MOD_SHIFT: ShiftMask,
    hotkeymod.MOD_CONTROL: ControlMask,
    hotkeymod.MOD_ALT: Mod1Mask,
    hotkeymod.MOD_WIN: Mod4Mask,
}

_VK_KEYSYMS = {
    0x20: 0x0020, 0x09: 0xFF09, 0x0D: 0xFF0D, 0x1B: 0xFF1B,
    0x08: 0xFF08, 0x2E: 0xFFFF, 0x2D: 0xFF63, 0x24: 0xFF50,
    0x23: 0xFF57, 0x21: 0xFF55, 0x22: 0xFF56, 0x26: 0xFF52,
    0x28: 0xFF54, 0x25: 0xFF51, 0x27: 0xFF53, 0xBD: 0x002D,
    0xBB: 0x003D, 0xBC: 0x002C, 0xBE: 0x002E, 0xBF: 0x002F,
    0xDC: 0x005C, 0xBA: 0x003B, 0xDE: 0x0027, 0xDB: 0x005B,
    0xDD: 0x005D, 0xC0: 0x0060,
}


def _vk_to_keysym(vk: int) -> int | None:
    if 0x41 <= vk <= 0x5A:
        return 0x61 + (vk - 0x41)
    if 0x30 <= vk <= 0x39:
        return 0x30 + (vk - 0x30)
    if 0x70 <= vk <= 0x87:
        return 0xFFBE + (vk - 0x70)
    return _VK_KEYSYMS.get(vk)


def _binding_keysym(text: str | None) -> tuple[int, int] | None:
    parsed = hotkeymod.parse(text)
    if not parsed:
        return None
    mods, vk = parsed
    mask = 0
    for flag, xmask in _MODS.items():
        if mods & flag:
            mask |= xmask
    keysym = _vk_to_keysym(int(vk))
    if not keysym:
        return None
    return mask, keysym


BINDINGS = {
    "explain_selection": "explain_selection",
    "explain_clipboard": "clipboard",
    "open_settings": "settings",
}


class HotkeyGrabber:
    """在独立线程里用 XGrabKey 注册全局快捷键。"""

    def __init__(self, on_action, hotkeys: dict | None = None):
        self.on_action = on_action
        self._hotkeys = dict(hotkeys or {})
        self._lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._stop = threading.Event()
        self._wake_r = -1
        self._wake_w = -1
        self._reload = True
        self._suspended = False
        self._ok = False
        self.last_failures: list[str] = []
        self._grabbed: list[tuple[int, int]] = []
        self._active: list[tuple[str, int, int]] = []
        self._last_fire: dict[str, float] = {}
        self._applied = threading.Event()
        self._applied.set()

    # ---------------------------------------------------------------- #
    def start(self) -> bool:
        if not platform_util.has_x11() or not load():
            return False
        if self._thread and self._thread.is_alive():
            return self._ok
        self._stop.clear()
        self._ready.clear()
        self._thread = threading.Thread(target=self._run, name="X11Hotkeys", daemon=True)
        self._thread.start()
        self._ready.wait(2.5)
        return self._ok

    def stop(self) -> None:
        self._stop.set()
        self._wake()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.5)

    def set_hotkeys(self, hotkeys: dict | None) -> list[str]:
        with self._lock:
            self._hotkeys = dict(hotkeys or {})
            self._reload = True
        self._applied.clear()
        self._wake()
        if self._thread and self._thread.is_alive():
            self._applied.wait(1.0)
        return list(self.last_failures)

    def reload_hotkeys(self) -> None:
        with self._lock:
            self._reload = True
        self._wake()

    def suspend_hotkeys(self) -> None:
        with self._lock:
            self._suspended = True
        self._wake()

    def resume_hotkeys(self) -> None:
        with self._lock:
            self._suspended = False
            self._reload = True
        self._wake()

    # ---------------------------------------------------------------- #
    def _wake(self) -> None:
        try:
            if self._wake_w >= 0:
                os.write(self._wake_w, b"x")
        except OSError:
            pass

    def _run(self) -> None:
        disp = _open_display()
        if not disp:
            self._ready.set()
            return
        try:
            self._wake_r, self._wake_w = os.pipe()
            os.set_blocking(self._wake_r, False)
            os.set_blocking(self._wake_w, False)
        except Exception:
            self._wake_r = self._wake_w = -1
        root = _lib.XDefaultRootWindow(disp)
        try:
            _lib.XSelectInput(disp, root, 1 << 0)  # KeyPressMask
        except Exception:
            pass
        fd = int(_lib.XConnectionNumber(disp))
        self._ok = True
        self._ready.set()
        log.info("X11 全局快捷键线程已启动")
        was_suspended = False
        try:
            while not self._stop.is_set():
                with self._lock:
                    reload_now = self._reload
                    suspended = self._suspended
                    self._reload = False
                if reload_now or suspended != was_suspended:
                    self._apply(disp, root, clear_only=suspended)
                    was_suspended = suspended
                while _lib.XPending(disp):
                    event = XEvent()
                    _lib.XNextEvent(disp, ctypes.byref(event))
                    if event.type == KeyPress:
                        self._on_key(event.xkey)
                    elif event.type == MappingNotify:
                        try:
                            _lib.XRefreshKeyboardMapping(ctypes.byref(event))
                        except Exception:
                            pass
                        with self._lock:
                            self._reload = True
                watch = [fd] if self._wake_r < 0 else [fd, self._wake_r]
                try:
                    select.select(watch, [], [], 0.25)
                except (OSError, ValueError):
                    time.sleep(0.1)
                if self._wake_r >= 0:
                    try:
                        while os.read(self._wake_r, 256):
                            pass
                    except (BlockingIOError, OSError):
                        pass
        except Exception:
            log.exception("X11 快捷键线程异常")
        finally:
            self._ungrab(disp, root)
            try:
                _lib.XCloseDisplay(disp)
            except Exception:
                pass
            for fd_ in (self._wake_r, self._wake_w):
                try:
                    if fd_ >= 0:
                        os.close(fd_)
                except OSError:
                    pass
            self._wake_r = self._wake_w = -1
            self._ok = False
            log.info("X11 全局快捷键线程已停止")

    def _ungrab(self, disp, root) -> None:
        for keycode, mask in self._grabbed:
            try:
                for extra in (0, LockMask, Mod2Mask, LockMask | Mod2Mask):
                    _lib.XUngrabKey(disp, keycode, mask | extra, root)
            except Exception:
                pass
        self._grabbed.clear()
        try:
            _lib.XSync(disp, False)
        except Exception:
            pass

    def _apply(self, disp, root, clear_only: bool = False) -> None:
        self._ungrab(disp, root)
        self._active.clear()
        if clear_only:
            self.last_failures = []
            self._applied.set()
            return
        with self._lock:
            values = dict(self._hotkeys)
        failures: list[str] = []
        for config_key, action in BINDINGS.items():
            raw = values.get(config_key)
            label = hotkeymod.normalize(raw) or (raw or "未设置")
            parsed = _binding_keysym(raw)
            if not parsed:
                failures.append(str(label))
                log.warning("快捷键 %s 未设置或格式不正确：%r", config_key, raw)
                continue
            mods, keysym = parsed
            keycode = int(_lib.XKeysymToKeycode(disp, keysym))
            if not keycode:
                failures.append(str(label))
                log.warning("快捷键 %s 找不到对应的键码：%r", config_key, raw)
                continue
            _error_codes.clear()
            try:
                for extra in (0, LockMask, Mod2Mask, LockMask | Mod2Mask):
                    _lib.XGrabKey(disp, keycode, mods | extra, root,
                                  False, GrabModeAsync, GrabModeAsync)
                _lib.XSync(disp, False)
            except Exception:
                log.exception("注册快捷键失败：%s", label)
            if BadAccess in _error_codes:
                failures.append(str(label))
                log.warning("注册快捷键 %s 失败：已被其他程序占用", label)
                for extra in (0, LockMask, Mod2Mask, LockMask | Mod2Mask):
                    try:
                        _lib.XUngrabKey(disp, keycode, mods | extra, root)
                    except Exception:
                        pass
                continue
            self._grabbed.append((keycode, mods))
            self._active.append((action, keycode, mods))
            log.info("已注册 X11 快捷键 %s -> %s", label, action)
        self.last_failures = failures
        self._applied.set()

    def _on_key(self, key: XKeyEvent) -> None:
        state = int(key.state) & ~(LockMask | Mod2Mask)
        keycode = int(key.keycode)
        for action, want_code, want_mods in list(self._active):
            if keycode != want_code or state != want_mods:
                continue
            now = time.time()
            if now - self._last_fire.get(action, 0.0) < 0.3:
                return
            self._last_fire[action] = now
            log.info("收到快捷键：%s", action)
            try:
                self.on_action(action)
            except Exception:
                log.exception("快捷键回调失败")
            return
