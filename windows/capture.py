# -*- coding: utf-8 -*-
"""全局划词捕获：低级鼠标钩子 + 模拟 Ctrl+C + 剪贴板快照/恢复。"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import logging
import math
import threading
import time

log = logging.getLogger(__name__)

user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

ULONG_PTR = ctypes.c_size_t
LRESULT = ctypes.c_ssize_t
WPARAM = wt.WPARAM
LPARAM = wt.LPARAM

WH_MOUSE_LL = 14
WM_MOUSEMOVE = 0x0200
WM_LBUTTONDOWN = 0x0201
WM_LBUTTONUP = 0x0202
WM_QUIT = 0x0012

CF_TEXT = 1
CF_OEMTEXT = 7
CF_DIB = 8
CF_UNICODETEXT = 13
CF_HDROP = 15
CF_DIBV5 = 17

GMEM_MOVEABLE = 0x0002

VK_CONTROL = 0x11
VK_MENU = 0x12
VK_SHIFT = 0x10
VK_LWIN = 0x5B
VK_RWIN = 0x5C
VK_C = 0x43
KEYEVENTF_KEYUP = 0x0002
INPUT_KEYBOARD = 1


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [("dx", wt.LONG), ("dy", wt.LONG), ("mouseData", wt.DWORD),
                ("dwFlags", wt.DWORD), ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [("wVk", wt.WORD), ("wScan", wt.WORD), ("dwFlags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [("uMsg", wt.DWORD), ("wParamL", wt.WORD), ("wParamH", wt.WORD)]


class _INPUTUNION(ctypes.Union):
    _fields_ = [("mi", MOUSEINPUT), ("ki", KEYBDINPUT), ("hi", HARDWAREINPUT)]


class INPUT(ctypes.Structure):
    _anonymous_ = ("u",)
    _fields_ = [("type", wt.DWORD), ("u", _INPUTUNION)]


class MSLLHOOKSTRUCT(ctypes.Structure):
    _fields_ = [("pt", wt.POINT), ("mouseData", wt.DWORD), ("flags", wt.DWORD),
                ("time", wt.DWORD), ("dwExtraInfo", ULONG_PTR)]


class RECT(ctypes.Structure):
    _fields_ = [("left", wt.LONG), ("top", wt.LONG), ("right", wt.LONG), ("bottom", wt.LONG)]


class MONITORINFO(ctypes.Structure):
    _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", RECT), ("rcWork", RECT), ("dwFlags", wt.DWORD)]


HOOKPROC = ctypes.WINFUNCTYPE(LRESULT, ctypes.c_int, WPARAM, LPARAM)

user32.SetWindowsHookExW.argtypes = [ctypes.c_int, HOOKPROC, wt.HINSTANCE, wt.DWORD]
user32.SetWindowsHookExW.restype = wt.HHOOK
user32.CallNextHookEx.argtypes = [wt.HHOOK, ctypes.c_int, WPARAM, LPARAM]
user32.CallNextHookEx.restype = LRESULT
user32.UnhookWindowsHookEx.argtypes = [wt.HHOOK]
user32.GetMessageW.argtypes = [ctypes.POINTER(wt.MSG), wt.HWND, wt.UINT, wt.UINT]
user32.GetMessageW.restype = ctypes.c_int
user32.TranslateMessage.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.argtypes = [ctypes.POINTER(wt.MSG)]
user32.DispatchMessageW.restype = LRESULT
user32.GetDoubleClickTime.restype = wt.UINT
user32.GetClipboardSequenceNumber.restype = wt.DWORD
user32.OpenClipboard.argtypes = [wt.HWND]
user32.OpenClipboard.restype = wt.BOOL
user32.CloseClipboard.restype = wt.BOOL
user32.EmptyClipboard.restype = wt.BOOL
user32.GetClipboardData.argtypes = [wt.UINT]
user32.GetClipboardData.restype = wt.HANDLE
user32.SetClipboardData.argtypes = [wt.UINT, wt.HANDLE]
user32.SetClipboardData.restype = wt.HANDLE
user32.IsClipboardFormatAvailable.argtypes = [wt.UINT]
user32.IsClipboardFormatAvailable.restype = wt.BOOL
user32.EnumClipboardFormats.argtypes = [wt.UINT]
user32.EnumClipboardFormats.restype = wt.UINT
user32.SendInput.argtypes = [wt.UINT, ctypes.POINTER(INPUT), ctypes.c_int]
user32.SendInput.restype = wt.UINT
user32.GetForegroundWindow.restype = wt.HWND
user32.GetWindowThreadProcessId.argtypes = [wt.HWND, ctypes.POINTER(wt.DWORD)]
user32.GetWindowThreadProcessId.restype = wt.DWORD
user32.GetAsyncKeyState.argtypes = [ctypes.c_int]
user32.GetAsyncKeyState.restype = ctypes.c_short
user32.IsWindow.argtypes = [wt.HWND]
user32.IsWindow.restype = wt.BOOL
user32.SetForegroundWindow.argtypes = [wt.HWND]
user32.SetForegroundWindow.restype = wt.BOOL
user32.GetWindowTextLengthW.argtypes = [wt.HWND]
user32.GetWindowTextLengthW.restype = ctypes.c_int
user32.GetWindowTextW.argtypes = [wt.HWND, wt.LPWSTR, ctypes.c_int]
user32.GetWindowTextW.restype = ctypes.c_int
user32.MonitorFromPoint.restype = wt.HMONITOR
user32.GetMonitorInfoW.argtypes = [wt.HMONITOR, ctypes.POINTER(MONITORINFO)]
user32.GetMonitorInfoW.restype = wt.BOOL
user32.GetCursorPos.argtypes = [ctypes.POINTER(wt.POINT)]
user32.GetCursorPos.restype = wt.BOOL
user32.PostThreadMessageW.argtypes = [wt.DWORD, wt.UINT, WPARAM, LPARAM]
user32.PostThreadMessageW.restype = wt.BOOL

kernel32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = wt.HGLOBAL
kernel32.GlobalFree.argtypes = [wt.HGLOBAL]
kernel32.GlobalFree.restype = wt.HGLOBAL
kernel32.GlobalLock.argtypes = [wt.HGLOBAL]
kernel32.GlobalLock.restype = ctypes.c_void_p
kernel32.GlobalUnlock.argtypes = [wt.HGLOBAL]
kernel32.GlobalUnlock.restype = wt.BOOL
kernel32.GlobalSize.argtypes = [wt.HGLOBAL]
kernel32.GlobalSize.restype = ctypes.c_size_t
kernel32.GetCurrentThreadId.restype = wt.DWORD
kernel32.GetCurrentProcessId.restype = wt.DWORD
kernel32.GetModuleHandleW.argtypes = [wt.LPCWSTR]
kernel32.GetModuleHandleW.restype = wt.HMODULE


def _belongs_to_our_process(hwnd: int) -> bool:
    try:
        pid = wt.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        return int(pid.value) == int(kernel32.GetCurrentProcessId())
    except Exception:
        return False


_MODIFIER_KEYS = (
    (VK_CONTROL, "Ctrl"),
    (VK_MENU, "Alt"),
    (VK_SHIFT, "Shift"),
    (VK_LWIN, "Win"),
    (VK_RWIN, "Win"),
)


def _key_down(vk: int) -> bool:
    try:
        return bool(int(user32.GetAsyncKeyState(int(vk))) & 0x8000)
    except Exception:
        return False


def _held_modifier_names() -> list[str]:
    return [name for vk, name in _MODIFIER_KEYS if _key_down(vk)]


def _window_title(hwnd: int) -> str:
    try:
        length = int(user32.GetWindowTextLengthW(hwnd))
        if length <= 0:
            return ""
        buf = ctypes.create_unicode_buffer(length + 1)
        user32.GetWindowTextW(hwnd, buf, length + 1)
        return buf.value
    except Exception:
        return ""


def _window_desc(hwnd: int) -> str:
    if not hwnd:
        return "无前台窗口"
    try:
        pid = wt.DWORD(0)
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        title = _window_title(hwnd)
        return f"hwnd=0x{int(hwnd):08X} pid={int(pid.value)} title={title!r}"
    except Exception:
        return f"hwnd=0x{int(hwnd):08X}"


def _keys_released(vks) -> bool:
    return not any(_key_down(vk) for vk in vks if vk)


def _wait_keys_released(vks, timeout: float = 2.0, poll: float = 0.02) -> float:
    """等待指定按键全部松开，返回等待秒数；超时返回 -1。"""
    try:
        start = time.time()
        while time.time() - start < timeout:
            if _keys_released(vks):
                return time.time() - start
            time.sleep(poll)
        return -1.0
    except Exception:
        return -1.0


def _open_clipboard(retries: int = 15, delay: float = 0.008) -> bool:
    for _ in range(retries):
        if user32.OpenClipboard(None):
            return True
        time.sleep(delay)
    return False


def read_clipboard_text() -> str | None:
    if not _open_clipboard():
        return None
    try:
        h = user32.GetClipboardData(CF_UNICODETEXT)
        if h:
            ptr = kernel32.GlobalLock(h)
            if not ptr:
                return None
            try:
                return ctypes.wstring_at(ptr)
            finally:
                kernel32.GlobalUnlock(h)
        if user32.IsClipboardFormatAvailable(CF_TEXT):
            h = user32.GetClipboardData(CF_TEXT)
            if h:
                ptr = kernel32.GlobalLock(h)
                if not ptr:
                    return None
                try:
                    raw = ctypes.string_at(ptr)
                    return raw.decode("mbcs", "ignore")
                finally:
                    kernel32.GlobalUnlock(h)
        return None
    finally:
        user32.CloseClipboard()


def _snapshot_clipboard(limit_total: int = 12_000_000) -> list[tuple[int, bytes]] | None:
    """返回格式列表；空列表表示剪贴板本来就是空的，None 表示无法读取。"""
    items: list[tuple[int, bytes]] = []
    if not _open_clipboard():
        return None
    try:
        fmt = 0
        total = 0
        while True:
            fmt = user32.EnumClipboardFormats(fmt)
            if not fmt:
                break
            # 只保存基于内存的格式，GDI 句柄类格式不参与恢复
            if fmt not in (CF_TEXT, CF_OEMTEXT, CF_DIB, CF_UNICODETEXT, CF_HDROP, CF_DIBV5) \
                    and fmt < 0xC000:
                continue
            h = user32.GetClipboardData(fmt)
            if not h:
                continue
            size = kernel32.GlobalSize(h)
            if not size or size > 8_000_000 or total + size > limit_total:
                continue
            ptr = kernel32.GlobalLock(h)
            if not ptr:
                continue
            try:
                data = ctypes.string_at(ptr, size)
            finally:
                kernel32.GlobalUnlock(h)
            items.append((int(fmt), data))
            total += size
    except Exception:
        log.exception("快照剪贴板失败")
    finally:
        user32.CloseClipboard()
    return items


def _restore_clipboard(items: list[tuple[int, bytes]] | None) -> None:
    if items is None:
        return
    if not _open_clipboard():
        return
    try:
        user32.EmptyClipboard()
        for fmt, data in items:
            h = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
            if not h:
                continue
            ptr = kernel32.GlobalLock(h)
            if not ptr:
                kernel32.GlobalFree(h)
                continue
            try:
                ctypes.memmove(ptr, data, len(data))
            finally:
                kernel32.GlobalUnlock(h)
            if not user32.SetClipboardData(fmt, h):
                kernel32.GlobalFree(h)
    except Exception:
        log.exception("恢复剪贴板失败")
    finally:
        user32.CloseClipboard()


def _send_ctrl_c() -> bool:
    events = (INPUT * 4)()
    specs = [(VK_CONTROL, 0), (VK_C, 0), (VK_C, KEYEVENTF_KEYUP), (VK_CONTROL, KEYEVENTF_KEYUP)]
    for ev, (vk, flags) in zip(events, specs):
        ev.type = INPUT_KEYBOARD
        ev.ki.wVk = vk
        ev.ki.wScan = 0
        ev.ki.dwFlags = flags
        ev.ki.time = 0
        ev.ki.dwExtraInfo = 0
    sent = user32.SendInput(4, events, ctypes.sizeof(INPUT))
    return sent == 4


def _monitor_dpi(x: int, y: int) -> int:
    try:
        hmon = user32.MonitorFromPoint(wt.POINT(x, y), 2)
        if hmon:
            dpi_x, dpi_y = ctypes.c_uint(), ctypes.c_uint()
            if ctypes.windll.shcore.GetDpiForMonitor(hmon, 0, ctypes.byref(dpi_x), ctypes.byref(dpi_y)) == 0:
                return int(dpi_x.value) or 96
    except Exception:
        pass
    return 96


def _point_in_rect(x: int, y: int, rect) -> bool:
    try:
        l, t, r, b = rect
        return l <= x <= r and t <= y <= b
    except Exception:
        return False


class SelectionCapture:
    """
    监听鼠标：拖拽选择或双击选词后，模拟 Ctrl+C 取回选中文字。
    on_text(text, x, y)  在后台线程回调
    on_click(x, y)       任何左键按下（用于点击外部关闭弹窗）
    ignore_rect()        返回需要忽略的屏幕矩形列表 [(l,t,r,b), ...]
    """

    def __init__(self, cfg_getter, on_text, on_click=None, ignore_rects=None):
        self._cfg = cfg_getter
        self._on_text = on_text
        self._on_click = on_click
        self._ignore_rects = ignore_rects
        self.enabled = True
        self._thread: threading.Thread | None = None
        self._thread_id = 0
        self._hook = None
        self._proc_ref = None
        self._ready = threading.Event()
        self._down: tuple[int, int] | None = None
        self._down_hwnd = 0
        self._last_external_hwnd = 0
        self._down_ignored = False
        self._moved = 0.0
        self._last_down_t = 0.0
        self._last_down_pos = (0, 0)
        self._click_count = 0
        self._is_double = False
        self._busy = threading.Lock()
        self._last_text = ""
        self._last_text_time = 0.0
        self._stop = False
        self.drag_threshold_px = 6

    # ---------------------------------------------------------------- #
    def start(self) -> bool:
        if self._thread and self._thread.is_alive():
            return True
        self._stop = False
        self._thread = threading.Thread(target=self._run, name="MouseHook", daemon=True)
        self._thread.start()
        return self._ready.wait(2.0)

    def stop(self) -> None:
        self._stop = True
        try:
            if self._thread_id:
                user32.PostThreadMessageW(self._thread_id, WM_QUIT, 0, 0)
        except Exception:
            pass

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)
        if not enabled:
            self._down = None

    def capture_selection_now(self, trigger_vk: int | None = None) -> str:
        """手动读取当前前台窗口里的选中文字（模拟 Ctrl+C）。可在任意线程调用。"""
        try:
            started = time.time()
            cfg = self._cfg()
            trigger = cfg.get("trigger") or {}
            restore = bool(trigger.get("restore_clipboard", True))

            # 全局快捷键触发时，用户往往还按着 Ctrl/Alt（甚至触发键本身）。
            # 此时直接发送 Ctrl+C，目标程序实际收到的是 Ctrl+Alt+C 之类的组合键，
            # 不会执行复制。先等这些按键物理松开，再发送模拟复制。
            watch = [VK_CONTROL, VK_MENU, VK_SHIFT, VK_LWIN, VK_RWIN]
            if trigger_vk and int(trigger_vk) not in watch:
                watch.append(int(trigger_vk))
            waited = _wait_keys_released(watch, timeout=2.0)
            if waited < 0:
                log.warning("快捷键读取选区：等待按键松开超时，仍按住 %s，继续尝试",
                            "/".join(_held_modifier_names()) or "未知按键")
            elif waited >= 0.05:
                log.info("快捷键读取选区：等待按键松开 %.2fs", waited)
            if waited < 0:
                time.sleep(0.05)

            try:
                foreground = int(user32.GetForegroundWindow() or 0)
            except Exception:
                foreground = 0
            if not foreground:
                for _ in range(10):
                    time.sleep(0.02)
                    try:
                        foreground = int(user32.GetForegroundWindow() or 0)
                    except Exception:
                        foreground = 0
                    if foreground:
                        break

            if foreground and _belongs_to_our_process(foreground):
                target = int(getattr(self, "_last_external_hwnd", 0) or 0)
                log.info("快捷键读取选区：前台是本程序（%s），尝试切回 %s",
                         _window_desc(foreground), _window_desc(target))
                if target and user32.IsWindow(target) and not _belongs_to_our_process(target):
                    try:
                        user32.SetForegroundWindow(target)
                    except Exception:
                        pass
                    time.sleep(0.15)
                    try:
                        foreground = int(user32.GetForegroundWindow() or 0)
                    except Exception:
                        foreground = 0

            log.info("快捷键读取选区：目标窗口 %s", _window_desc(foreground))
            if not foreground or _belongs_to_our_process(foreground):
                log.warning("快捷键读取选区：没有可复制的外部窗口，放弃")
                return ""

            # 松开 Alt 后某些程序会进入菜单状态，稍等片刻再发送复制。
            settle = max(0, int(trigger.get("copy_delay_ms", 60))) / 1000.0
            if settle:
                time.sleep(settle)

            snapshot = _snapshot_clipboard() if restore else None
            seq0 = int(user32.GetClipboardSequenceNumber())
            if not _send_ctrl_c():
                log.warning("快捷键读取选区：SendInput 发送 Ctrl+C 失败")
                return ""
            text = None
            changed = False
            try:
                deadline = time.time() + 2.0
                while time.time() < deadline:
                    if int(user32.GetClipboardSequenceNumber()) != seq0:
                        if not changed:
                            changed = True
                            log.debug("快捷键读取选区：剪贴板已更新，开始读取")
                        time.sleep(0.03)
                        text = read_clipboard_text()
                        if text:
                            break
                    time.sleep(0.015)
            finally:
                if changed and restore and snapshot is not None:
                    time.sleep(0.02)
                    _restore_clipboard(snapshot)
            elapsed = time.time() - started
            if not text:
                log.warning("快捷键读取选区：未读到文字（%s，剪贴板%s变化，用时 %.2fs）",
                            _window_desc(foreground),
                            "已" if changed else "未",
                            elapsed)
                return ""
            normalized = self._normalize(text, int(trigger.get("max_chars", 6000)))
            log.info("快捷键读取选区：读取成功 %d 字，用时 %.2fs",
                     len(normalized), elapsed)
            return normalized
        except Exception:
            log.exception("快捷键读取选区失败")
            return ""

    # ---------------------------------------------------------------- #
    def _run(self) -> None:
        self._thread_id = int(kernel32.GetCurrentThreadId())
        self._proc_ref = HOOKPROC(self._mouse_proc)
        try:
            hmod = kernel32.GetModuleHandleW(None)
            self._hook = user32.SetWindowsHookExW(WH_MOUSE_LL, self._proc_ref, hmod, 0)
        except Exception:
            self._hook = None
        if not self._hook:
            log.error("安装鼠标钩子失败：%s", ctypes.get_last_error())
            self._ready.set()
            return
        log.info("鼠标钩子已启动")
        self._ready.set()
        msg = wt.MSG()
        while not self._stop:
            ret = user32.GetMessageW(ctypes.byref(msg), None, 0, 0)
            if ret <= 0:
                break
            user32.TranslateMessage(ctypes.byref(msg))
            user32.DispatchMessageW(ctypes.byref(msg))
        try:
            user32.UnhookWindowsHookEx(self._hook)
        except Exception:
            pass
        self._hook = None
        log.info("鼠标钩子已停止")

    def _mouse_proc(self, n_code, w_param, l_param):
        if n_code == 0:
            try:
                if w_param in (WM_LBUTTONDOWN, WM_MOUSEMOVE, WM_LBUTTONUP):
                    data = ctypes.cast(l_param, ctypes.POINTER(MSLLHOOKSTRUCT)).contents
                    x, y = int(data.pt.x), int(data.pt.y)
                    if w_param == WM_LBUTTONDOWN:
                        self._handle_down(x, y)
                    elif w_param == WM_MOUSEMOVE:
                        self._handle_move(x, y)
                    elif w_param == WM_LBUTTONUP:
                        self._handle_up(x, y)
            except Exception:
                log.exception("鼠标钩子处理异常")
        return user32.CallNextHookEx(None, n_code, w_param, l_param)

    # ---------------------------------------------------------------- #
    def _handle_down(self, x: int, y: int) -> None:
        cfg = self._cfg()
        trigger = cfg.get("trigger") or {}
        self._down = (x, y)
        self._moved = 0.0
        try:
            self._down_hwnd = int(user32.GetForegroundWindow() or 0)
        except Exception:
            self._down_hwnd = 0
        if self._down_hwnd and not _belongs_to_our_process(self._down_hwnd):
            self._last_external_hwnd = self._down_hwnd
        self._down_ignored = self._is_ignored(x, y)
        now = time.time() * 1000.0
        dbl_time = float(user32.GetDoubleClickTime())
        lx, ly = self._last_down_pos
        near = abs(x - lx) <= 6 and abs(y - ly) <= 6
        if now - self._last_down_t <= dbl_time and near:
            self._click_count += 1
        else:
            self._click_count = 1
        self._last_down_t = now
        self._last_down_pos = (x, y)
        self._is_double = self._click_count >= 2
        self.drag_threshold_px = max(3, int(trigger.get("drag_threshold", 6) *
                                           _monitor_dpi(x, y) / 96.0))
        if self._on_click:
            try:
                self._on_click(x, y)
            except Exception:
                log.exception("on_click 回调异常")

    def _handle_move(self, x: int, y: int) -> None:
        if not self._down:
            return
        dx = x - self._down[0]
        dy = y - self._down[1]
        dist = math.hypot(dx, dy)
        if dist > self._moved:
            self._moved = dist

    def _handle_up(self, x: int, y: int) -> None:
        down = self._down
        self._down = None
        if not down or not self.enabled:
            return
        if self._down_ignored or self._is_ignored(x, y):
            return
        if self._down_hwnd and _belongs_to_our_process(self._down_hwnd):
            return
        cfg = self._cfg()
        trigger = cfg.get("trigger") or {}
        dragged = self._moved >= self.drag_threshold_px
        double = self._is_double
        if dragged and not trigger.get("drag", True):
            return
        if double and not dragged and not trigger.get("double_click", True):
            return
        if not dragged and not double:
            return
        if not self._busy.acquire(blocking=False):
            return
        threading.Thread(target=self._capture, args=(x, y, self._down_hwnd),
                         name="Capture", daemon=True).start()

    def _is_ignored(self, x: int, y: int) -> bool:
        if not self._ignore_rects:
            return False
        try:
            for rect in self._ignore_rects():
                if _point_in_rect(x, y, rect):
                    return True
        except Exception:
            pass
        return False

    # ---------------------------------------------------------------- #
    def _capture(self, x: int, y: int, hwnd_at_down: int) -> None:
        try:
            cfg = self._cfg()
            trigger = cfg.get("trigger") or {}
            delay = max(0, int(trigger.get("copy_delay_ms", 60))) / 1000.0
            time.sleep(delay)
            if not self.enabled or self._stop:
                return
            if hwnd_at_down and _belongs_to_our_process(hwnd_at_down):
                log.debug("选区开始于本程序窗口，放弃本次捕获")
                return
            if self._is_ignored(x, y):
                return
            try:
                foreground = int(user32.GetForegroundWindow() or 0)
            except Exception:
                foreground = 0
            if foreground and _belongs_to_our_process(foreground):
                log.debug("前台窗口属于本程序，放弃本次捕获")
                return
            restore = bool(trigger.get("restore_clipboard", True))
            snapshot = _snapshot_clipboard() if restore else None
            seq0 = int(user32.GetClipboardSequenceNumber())
            if not _send_ctrl_c():
                log.warning("SendInput 发送 Ctrl+C 失败")
                return
            text = None
            changed = False
            try:
                deadline = time.time() + 0.8
                while time.time() < deadline:
                    if int(user32.GetClipboardSequenceNumber()) != seq0:
                        changed = True
                        time.sleep(0.03)
                        text = read_clipboard_text()
                        if text:
                            break
                    time.sleep(0.012)
            finally:
                if changed and restore and snapshot is not None:
                    time.sleep(0.02)
                    _restore_clipboard(snapshot)
                    time.sleep(0.01)
            if not text:
                return
            text = self._normalize(text, int(trigger.get("max_chars", 6000)))
            if not text:
                return
            now = time.time()
            if text == self._last_text and now - self._last_text_time < 1.5:
                return
            self._last_text = text
            self._last_text_time = now
            if self._on_text:
                self._on_text(text, x, y)
        except Exception:
            log.exception("划词捕获失败")
        finally:
            try:
                self._busy.release()
            except Exception:
                pass

    @staticmethod
    def _normalize(text: str, max_chars: int) -> str:
        text = text.replace("\x00", "").replace("\r\n", "\n").replace("\r", "\n")
        text = text.strip()
        if not text:
            return ""
        if max_chars and len(text) > max_chars:
            text = text[:max_chars].rstrip() + "…"
        return text
