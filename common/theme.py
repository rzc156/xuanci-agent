# -*- coding: utf-8 -*-
"""界面主题、DPI、字体、Markdown 渲染与窗口小工具。"""
from __future__ import annotations

import ctypes
import re
import sys
import tkinter as tk
import tkinter.font as tkfont
import webbrowser

import mathfmt
from mathview import split_inline_math
import platform_util

try:
    import x11
except ImportError:  # Windows 上没有 Linux 的 X11 后端
    x11 = None  # type: ignore[assignment]

# --------------------------------------------------------------------------- #
# 配色
# --------------------------------------------------------------------------- #
BG = "#191b21"
PANEL = "#1f2129"
PANEL_2 = "#242731"
BORDER = "#3a3f4d"
TEXT = "#e7eaf3"
MUTED = "#98a0b3"
FAINT = "#6d7488"
ACCENT = "#7c9cff"
ACCENT_DIM = "#4a5f9e"
TEAL = "#5fd0c4"
CHIP_BG = "#2a3040"
CODE_BG = "#14161c"
CODE_FG = "#d7e0f5"
INLINE_CODE_BG = "#2b303c"
INLINE_CODE_FG = "#ffd479"
QUOTE_FG = "#a8b2c8"
ERROR = "#ff8f8f"
USER_FG = "#9fb6ff"
SCROLL_BG = "#252834"
SCROLL_THUMB = "#434858"

COLORS = {
    "bg": BG, "panel": PANEL, "panel2": PANEL_2, "border": BORDER,
    "text": TEXT, "muted": MUTED, "faint": FAINT, "accent": ACCENT,
    "teal": TEAL, "chip": CHIP_BG, "codebg": CODE_BG, "error": ERROR,
}


# --------------------------------------------------------------------------- #
# DPI / 窗口
# --------------------------------------------------------------------------- #
def enable_dpi_awareness() -> None:
    if platform_util.IS_LINUX:
        return
    try:
        import ctypes.wintypes as wt  # noqa: F401
    except Exception:
        return
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2
        ctypes.windll.user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
        return
    except Exception:
        pass
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)
        return
    except Exception:
        pass
    try:
        ctypes.windll.user32.SetProcessDPIAware()
    except Exception:
        pass


if sys.platform.startswith("win"):
    import ctypes.wintypes as wt

    class RECT(ctypes.Structure):
        _fields_ = [("left", wt.LONG), ("top", wt.LONG),
                    ("right", wt.LONG), ("bottom", wt.LONG)]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", wt.DWORD), ("rcMonitor", RECT),
                    ("rcWork", RECT), ("dwFlags", wt.DWORD)]
else:
    class RECT(ctypes.Structure):
        _fields_ = [("left", ctypes.c_long), ("top", ctypes.c_long),
                    ("right", ctypes.c_long), ("bottom", ctypes.c_long)]

    class MONITORINFO(ctypes.Structure):
        _fields_ = [("cbSize", ctypes.c_ulong), ("rcMonitor", RECT),
                    ("rcWork", RECT), ("dwFlags", ctypes.c_ulong)]


def workarea_at(x: int, y: int) -> tuple[int, int, int, int]:
    """返回鼠标所在显示器的可用工作区（物理像素）。"""
    if platform_util.IS_LINUX:
        return x11.workarea_at(x, y)
    try:
        user32 = ctypes.windll.user32
        user32.MonitorFromPoint.restype = wt.HMONITOR
        hmon = user32.MonitorFromPoint(wt.POINT(x, y), 2)  # NEAREST
        if hmon:
            mi = MONITORINFO()
            mi.cbSize = ctypes.sizeof(MONITORINFO)
            if user32.GetMonitorInfoW(hmon, ctypes.byref(mi)):
                r = mi.rcWork
                return r.left, r.top, r.right, r.bottom
    except Exception:
        pass
    try:
        w = ctypes.windll.user32.GetSystemMetrics(0)
        h = ctypes.windll.user32.GetSystemMetrics(1)
        return 0, 0, w, h
    except Exception:
        return 0, 0, 1280, 720


def apply_round_corners(win: tk.Toplevel, radius: int = 2) -> None:
    """Win11 圆角（值 2 = round）。失败则忽略。"""
    if platform_util.IS_LINUX:
        return
    try:
        win.update_idletasks()
        hwnd = int(win.wm_frame(), 16)
        pref = ctypes.c_int(radius)
        ctypes.windll.dwmapi.DwmSetWindowAttribute(
            ctypes.c_void_p(hwnd), 33, ctypes.byref(pref), ctypes.sizeof(pref)
        )
    except Exception:
        pass


def show_no_activate(win: tk.Toplevel) -> None:
    """显示窗口但不抢焦点。"""
    if platform_util.IS_LINUX:
        try:
            win.deiconify()
        except Exception:
            pass
        return
    try:
        win.update_idletasks()
        hwnd = int(win.wm_frame(), 16)
        ctypes.windll.user32.ShowWindow(ctypes.c_void_p(hwnd), 4)  # SW_SHOWNOACTIVATE
    except Exception:
        try:
            win.deiconify()
        except Exception:
            pass


def resize_cursor() -> str:
    """右下角缩放光标：Windows 与 X11 的 Tk 光标名不同。"""
    return "bottom_right_corner" if platform_util.IS_LINUX else "size_nw_se"


def cursor_pos() -> tuple[int, int]:
    if platform_util.IS_LINUX:
        return x11.cursor_pos()
    try:
        pt = wt.POINT()
        ctypes.windll.user32.GetCursorPos(ctypes.byref(pt))
        return pt.x, pt.y
    except Exception:
        return 0, 0


def clamp(v: int, lo: int, hi: int) -> int:
    return lo if v < lo else hi if v > hi else v


# --------------------------------------------------------------------------- #
# 字体
# --------------------------------------------------------------------------- #
class Fonts:
    def __init__(self, root: tk.Misc):
        try:
            families = set(tkfont.families(root))
        except Exception:
            families = set()

        def pick(*names: str, fallback: str = "Segoe UI") -> str:
            for name in names:
                if name in families:
                    return name
            return fallback

        if platform_util.IS_LINUX:
            self.ui_family = pick(
                "Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC",
                "WenQuanYi Micro Hei", "WenQuanYi Zen Hei",
                "Microsoft YaHei UI", "Microsoft YaHei", "DejaVu Sans",
                fallback="DejaVu Sans")
            self.mono_family = pick(
                "Noto Sans Mono CJK SC", "Noto Sans Mono", "WenQuanYi Zen Hei Mono",
                "WenQuanYi Micro Hei Mono", "Microsoft YaHei UI", "Microsoft YaHei",
                "DejaVu Sans Mono", "Liberation Mono",
                fallback="DejaVu Sans Mono")
            self.math_family = pick(
                "DejaVu Serif", "Noto Serif CJK SC", "Liberation Serif",
                "FreeSerif", "Noto Serif",
                fallback="DejaVu Serif")
        else:
            self.ui_family = pick("Microsoft YaHei UI", "Microsoft YaHei", "PingFang SC", fallback="Microsoft YaHei UI")
            self.mono_family = pick("Cascadia Mono", "JetBrains Mono", "Consolas", fallback="Consolas")
            self.math_family = pick("Cambria Math", "STIX Two Math", "Cambria",
                                    "Times New Roman", fallback="Georgia")
        self.ui = tkfont.Font(root=root, family=self.ui_family, size=9)
        self.small = tkfont.Font(root=root, family=self.ui_family, size=8)
        self.title = tkfont.Font(root=root, family=self.ui_family, size=10, weight="bold")
        self.base = tkfont.Font(root=root, family=self.ui_family, size=10)
        self.bold = tkfont.Font(root=root, family=self.ui_family, size=10, weight="bold")
        self.h1 = tkfont.Font(root=root, family=self.ui_family, size=13, weight="bold")
        self.h2 = tkfont.Font(root=root, family=self.ui_family, size=11, weight="bold")
        self.h3 = tkfont.Font(root=root, family=self.ui_family, size=10, weight="bold")
        self.mono = tkfont.Font(root=root, family=self.mono_family, size=9)
        self.mono_small = tkfont.Font(root=root, family=self.mono_family, size=8)
        self.math = tkfont.Font(root=root, family=self.math_family, size=10)
        self.math_italic = tkfont.Font(root=root, family=self.math_family, size=10,
                                       slant="italic")
        self.math_bold = tkfont.Font(root=root, family=self.math_family, size=10,
                                     weight="bold")


# --------------------------------------------------------------------------- #
# Markdown 渲染
# --------------------------------------------------------------------------- #
_HEADING_RE = re.compile(r"^(#{1,4})\s+(.*)$")
_LIST_RE = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")
_HR_RE = re.compile(r"^\s*([-*_])(\s*\1){2,}\s*$")
_LINK_RE = re.compile(r"\[([^\]]+)\]\(([^)\s]+)\)")
_TAG_RE = re.compile(r"<[^>]+>")


def setup_markdown_tags(text: tk.Text, fonts: Fonts) -> None:
    text.tag_configure("h1", font=fonts.h1, foreground="#f2f5ff", spacing1=10, spacing3=6)
    text.tag_configure("h2", font=fonts.h2, foreground="#eef2ff", spacing1=9, spacing3=4)
    text.tag_configure("h3", font=fonts.h3, foreground="#e6ebff", spacing1=8, spacing3=3)
    text.tag_configure("bold", font=fonts.bold)
    text.tag_configure("italic", font=fonts.base, foreground="#c8d0e2")
    text.tag_configure("strike", overstrike=True, foreground=MUTED)
    text.tag_configure("code", font=fonts.mono_small, background=INLINE_CODE_BG,
                       foreground=INLINE_CODE_FG)
    text.tag_configure("codeblock", font=fonts.mono_small, background=CODE_BG,
                       foreground=CODE_FG, lmargin1=10, lmargin2=10,
                       spacing1=2, spacing3=2)
    text.tag_configure("quote", font=fonts.base, foreground=QUOTE_FG, lmargin1=14, lmargin2=14)
    text.tag_configure("quotebar", font=fonts.base, foreground=ACCENT_DIM)
    text.tag_configure("list", font=fonts.base, lmargin1=12, lmargin2=26)
    text.tag_configure("listbullet", font=fonts.base, foreground=ACCENT)
    text.tag_configure("hr", font=fonts.small, foreground="#3c4250")
    text.tag_configure("link", font=fonts.base, foreground=ACCENT, underline=True)
    text.tag_configure("math", font=fonts.math, foreground="#eef2ff")
    text.tag_configure("mathblock", font=fonts.math, foreground="#eef2ff",
                       lmargin1=8, lmargin2=8, spacing1=4, spacing3=4)
    text.tag_configure("user", font=fonts.base, foreground=USER_FG, spacing1=10)
    text.tag_configure("userlabel", font=fonts.small, foreground=FAINT, spacing1=12)
    text.tag_configure("error", font=fonts.base, foreground=ERROR, spacing1=8)
    text.tag_configure("errorlabel", font=fonts.small, foreground="#c26b6b", spacing1=10)
    text.tag_configure("settingslink", font=fonts.small, foreground=ACCENT, underline=True)
    text.tag_configure("sep", font=fonts.small, foreground="#333846", spacing1=10, spacing3=8)


class MarkdownRenderer:
    """把 Markdown 片段写入 Text；支持流式（未闭合代码块也能显示）与公式。"""

    def __init__(self, text: tk.Text, fonts: Fonts, math_renderer=None):
        self.text = text
        self.fonts = fonts
        self.math = math_renderer
        self.math_widgets = True
        self.math_enabled = True
        self._link_seq = 0

    def clear(self) -> None:
        self.text.configure(state="normal")
        self.text.delete("1.0", "end")
        self.text.configure(state="disabled")

    def render(self, md: str, append: bool = False) -> None:
        t = self.text
        at_bottom = True
        y0 = 0.0
        try:
            y0 = t.yview()[0]
            at_bottom = t.yview()[1] > 0.995
        except Exception:
            pass
        t.configure(state="normal")
        if not append:
            t.delete("1.0", "end")
        try:
            self._render_lines(md)
        finally:
            t.configure(state="disabled")
        try:
            if at_bottom:
                t.see("end")
            else:
                t.yview_moveto(y0)
        except Exception:
            pass

    def render_transcript(self, turns: list[dict], math_widgets: bool = True) -> None:
        """turns: [{'role': 'assistant'|'user'|'error', 'content': ...}]"""
        self.math_widgets = math_widgets
        t = self.text
        at_bottom = True
        y0 = 0.0
        try:
            y0 = t.yview()[0]
            at_bottom = t.yview()[1] > 0.995
        except Exception:
            pass
        t.configure(state="normal")
        t.delete("1.0", "end")
        try:
            first_assistant = True
            for turn in turns:
                role = turn.get("role")
                content = turn.get("content") or ""
                if role == "user":
                    t.insert("end", "\n你\n", ("userlabel",))
                    t.insert("end", content.strip() + "\n", ("user",))
                elif role == "error":
                    t.insert("end", "\n出错了\n", ("errorlabel",))
                    t.insert("end", content.strip() + "\n", ("error",))
                    t.insert("end", "打开设置", ("settingslink",))
                    t.insert("end", "\n")
                else:
                    if not first_assistant or (turns and turns[0].get("role") != "assistant"):
                        t.insert("end", "\n───\n", ("sep",))
                    first_assistant = False
                    self._render_lines(content)
        finally:
            t.configure(state="disabled")
        try:
            if at_bottom:
                t.see("end")
            else:
                t.yview_moveto(y0)
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    def _render_lines(self, md: str) -> None:
        t = self.text
        lines = md.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        in_code = False
        code_lang = ""
        i = 0
        n = len(lines)
        while i < n:
            line = lines[i]
            stripped = line.strip()
            if stripped.startswith("```"):
                if not in_code:
                    in_code = True
                    code_lang = stripped[3:].strip()
                    i += 1
                    continue
                in_code = False
                code_lang = ""
                t.insert("end", "\n")
                i += 1
                continue
            if in_code:
                shown = line if line.strip() else " "
                t.insert("end", shown + "\n", ("codeblock",))
                i += 1
                continue
            # 独立公式：$$...$$ 或 \[...\]
            found = self._collect_display_math(lines, i)
            if found is not None:
                latex, i = found
                self._render_math_block(latex)
                continue
            if not stripped:
                t.insert("end", "\n")
                i += 1
                continue
            m = _HEADING_RE.match(line)
            if m:
                level = min(len(m.group(1)), 3)
                self._insert_inline(m.group(2), f"h{level}")
                t.insert("end", "\n")
                i += 1
                continue
            if _HR_RE.match(line):
                t.insert("end", "─" * 34 + "\n", ("hr",))
                i += 1
                continue
            if stripped.startswith(">"):
                body = re.sub(r"^>\s?", "", stripped)
                t.insert("end", "▎ ", ("quotebar",))
                self._insert_inline(body, "quote")
                t.insert("end", "\n", ("quote",))
                i += 1
                continue
            m = _LIST_RE.match(line)
            if m:
                indent = len(m.group(1)) // 2
                marker = m.group(2)
                body = m.group(3)
                bullet = "•" if marker in "-*+" else marker
                t.insert("end", "  " * indent)
                t.insert("end", bullet + " ", ("listbullet",))
                self._insert_inline(body, "list")
                t.insert("end", "\n", ("list",))
                i += 1
                continue
            if stripped.startswith("|") and stripped.endswith("|"):
                t.insert("end", stripped + "\n", ("codeblock",))
                i += 1
                continue
            self._insert_inline(line, "")
            t.insert("end", "\n")
            i += 1

    # ------------------------------------------------------------------ #
    def _collect_display_math(self, lines: list[str], i: int):
        """识别从第 i 行开始的独立公式，返回 (latex, 下一行下标) 或 None。"""
        stripped = lines[i].strip()
        for op, cl in (("$$", "$$"), ("\\[", "\\]")):
            if not stripped.startswith(op):
                continue
            rest = stripped[len(op):]
            k = rest.find(cl)
            if k >= 0:
                body = rest[:k].strip()
                if body:
                    return body, i + 1
                return None
            buf = [rest]
            j = i + 1
            while j < len(lines) and j - i <= 30:
                row = lines[j].strip()
                k = row.find(cl)
                if k >= 0:
                    buf.append(row[:k])
                    return "\n".join(buf).strip(), j + 1
                buf.append(lines[j])
                j += 1
            return None
        return None

    def _render_math_block(self, latex: str) -> None:
        t = self.text
        if self.math_enabled and self.math is not None and self.math_widgets:
            try:
                w = 0
                try:
                    w = t.winfo_width()
                except Exception:
                    w = 0
                maxw = (w - 44) if w > 140 else 0
                canvas = self.math.canvas_for(latex, maxw)
                t.insert("end", "  ")
                t.window_create("end", window=canvas, padx=6, pady=3)
                t.insert("end", "\n")
                return
            except Exception:
                pass
        txt = mathfmt.to_unicode(latex)
        t.insert("end", "    " + txt + "\n", ("mathblock",))

    def _insert_inline(self, text: str, base_tag: str) -> None:
        if not self.math_enabled or ("$" not in text and "\\(" not in text):
            self._insert_inline_plain(text, base_tag)
            return
        for is_math, chunk in split_inline_math(text):
            if is_math:
                tags = (base_tag,) if base_tag else ()
                self.text.insert("end", mathfmt.to_unicode(chunk), tags + ("math",))
            else:
                self._insert_inline_plain(chunk, base_tag)

    def _insert_inline_plain(self, text: str, base_tag: str) -> None:
        text = _TAG_RE.sub("", text)
        text = text.replace("&amp;", "&").replace("&lt;", "<").replace("&gt;", ">")
        tags = (base_tag,) if base_tag else ()
        pos = 0
        pattern = re.compile(
            r"(`[^`]+`)|(\*\*[^*]+\*\*)|(__[^_]+__)|(\*[^*\n]+\*)|(_[^_\n]+_)|"
            r"(~~[^~]+~~)|(\[[^\]]+\]\([^)\s]+\))|(https?://[^\s)>\]]+)"
        )
        for m in pattern.finditer(text):
            if m.start() > pos:
                self.text.insert("end", text[pos:m.start()], tags)
            token = m.group(0)
            if token.startswith("`"):
                self.text.insert("end", token[1:-1], tags + ("code",))
            elif token.startswith("**") or token.startswith("__"):
                self.text.insert("end", token[2:-2], tags + ("bold",))
            elif token.startswith("~~"):
                self.text.insert("end", token[2:-2], tags + ("strike",))
            elif token.startswith("["):
                lm = _LINK_RE.match(token)
                if lm:
                    self._insert_link(lm.group(1), lm.group(2), tags)
                else:
                    self.text.insert("end", token, tags)
            elif token.startswith("http"):
                self._insert_link(token, token, tags)
            else:
                self.text.insert("end", token[1:-1], tags + ("italic",))
            pos = m.end()
        if pos < len(text):
            self.text.insert("end", text[pos:], tags)

    def _insert_link(self, label: str, url: str, tags: tuple) -> None:
        self._link_seq += 1
        tag = f"autolink{self._link_seq}"
        self.text.insert("end", label, tags + (tag,))
        self.text.tag_configure(tag, foreground=ACCENT, underline=True)
        self.text.tag_bind(tag, "<Button-1>", lambda e, u=url: self._open(u))
        self.text.tag_bind(tag, "<Enter>", lambda e: self.text.configure(cursor="hand2"))
        self.text.tag_bind(tag, "<Leave>", lambda e: self.text.configure(cursor="xterm"))

    @staticmethod
    def _open(url: str) -> None:
        try:
            webbrowser.open(url)
        except Exception:
            pass
