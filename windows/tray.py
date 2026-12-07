# -*- coding: utf-8 -*-
"""系统托盘图标（纯 ctypes 实现，无第三方依赖）。"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
import threading
import time
from pathlib import Path

import hotkeys as hotkeymod

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
shell32 = ctypes.WinDLL("shell32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

LRESULT = ctypes.c_ssize_t
WNDPROC = ctypes.WINFUNCTYPE(LRESULT, wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM)
HICON = wt.HANDLE
HCURSOR = wt.HANDLE
HBRUSH = wt.HANDLE

WM_DESTROY = 0x0002
WM_CLOSE = 0x0010
WM_NULL = 0x0000
WM_COMMAND = 0x0111
WM_CONTEXTMENU = 0x007B
WM_RBUTTONUP = 0x0205
WM_LBUTTONDBLCLK = 0x0203
WM_HOTKEY = 0x0312
WM_TIMER = 0x0113
WM_APP = 0x8000
WM_TRAY = WM_APP + 21
WM_HOTKEYS_SUSPEND = WM_APP + 31
WM_HOTKEYS_RELOAD = WM_APP + 32

NIM_ADD = 0
NIM_MODIFY = 1
NIM_DELETE = 2
NIF_MESSAGE = 0x0001
NIF_ICON = 0x0002
NIF_TIP = 0x0004
NIF_INFO = 0x0010
NIIF_INFO = 0x0001

MF_STRING = 0x0000
MF_SEPARATOR = 0x0800
MF_CHECKED = 0x0008
MF_GRAYED = 0x0001
TPM_RIGHTBUTTON = 0x0002
TPM_RETURNCMD = 0x0100
TPM_NONOTIFY = 0x0080
IMAGE_ICON = 1
LR_LOADFROMFILE = 0x0010
LR_DEFAULTSIZE = 0x0040
IDI_APPLICATION = 32512

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_NOREPEAT = 0x4000

ID_TOGGLE = 1001
ID_CLIP = 1002
ID_SETTINGS = 1003
ID_AUTOSTART = 1004
ID_QUIT = 1005
ID_HISTORY = 1006

HOTKEY_CLIP = 1
HOTKEY_SETTINGS = 2
HOTKEY_SELECT = 3
HOTKEY_BINDINGS = {
    HOTKEY_SELECT: ("explain_selection", "explain_selection"),
    HOTKEY_CLIP: ("explain_clipboard", "clipboard"),
    HOTKEY_SETTINGS: ("open_settings", "settings"),
}
TIMER_TRAY_RETRY = 1


class GUID(ctypes.Structure):
    _fields_ = [("Data1", wt.DWORD), ("Data2", wt.WORD), ("Data3", wt.WORD),
                ("Data4", ctypes.c_ubyte * 8)]


class NOTIFYICONDATAW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.DWORD),
        ("hWnd", wt.HWND),
        ("uID", wt.UINT),
        ("uFlags", wt.UINT),
        ("uCallbackMessage", wt.UINT),
        ("hIcon", HICON),
        ("szTip", wt.WCHAR * 128),
        ("dwState", wt.DWORD),
        ("dwStateMask", wt.DWORD),
        ("szInfo", wt.WCHAR * 256),
        ("uVersion", wt.UINT),
        ("szInfoTitle", wt.WCHAR * 64),
        ("dwInfoFlags", wt.DWORD),
        ("guidItem", GUID),
        ("hBalloonIcon", HICON),
    ]


class WNDCLASSEXW(ctypes.Structure):
    _fields_ = [
        ("cbSize", wt.UINT),
        ("style", wt.UINT),
        ("lpfnWndProc", WNDPROC),
        ("cbClsExtra", ctypes.c_int),
        ("cbWndExtra", ctypes.c_int),
        ("hInstance", wt.HINSTANCE),
        ("hIcon", HICON),
        ("hCursor", HCURSOR),
        ("hbrBackground", HBRUSH),
        ("lpszMenuName", wt.LPCWSTR),
        ("lpszClassName", wt.LPCWSTR),
        ("hIconSm", HICON),
    ]


user32.RegisterClassExW.argtypes = [ctypes.POINTER(WNDCLASSEXW)]
user32.RegisterClassExW.restype = wt.ATOM
user32.CreateWindowExW.argtypes = [wt.DWORD, wt.LPCWSTR, wt.LPCWSTR, wt.DWORD,
                                   ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                   wt.HWND, wt.HMENU, wt.HINSTANCE, wt.LPVOID]
user32.CreateWindowExW.restype = wt.HWND
user32.DefWindowProcW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.DefWindowProcW.restype = LRESULT
user32.DestroyWindow.argtypes = [wt.HWND]
user32.DestroyWindow.restype = wt.BOOL
user32.PostQuitMessage.argtypes = [ctypes.c_int]
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
user32.GetMessageW.restype = ctypes.c_int
user32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.restype = LRESULT
user32.RegisterHotKey.argtypes = [wt.HWND, ctypes.c_int, wt.UINT, wt.UINT]
user32.RegisterHotKey.restype = wt.BOOL
user32.UnregisterHotKey.argtypes = [wt.HWND, ctypes.c_int]
user32.SendMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.SendMessageW.restype = LRESULT
user32.LoadImageW.argtypes = [wt.HINSTANCE, wt.LPCWSTR, wt.UINT, ctypes.c_int, ctypes.c_int, wt.UINT]
user32.LoadImageW.restype = wt.HANDLE
user32.LoadIconW.argtypes = [wt.HINSTANCE, wt.LPCWSTR]
user32.LoadIconW.restype = wt.HANDLE
user32.CreatePopupMenu.restype = wt.HMENU
user32.AppendMenuW.argtypes = [wt.HMENU, wt.UINT, ctypes.c_size_t, wt.LPCWSTR]
user32.AppendMenuW.restype = wt.BOOL
user32.TrackPopupMenu.argtypes = [wt.HMENU, wt.UINT, ctypes.c_int, ctypes.c_int,
                                  ctypes.c_int, wt.HWND, wt.LPVOID]
user32.TrackPopupMenu.restype = ctypes.c_int
user32.DestroyMenu.argtypes = [wt.HMENU]
user32.SetTimer.argtypes = [wt.HWND, ctypes.c_size_t, wt.UINT, ctypes.c_void_p]
user32.SetTimer.restype = ctypes.c_size_t
user32.KillTimer.argtypes = [wt.HWND, ctypes.c_size_t]
user32.KillTimer.restype = wt.BOOL
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.PostMessageW.argtypes = [wt.HWND, wt.UINT, wt.WPARAM, wt.LPARAM]
user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.GetCursorPos.restype = wt.BOOL
shell32.Shell_NotifyIconW.argtypes = [wt.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
shell32.Shell_NotifyIconW.restype = wt.BOOL
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
kernel32.GetModuleHandleW.restype = wt.HMODULE


class TrayIcon:
    """托盘 + 全局快捷键。回调都通过 on_action(action_name) 抛给主线程。"""

    def __init__(self, icon_path: Path, on_action, get_enabled, get_autostart,
                 title="划词助手", hotkeys=None, get_hotkeys=None):
        self.icon_path = str(icon_path)
        self.on_action = on_action
        self.get_enabled = get_enabled
        self.get_autostart = get_autostart
        self.get_hotkeys = get_hotkeys
        self.title = title
        self.hwnd = 0
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._wndproc_ref = None
        self._hicon = None
        self._lock = threading.Lock()
        self._nid = None
        self._ok = False
        self._hotkeys = dict(hotkeys or hotkeymod.DEFAULTS)
        self._hotkey_lock = threading.Lock()
        self._registered: dict[int, str] = {}
        self._failed: list[str] = []
        self.last_failures: list[str] = []

    # ---------------------------------------------------------------- #
    def start(self) -> bool:
        if self._thread and self._thread.is_alive():
            return self._ok
        self._thread = threading.Thread(target=self._run, name="Tray", daemon=True)
        self._thread.start()
        self._ready.wait(3.0)
        return self._ok

    def stop(self) -> None:
        try:
            if self.hwnd:
                user32.PostMessageW(self.hwnd, WM_CLOSE, 0, 0)
        except Exception:
            pass

    # ---------------------------------------------------------------- #
    # 快捷键
    # ---------------------------------------------------------------- #
    def set_hotkeys(self, hotkeys: dict | None) -> list[str]:
        with self._hotkey_lock:
            self._hotkeys = dict(hotkeys or {})
        self.reload_hotkeys()
        failures = list(self._failed)
        self.last_failures = failures
        return failures

    def suspend_hotkeys(self) -> None:
        """暂时注销全部快捷键（设置窗口录制组合键时使用）。"""
        if not self.hwnd:
            return
        try:
            user32.SendMessageW(self.hwnd, WM_HOTKEYS_SUSPEND, 0, 0)
        except Exception:
            log.exception("暂停全局快捷键失败")

    def reload_hotkeys(self) -> None:
        if not self.hwnd:
            return
        try:
            user32.SendMessageW(self.hwnd, WM_HOTKEYS_RELOAD, 0, 0)
        except Exception:
            log.exception("重新注册全局快捷键失败")

    def _current_hotkeys(self) -> dict:
        with self._hotkey_lock:
            if self._hotkeys:
                return dict(self._hotkeys)
        if self.get_hotkeys:
            try:
                return dict(self.get_hotkeys() or {})
            except Exception:
                log.exception("读取快捷键配置失败")
        return {}

    def _unregister_hotkeys(self) -> None:
        for hk_id in list(HOTKEY_BINDINGS):
            try:
                user32.UnregisterHotKey(self.hwnd, hk_id)
            except Exception:
                pass
        self._registered.clear()
        self._failed.clear()

    def _register_hotkeys(self) -> None:
        self._unregister_hotkeys()
        values = self._current_hotkeys()
        for hk_id, (config_key, action) in HOTKEY_BINDINGS.items():
            raw = values.get(config_key)
            parsed = hotkeymod.parse(raw)
            label = hotkeymod.normalize(raw) or (raw or "未设置")
            if not parsed:
                log.warning("快捷键 %s 未设置或格式不正确：%r", config_key, raw)
                self._failed.append(str(label))
                continue
            mods, key = parsed
            if user32.RegisterHotKey(self.hwnd, hk_id,
                                     mods | hotkeymod.MOD_NOREPEAT, key):
                self._registered[hk_id] = label
                log.info("已注册快捷键 %s -> %s", label, action)
            else:
                err = ctypes.get_last_error()
                log.warning("注册全局快捷键 %s 失败：%s（可能被其他程序占用）", label, err)
                self._failed.append(str(label))

    def set_tooltip(self, text: str) -> None:
        if not self._ok or not self._nid:
            return
        with self._lock:
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = self.hwnd
            nid.uID = 1
            nid.uFlags = NIF_TIP
            nid.szTip = text[:127]
            shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))

    def balloon(self, title: str, message: str) -> None:
        if not self._ok:
            return
        try:
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = self.hwnd
            nid.uID = 1
            nid.uFlags = NIF_INFO
            nid.szInfo = message[:255]
            nid.szInfoTitle = title[:63]
            nid.dwInfoFlags = NIIF_INFO
            nid.uVersion = 10000
            shell32.Shell_NotifyIconW(NIM_MODIFY, ctypes.byref(nid))
        except Exception:
            log.exception("托盘气泡提示失败")

    # ---------------------------------------------------------------- #
    def _run(self) -> None:
        try:
            hinst = kernel32.GetModuleHandleW(None)
            self._wndproc_ref = WNDPROC(self._wndproc)
            cls = WNDCLASSEXW()
            cls.cbSize = ctypes.sizeof(WNDCLASSEXW)
            cls.lpfnWndProc = self._wndproc_ref
            cls.hInstance = hinst
            cls.lpszClassName = "XuanCiTrayWindow"
            if not user32.RegisterClassExW(ctypes.byref(cls)):
                err = ctypes.get_last_error()
                if err != 1410:  # class already exists
                    log.error("注册托盘窗口类失败：%s", err)
                    self._ready.set()
                    return
            self.hwnd = user32.CreateWindowExW(0, "XuanCiTrayWindow", self.title, 0,
                                               0, 0, 0, 0, None, None, hinst, None)
            if not self.hwnd:
                log.error("创建托盘窗口失败：%s", ctypes.get_last_error())
                self._ready.set()
                return
            self._hicon = user32.LoadImageW(None, self.icon_path, IMAGE_ICON, 0, 0,
                                            LR_LOADFROMFILE | LR_DEFAULTSIZE)
            if not self._hicon:
                self._hicon = user32.LoadIconW(None, wt.LPCWSTR(IDI_APPLICATION))
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = self.hwnd
            nid.uID = 1
            nid.uFlags = NIF_MESSAGE | NIF_ICON | NIF_TIP
            nid.uCallbackMessage = WM_TRAY
            nid.hIcon = self._hicon
            nid.szTip = (self.title + " · 按快捷键解释")[:127]
            ok = False
            for _ in range(20):
                if shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(nid)):
                    ok = True
                    break
                time.sleep(0.15)
            self._nid = nid
            self._ok = ok
            if not ok:
                log.warning("添加托盘图标失败（Explorer 可能未就绪），稍后重试")
                try:
                    user32.SetTimer(self.hwnd, TIMER_TRAY_RETRY, 2000, None)
                except Exception:
                    pass
            try:
                self._register_hotkeys()
            except Exception:
                log.exception("注册全局快捷键异常")
            self._ready.set()
            msg = wt.MSG()
            while user32.GetMessageW(ctypes.byref(msg), None, 0, 0) > 0:
                user32.TranslateMessage(ctypes.byref(msg))
                user32.DispatchMessageW(ctypes.byref(msg))
            try:
                shell32.Shell_NotifyIconW(NIM_DELETE, ctypes.byref(nid))
            except Exception:
                pass
            self._ok = False
            log.info("托盘已退出")
        except Exception:
            log.exception("托盘线程异常")
            self._ready.set()

    # ---------------------------------------------------------------- #
    def _try_add_icon(self) -> None:
        if self._ok or not self._nid:
            return
        with self._lock:
            try:
                if shell32.Shell_NotifyIconW(NIM_ADD, ctypes.byref(self._nid)):
                    self._ok = True
                    log.info("托盘图标已补加")
                    try:
                        user32.KillTimer(self.hwnd, TIMER_TRAY_RETRY)
                    except Exception:
                        pass
            except Exception:
                log.exception("补加托盘图标失败")

    def _show_menu(self) -> None:
        try:
            menu = user32.CreatePopupMenu()
            enabled = bool(self.get_enabled())
            autostart = bool(self.get_autostart())
            user32.AppendMenuW(menu, MF_STRING, ID_TOGGLE, "暂停划词" if enabled else "启用划词")
            user32.AppendMenuW(menu, MF_STRING, ID_CLIP, "解释剪贴板内容")
            user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            user32.AppendMenuW(menu, MF_STRING, ID_HISTORY, "历史记录…")
            user32.AppendMenuW(menu, MF_STRING, ID_SETTINGS, "设置…")
            user32.AppendMenuW(menu, MF_STRING | (MF_CHECKED if autostart else 0), ID_AUTOSTART, "开机自启")
            user32.AppendMenuW(menu, MF_SEPARATOR, 0, None)
            user32.AppendMenuW(menu, MF_STRING, ID_QUIT, "退出")
            pt = wt.POINT()
            user32.GetCursorPos(ctypes.byref(pt))
            user32.SetForegroundWindow(self.hwnd)
            cmd = user32.TrackPopupMenu(menu, TPM_RIGHTBUTTON | TPM_RETURNCMD | TPM_NONOTIFY,
                                        pt.x, pt.y, 0, self.hwnd, None)
            user32.PostMessageW(self.hwnd, WM_NULL, 0, 0)
            user32.DestroyMenu(menu)
            mapping = {
                ID_TOGGLE: "toggle", ID_CLIP: "clipboard", ID_SETTINGS: "settings",
                ID_AUTOSTART: "autostart", ID_QUIT: "quit", ID_HISTORY: "history",
            }
            if cmd in mapping:
                self._dispatch(mapping[cmd])
        except Exception:
            log.exception("显示托盘菜单失败")

    def _dispatch(self, action: str) -> None:
        try:
            self.on_action(action)
        except Exception:
            log.exception("托盘回调失败")

    def _wndproc(self, hwnd, msg, wparam, lparam):
        try:
            if msg == WM_TRAY:
                event = int(lparam) & 0xFFFF
                if event in (WM_RBUTTONUP, WM_CONTEXTMENU):
                    self._show_menu()
                elif event == WM_LBUTTONDBLCLK:
                    self._dispatch("settings")
                return 0
            if msg == WM_HOTKEY:
                binding = HOTKEY_BINDINGS.get(int(wparam))
                if binding:
                    log.info("收到快捷键：%s", binding[1])
                    self._dispatch(binding[1])
                else:
                    log.warning("收到未知快捷键 id=%s", int(wparam))
                return 0
            if msg == WM_HOTKEYS_SUSPEND:
                self._unregister_hotkeys()
                return 0
            if msg == WM_HOTKEYS_RELOAD:
                try:
                    self._register_hotkeys()
                except Exception:
                    log.exception("重新注册快捷键异常")
                return 0
            if msg == WM_TIMER:
                if int(wparam) == TIMER_TRAY_RETRY:
                    self._try_add_icon()
                return 0
            if msg == WM_CLOSE:
                user32.DestroyWindow(hwnd)
                return 0
            if msg == WM_DESTROY:
                try:
                    self._unregister_hotkeys()
                except Exception:
                    pass
                user32.PostQuitMessage(0)
                return 0
        except Exception:
            log.exception("托盘窗口过程异常")
        return user32.DefWindowProcW(hwnd, msg, wparam, lparam)
