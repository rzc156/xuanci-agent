# -*- coding: utf-8 -*-
"""Linux 划词捕获：读取 X11 PRIMARY 选区 + 轮询鼠标点击。

不模拟 Ctrl+C，也不改动用户剪贴板。选区优先走 Tk 的 PRIMARY selection；
如果 Tk 读不到，再尝试 xclip / wl-paste。
"""
from __future__ import annotations

import logging
import math
import shutil
import subprocess
import threading
import time
from typing import Callable

import platform_util
import x11

log = logging.getLogger(__name__)

Button1Mask = 1 << 8

_main_call: Callable | None = None
_root_getter: Callable | None = None


def set_main_thread_call(fn: Callable | None) -> None:
    """由 main 注入：把读取剪贴板的操作调度到 Tk 主线程。"""
    global _main_call
    _main_call = fn


def set_root_getter(fn: Callable | None) -> None:
    global _root_getter
    _root_getter = fn


def _on_main(fn):
    if _main_call is None:
        return fn()
    return _main_call(fn)


def _tk_root():
    if _root_getter is None:
        return None
    try:
        return _root_getter()
    except Exception:
        return None


def _read_clipboard_tk() -> str:
    root = _tk_root()
    if root is None:
        raise RuntimeError("Tk 还没有准备好")
    last = None
    for type_ in ("UTF8_STRING", "STRING"):
        try:
            return root.clipboard_get(type=type_)
        except Exception as exc:
            last = exc
    try:
        return root.clipboard_get()
    except Exception:
        if last:
            log.debug("读取剪贴板失败：%s", last)
        return ""


def _read_primary_tk() -> str:
    root = _tk_root()
    if root is None:
        raise RuntimeError("Tk 还没有准备好")
    last = None
    for type_ in ("UTF8_STRING", "STRING"):
        try:
            return root.selection_get(selection="PRIMARY", type=type_)
        except Exception as exc:
            last = exc
    try:
        return root.selection_get(selection="PRIMARY")
    except Exception:
        if last:
            log.debug("读取 PRIMARY 选区失败：%s", last)
        return ""


def _tool_read(selection: str) -> str:
    """没有 Tk 时的后备方案。"""
    if selection == "primary":
        cmds = []
        if platform_util.is_wayland() and shutil.which("wl-paste"):
            cmds.append(["wl-paste", "--primary", "--no-newline"])
        if shutil.which("xclip"):
            cmds.append(["xclip", "-selection", "primary", "-o"])
        if shutil.which("xsel"):
            cmds.append(["xsel", "--primary", "--output"])
    else:
        cmds = []
        if platform_util.is_wayland() and shutil.which("wl-paste"):
            cmds.append(["wl-paste", "--no-newline"])
        if shutil.which("xclip"):
            cmds.append(["xclip", "-selection", "clipboard", "-o"])
        if shutil.which("xsel"):
            cmds.append(["xsel", "--clipboard", "--output"])
    for cmd in cmds:
        try:
            out = subprocess.run(cmd, capture_output=True, timeout=1.5)
            if out.returncode == 0:
                return out.stdout.decode("utf-8", "replace")
        except Exception:
            continue
    return ""


def _read_selection(selection: str) -> str:
    try:
        reader = _read_primary_tk if selection == "primary" else _read_clipboard_tk
        text = _on_main(reader)
        if text:
            return text
    except Exception:
        pass
    return _tool_read(selection)


def read_clipboard_text() -> str:
    return _read_selection("clipboard")


def _point_in_rect(x: int, y: int, rect) -> bool:
    try:
        l, t, r, b = rect
        return l <= x <= r and t <= y <= b
    except Exception:
        return False


class SelectionCapture:
    """轮询鼠标：拖拽选择 / 双击选词后读取 PRIMARY，回调 on_text。"""

    def __init__(self, cfg_getter, on_text, on_click=None, ignore_rects=None):
        self._cfg = cfg_getter
        self._on_text = on_text
        self._on_click = on_click
        self._ignore_rects = ignore_rects
        self.enabled = True
        self._thread: threading.Thread | None = None
        self._ready = threading.Event()
        self._stop = threading.Event()
        self._busy = threading.Lock()
        self._down: tuple[int, int] | None = None
        self._down_ignored = False
        self._moved = 0.0
        self._last_down_t = 0.0
        self._last_down_pos = (0, 0)
        self._click_count = 0
        self._is_double = False
        self.drag_threshold_px = 6
        self._last_text = ""
        self._last_text_time = 0.0

    # ---------------------------------------------------------------- #
    def start(self) -> bool:
        if not x11.available():
            log.warning("X11 不可用，无法监听鼠标选区")
            return False
        if self._thread and self._thread.is_alive():
            return True
        self._stop.clear()
        self._thread = threading.Thread(target=self._run, name="PointerWatch", daemon=True)
        self._thread.start()
        return self._ready.wait(2.0)

    def stop(self) -> None:
        self._stop.set()
        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=1.0)

    def set_enabled(self, enabled: bool) -> None:
        self.enabled = bool(enabled)
        if not enabled:
            self._down = None

    def capture_selection_now(self, trigger_vk: int | None = None) -> str:
        """读取当前 PRIMARY 选区。"""
        try:
            cfg = self._cfg()
            trigger = cfg.get("trigger") or {}
            text = _read_selection("primary")
            if not text:
                time.sleep(0.05)
                text = _read_selection("primary")
            if not text:
                log.info("快捷键读取选区：PRIMARY 为空")
                return ""
            normalized = self._normalize(text, int(trigger.get("max_chars", 6000)))
            if normalized:
                log.info("快捷键读取选区：读取成功 %d 字", len(normalized))
            return normalized
        except Exception:
            log.exception("快捷键读取选区失败")
            return ""

    # ---------------------------------------------------------------- #
    def _run(self) -> None:
        disp = x11.open_display()
        if not disp:
            self._ready.set()
            return
        self._ready.set()
        log.info("鼠标选区监听已启动")
        was_down = False
        try:
            while not self._stop.is_set():
                state = x11.query_pointer(disp)
                if state:
                    x, y, mask = state
                    down = bool(mask & Button1Mask)
                    if down and not was_down:
                        self._handle_down(x, y)
                    elif down and was_down:
                        self._handle_move(x, y)
                    elif not down and was_down:
                        self._handle_up(x, y)
                    was_down = down
                time.sleep(0.03)
        except Exception:
            log.exception("鼠标选区监听异常")
        finally:
            x11.close_display(disp)
            log.info("鼠标选区监听已停止")

    def _handle_down(self, x: int, y: int) -> None:
        cfg = self._cfg()
        trigger = cfg.get("trigger") or {}
        self._down = (x, y)
        self._moved = 0.0
        self._down_ignored = self._is_ignored(x, y)
        now = time.time()
        lx, ly = self._last_down_pos
        near = abs(x - lx) <= 6 and abs(y - ly) <= 6
        if now - self._last_down_t <= 0.45 and near:
            self._click_count += 1
        else:
            self._click_count = 1
        self._last_down_t = now
        self._last_down_pos = (x, y)
        self._is_double = self._click_count >= 2
        try:
            self.drag_threshold_px = max(3, int(trigger.get("drag_threshold", 6)))
        except Exception:
            self.drag_threshold_px = 6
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
        cfg = self._cfg()
        trigger = cfg.get("trigger") or {}
        dragged = self._moved >= self.drag_threshold_px
        double = self._is_double
        if dragged and not trigger.get("drag", False):
            return
        if double and not dragged and not trigger.get("double_click", False):
            return
        if not dragged and not double:
            return
        if not self._busy.acquire(blocking=False):
            return
        threading.Thread(target=self._capture, args=(x, y), name="Capture",
                         daemon=True).start()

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
    def _capture(self, x: int, y: int) -> None:
        try:
            cfg = self._cfg()
            trigger = cfg.get("trigger") or {}
            delay = max(0, int(trigger.get("copy_delay_ms", 60))) / 1000.0
            time.sleep(delay)
            if not self.enabled or self._stop.is_set():
                return
            if self._is_ignored(x, y):
                return
            text = _read_selection("primary")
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
