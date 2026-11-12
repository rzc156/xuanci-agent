# -*- coding: utf-8 -*-
"""把「选中文字 + 解释」排版成一张 PNG 图片卡片。

纯标准库：GDI 绘制 + 自写 PNG 编码，不依赖 Pillow，也不需要截图。
同时提供复制到剪贴板（CF_DIB）的能力。
"""
from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import datetime as _dt
import os
import re
import struct
import zlib
from pathlib import Path

import mathfmt

# --------------------------------------------------------------------------- #
# GDI 声明
# --------------------------------------------------------------------------- #
gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)
user32 = ctypes.WinDLL("user32", use_last_error=True)
kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)

c_void_p = ctypes.c_void_p


class _SIZE(ctypes.Structure):
    _fields_ = [("cx", wt.LONG), ("cy", wt.LONG)]


class _RECT(ctypes.Structure):
    _fields_ = [("left", wt.LONG), ("top", wt.LONG), ("right", wt.LONG), ("bottom", wt.LONG)]


class _BITMAPINFOHEADER(ctypes.Structure):
    _fields_ = [
        ("biSize", wt.DWORD), ("biWidth", wt.LONG), ("biHeight", wt.LONG),
        ("biPlanes", wt.WORD), ("biBitCount", wt.WORD), ("biCompression", wt.DWORD),
        ("biSizeImage", wt.DWORD), ("biXPelsPerMeter", wt.LONG),
        ("biYPelsPerMeter", wt.LONG), ("biClrUsed", wt.DWORD),
        ("biClrImportant", wt.DWORD),
    ]


class _BITMAPINFO(ctypes.Structure):
    _fields_ = [("bmiHeader", _BITMAPINFOHEADER), ("bmiColors", wt.DWORD * 3)]


class _TEXTMETRICW(ctypes.Structure):
    _fields_ = [
        ("tmHeight", wt.LONG), ("tmAscent", wt.LONG), ("tmDescent", wt.LONG),
        ("tmInternalLeading", wt.LONG), ("tmExternalLeading", wt.LONG),
        ("tmAveCharWidth", wt.LONG), ("tmMaxCharWidth", wt.LONG),
        ("tmWeight", wt.LONG), ("tmOverhang", wt.LONG),
        ("tmDigitizedAspectX", wt.LONG), ("tmDigitizedAspectY", wt.LONG),
        ("tmFirstChar", wt.WCHAR), ("tmLastChar", wt.WCHAR),
        ("tmDefaultChar", wt.WCHAR), ("tmBreakChar", wt.WCHAR),
        ("tmItalic", wt.BYTE), ("tmUnderlined", wt.BYTE),
        ("tmStruckOut", wt.BYTE), ("tmPitchAndFamily", wt.BYTE),
        ("tmCharSet", wt.BYTE),
    ]


gdi32.CreateCompatibleDC.argtypes = [c_void_p]
gdi32.CreateCompatibleDC.restype = c_void_p
gdi32.CreateDIBSection.argtypes = [c_void_p, ctypes.POINTER(_BITMAPINFO), wt.UINT,
                                   ctypes.POINTER(c_void_p), c_void_p, wt.DWORD]
gdi32.CreateDIBSection.restype = c_void_p
gdi32.SelectObject.argtypes = [c_void_p, c_void_p]
gdi32.SelectObject.restype = c_void_p
gdi32.DeleteObject.argtypes = [c_void_p]
gdi32.DeleteObject.restype = wt.BOOL
gdi32.DeleteDC.argtypes = [c_void_p]
gdi32.DeleteDC.restype = wt.BOOL
gdi32.CreateFontW.argtypes = [wt.INT, wt.INT, wt.INT, wt.INT, wt.INT, wt.DWORD, wt.DWORD,
                              wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD, wt.DWORD,
                              wt.LPCWSTR]
gdi32.CreateFontW.restype = c_void_p
gdi32.GetTextExtentPoint32W.argtypes = [c_void_p, wt.LPCWSTR, wt.INT,
                                        ctypes.POINTER(_SIZE)]
gdi32.GetTextExtentPoint32W.restype = wt.BOOL
gdi32.GetTextMetricsW.argtypes = [c_void_p, ctypes.POINTER(_TEXTMETRICW)]
gdi32.GetTextMetricsW.restype = wt.BOOL
gdi32.SetTextColor.argtypes = [c_void_p, wt.DWORD]
gdi32.SetBkMode.argtypes = [c_void_p, wt.INT]
gdi32.TextOutW.argtypes = [c_void_p, wt.INT, wt.INT, wt.LPCWSTR, wt.INT]
gdi32.TextOutW.restype = wt.BOOL
gdi32.CreateSolidBrush.argtypes = [wt.DWORD]
gdi32.CreateSolidBrush.restype = c_void_p
gdi32.CreatePen.argtypes = [wt.INT, wt.INT, wt.DWORD]
gdi32.CreatePen.restype = c_void_p
gdi32.MoveToEx.argtypes = [c_void_p, wt.INT, wt.INT, c_void_p]
gdi32.MoveToEx.restype = wt.BOOL
gdi32.LineTo.argtypes = [c_void_p, wt.INT, wt.INT]
gdi32.LineTo.restype = wt.BOOL
gdi32.Polyline.argtypes = [c_void_p, ctypes.POINTER(wt.POINT), wt.INT]
gdi32.Polyline.restype = wt.BOOL
gdi32.RoundRect.argtypes = [c_void_p, wt.INT, wt.INT, wt.INT, wt.INT, wt.INT, wt.INT]
gdi32.RoundRect.restype = wt.BOOL
gdi32.GetStockObject.argtypes = [wt.INT]
gdi32.GetStockObject.restype = c_void_p
user32.FillRect.argtypes = [c_void_p, ctypes.POINTER(_RECT), c_void_p]
user32.FillRect.restype = wt.INT
user32.OpenClipboard.argtypes = [c_void_p]
user32.OpenClipboard.restype = wt.BOOL
user32.EmptyClipboard.restype = wt.BOOL
user32.CloseClipboard.restype = wt.BOOL
user32.SetClipboardData.argtypes = [wt.UINT, c_void_p]
user32.SetClipboardData.restype = c_void_p
kernel32.GlobalAlloc.argtypes = [wt.UINT, ctypes.c_size_t]
kernel32.GlobalAlloc.restype = c_void_p
kernel32.GlobalLock.argtypes = [c_void_p]
kernel32.GlobalLock.restype = c_void_p
kernel32.GlobalUnlock.argtypes = [c_void_p]
kernel32.GlobalUnlock.restype = wt.BOOL
kernel32.GlobalFree.argtypes = [c_void_p]
kernel32.GlobalFree.restype = c_void_p

SANS = "Microsoft YaHei UI"
MONO = "Cascadia Mono"
MATH = "Cambria Math"

DEFAULT_PITCH = 0
FF_DONTCARE = 0
DEFAULT_CHARSET = 1
OUT_TT_PRECIS = 5
CLIP_DEFAULT_PRECIS = 2
ANTIALIASED_QUALITY = 4
TRANSPARENT = 1
NULL_PEN = 8
CF_DIB = 8
GMEM_MOVEABLE = 0x0042

# 浅色卡片配色
C_BG = "#fbfcfe"
C_INK = "#1b2030"
C_BODY = "#2a3040"
C_MUTED = "#6b7488"
C_FAINT = "#939bad"
C_LINE = "#e3e7f0"
C_ACCENT = "#5b73e8"
C_ACCENT_2 = "#8b6cf0"
C_SOFT = "#f1f4fb"
C_CODE_BG = "#f2f4f9"
C_CODE_FG = "#8a3ffc"
C_QUOTE_BG = "#f2f5fc"
C_USER_BG = "#eef3ff"
C_ERR_BG = "#fff1f1"
C_ERR = "#c2414b"


def _rgb(color: str) -> int:
    color = color.lstrip("#")
    r = int(color[0:2], 16)
    g = int(color[2:4], 16)
    b = int(color[4:6], 16)
    return r | (g << 8) | (b << 16)


# --------------------------------------------------------------------------- #
# 字体 / 绘制
# --------------------------------------------------------------------------- #
class _Gdi:
    def __init__(self):
        self.dc = gdi32.CreateCompatibleDC(None)
        self._fonts: dict[tuple, c_void_p] = {}
        self._metrics: dict[tuple, tuple[int, int]] = {}
        self._measures: dict[tuple, float] = {}

    def font(self, size: int, bold=False, italic=False, mono=False, math=False) -> c_void_p:
        key = (int(round(size)), bool(bold), bool(italic), bool(mono), bool(math))
        handle = self._fonts.get(key)
        if handle is None:
            family = MONO if mono else (MATH if math else SANS)
            handle = gdi32.CreateFontW(
                -key[0], 0, 0, 0, 700 if bold else 400,
                1 if italic else 0, 0, 0, DEFAULT_CHARSET,
                OUT_TT_PRECIS, CLIP_DEFAULT_PRECIS, ANTIALIASED_QUALITY,
                DEFAULT_PITCH | FF_DONTCARE, family,
            )
            if not handle:
                handle = gdi32.CreateFontW(
                    -key[0], 0, 0, 0, 400, 0, 0, 0, DEFAULT_CHARSET,
                    OUT_TT_PRECIS, CLIP_DEFAULT_PRECIS, ANTIALIASED_QUALITY,
                    DEFAULT_PITCH | FF_DONTCARE, "Arial",
                )
            self._fonts[key] = handle
        return handle

    def select(self, handle: c_void_p) -> None:
        gdi32.SelectObject(self.dc, handle)

    def metrics(self, size: int, bold=False, italic=False, mono=False,
                math=False) -> tuple[int, int]:
        key = (int(round(size)), bool(bold), bool(italic), bool(mono), bool(math))
        cached = self._metrics.get(key)
        if cached is not None:
            return cached
        self.select(self.font(*key))
        tm = _TEXTMETRICW()
        if gdi32.GetTextMetricsW(self.dc, ctypes.byref(tm)):
            result = (max(1, int(tm.tmAscent)), max(1, int(tm.tmDescent)))
        else:
            result = (int(size * 0.78), int(size * 0.22))
        self._metrics[key] = result
        return result

    def measure(self, text: str, size: int, bold=False, italic=False, mono=False,
                math=False) -> float:
        if not text:
            return 0.0
        key = (text, int(round(size)), bool(bold), bool(italic), bool(mono), bool(math))
        cached = self._measures.get(key)
        if cached is not None:
            return cached
        self.select(self.font(key[1], key[2], key[3], key[4], key[5]))
        sz = _SIZE()
        if gdi32.GetTextExtentPoint32W(self.dc, text, len(text), ctypes.byref(sz)):
            w = float(sz.cx)
        else:
            w = len(text) * size * 0.55
        if len(self._measures) > 12000:
            self._measures.clear()
        self._measures[key] = w
        return w

    def close(self) -> None:
        for handle in self._fonts.values():
            try:
                gdi32.DeleteObject(handle)
            except Exception:
                pass
        self._fonts.clear()
        try:
            gdi32.DeleteDC(self.dc)
        except Exception:
            pass


class _Target:
    """真正绘制到 DIB 上。"""

    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.memdc = gdi32.CreateCompatibleDC(None)
        bmi = _BITMAPINFO()
        bmi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
        bmi.bmiHeader.biWidth = w
        bmi.bmiHeader.biHeight = -h
        bmi.bmiHeader.biPlanes = 1
        bmi.bmiHeader.biBitCount = 32
        bmi.bmiHeader.biCompression = 0
        bmi.bmiHeader.biSizeImage = w * h * 4
        self.bits = c_void_p()
        self.hbmp = gdi32.CreateDIBSection(self.memdc, ctypes.byref(bmi), 0,
                                           ctypes.byref(self.bits), None, 0)
        gdi32.SelectObject(self.memdc, self.hbmp)
        gdi32.SetBkMode(self.memdc, TRANSPARENT)
        # 底色：直接 GDI 填充，速度快
        self.rect(0, 0, w, h, C_BG)

    # -- 基础图元 ------------------------------------------------------ #
    def rect(self, x: float, y: float, w: float, h: float, color: str) -> None:
        brush = gdi32.CreateSolidBrush(_rgb(color))
        r = _RECT(int(x), int(y), int(x + w), int(y + h))
        user32.FillRect(self.memdc, ctypes.byref(r), brush)
        gdi32.DeleteObject(brush)

    def rrect(self, x: float, y: float, w: float, h: float, r: float, color: str,
              border: str | None = None, bw: int = 1) -> None:
        brush = gdi32.CreateSolidBrush(_rgb(color))
        pen = gdi32.CreatePen(0, max(1, bw), _rgb(border)) if border else \
            gdi32.GetStockObject(NULL_PEN)
        old_b = gdi32.SelectObject(self.memdc, brush)
        old_p = gdi32.SelectObject(self.memdc, pen)
        rad = int(max(0, r) * 2)
        gdi32.RoundRect(self.memdc, int(x), int(y), int(x + w), int(y + h), rad, rad)
        gdi32.SelectObject(self.memdc, old_b)
        gdi32.SelectObject(self.memdc, old_p)
        gdi32.DeleteObject(brush)
        if border:
            gdi32.DeleteObject(pen)

    def line(self, x1: float, y1: float, x2: float, y2: float, color: str,
             width: int = 1) -> None:
        pen = gdi32.CreatePen(0, max(1, int(width)), _rgb(color))
        old = gdi32.SelectObject(self.memdc, pen)
        gdi32.MoveToEx(self.memdc, int(x1), int(y1), None)
        gdi32.LineTo(self.memdc, int(x2), int(y2))
        gdi32.SelectObject(self.memdc, old)
        gdi32.DeleteObject(pen)

    def polyline(self, pts: list[tuple[float, float]], color: str, width: int = 1) -> None:
        if len(pts) < 2:
            return
        arr = (wt.POINT * len(pts))(*[(int(x), int(y)) for (x, y) in pts])
        pen = gdi32.CreatePen(0, max(1, int(width)), _rgb(color))
        old = gdi32.SelectObject(self.memdc, pen)
        gdi32.Polyline(self.memdc, arr, len(pts))
        gdi32.SelectObject(self.memdc, old)
        gdi32.DeleteObject(pen)

    def text(self, x: float, baseline: float, text: str, color: str, size: int,
             bold=False, italic=False, mono=False, math=False) -> None:
        if not text:
            return
        gdi = self.gdi_ref
        gdi.select(gdi.font(size, bold, italic, mono, math))
        asc, _desc = gdi.metrics(size, bold, italic, mono, math)
        gdi32.SetTextColor(self.memdc, _rgb(color))
        gdi32.TextOutW(self.memdc, int(x), int(baseline - asc), text, len(text))

    gdi_ref: _Gdi

    # -- 读取像素 ------------------------------------------------------ #
    def downsample(self, factor: int = 2) -> bytes:
        w, h = self.w // factor, self.h // factor
        src = ctypes.string_at(self.bits, self.w * self.h * 4)
        out = bytearray(w * h * 3)
        stride = self.w * 4
        n = factor * factor
        pos = 0
        if factor == 2:
            for oy in range(h):
                row = oy * 2 * stride
                for ox in range(w):
                    i = row + ox * 8
                    r = (src[i + 2] + src[i + 6] + src[i + stride + 2] + src[i + stride + 6]) >> 2
                    g = (src[i + 1] + src[i + 5] + src[i + stride + 1] + src[i + stride + 5]) >> 2
                    b = (src[i] + src[i + 4] + src[i + stride] + src[i + stride + 4]) >> 2
                    out[pos] = r
                    out[pos + 1] = g
                    out[pos + 2] = b
                    pos += 3
        else:
            for oy in range(h):
                for ox in range(w):
                    rr = gg = bb = 0
                    for sy in range(factor):
                        base = ((oy * factor + sy) * self.w + ox * factor) * 4
                        for sx in range(factor):
                            i = base + sx * 4
                            bb += src[i]
                            gg += src[i + 1]
                            rr += src[i + 2]
                    out[pos] = rr // n
                    out[pos + 1] = gg // n
                    out[pos + 2] = bb // n
                    pos += 3
        return bytes(out)

    def close(self) -> None:
        try:
            gdi32.DeleteObject(self.hbmp)
        except Exception:
            pass
        try:
            gdi32.DeleteDC(self.memdc)
        except Exception:
            pass


# --------------------------------------------------------------------------- #
# 行内 Markdown
# --------------------------------------------------------------------------- #
def _parse_inline(text: str) -> list[dict]:
    """把一行 Markdown 拆成带样式的片段。"""
    segs: list[dict] = []
    i, n = 0, len(text)
    buf: list[str] = []

    def flush():
        if buf:
            segs.append({"t": "".join(buf), "bold": False, "italic": False,
                         "code": False, "math": False})
            buf.clear()

    while i < n:
        ch = text[i]
        if text.startswith("**", i):
            j = text.find("**", i + 2)
            if j > i + 2:
                flush()
                segs.append({"t": text[i + 2:j], "bold": True, "italic": False,
                             "code": False, "math": False})
                i = j + 2
                continue
        if ch == "`":
            j = text.find("`", i + 1)
            if j > i + 1:
                flush()
                segs.append({"t": text[i + 1:j], "bold": False, "italic": False,
                             "code": True, "math": False})
                i = j + 1
                continue
        if ch == "$" and not text.startswith("$$", i):
            j = text.find("$", i + 1)
            if j > i + 1:
                flush()
                segs.append({"t": mathfmt.to_unicode(text[i + 1:j]), "bold": False,
                             "italic": True, "code": False, "math": True})
                i = j + 1
                continue
        if text.startswith("\\(", i):
            j = text.find("\\)", i + 2)
            if j > 0:
                flush()
                segs.append({"t": mathfmt.to_unicode(text[i + 2:j]), "bold": False,
                             "italic": True, "code": False, "math": True})
                i = j + 2
                continue
        if ch == "[":
            m = re.match(r"\[([^\]]+)\]\([^)]*\)", text[i:])
            if m:
                flush()
                segs.append({"t": m.group(1), "bold": False, "italic": False,
                             "code": False, "math": False})
                i += m.end()
                continue
        if ch == "*" and not text.startswith("**", i):
            j = text.find("*", i + 1)
            if j > i + 1:
                flush()
                segs.append({"t": text[i + 1:j], "bold": False, "italic": True,
                             "code": False, "math": False})
                i = j + 1
                continue
        if ch in "~_":
            i += 1
            continue
        buf.append(ch)
        i += 1
    flush()
    return segs or [{"t": "", "bold": False, "italic": False, "code": False, "math": False}]


_WORD_RE = re.compile(r"[A-Za-z0-9]+(?:['\u2019._:/%#@+\-][A-Za-z0-9]+)*|\s+|.", re.S)


def _segments_text(segs: list[dict]) -> str:
    return "".join(s["t"] for s in segs)


# --------------------------------------------------------------------------- #
# 排版器
# --------------------------------------------------------------------------- #
class _Layout:
    def __init__(self, gdi: _Gdi, width_logical: int, model_label: str = ""):
        self.g = gdi
        self.SS = 2
        self.W = int(width_logical) * self.SS
        self.PAD = self.u(40)
        self.CW = self.W - self.PAD * 2
        self.ops: list[tuple] = []
        self.y = 0
        self.model_label = model_label or ""
        self._measure_cache: dict[tuple, float] = {}

    # -- 单位 ---------------------------------------------------------- #
    def u(self, value: float) -> int:
        return int(round(value * self.SS))

    def op_text(self, x, baseline, text, color, size, bold=False, italic=False,
                mono=False, math=False):
        self.ops.append(("text", x, baseline, text, color, size, bold, italic, mono, math))

    def op_rect(self, x, y, w, h, color):
        self.ops.append(("rect", x, y, w, h, color))

    def op_rrect(self, x, y, w, h, r, color, border=None):
        self.ops.append(("rrect", x, y, w, h, r, color, border))

    def op_line(self, x1, y1, x2, y2, color, width=1):
        self.ops.append(("line", x1, y1, x2, y2, color, width))

    def op_poly(self, pts, color, width=1):
        self.ops.append(("poly", pts, color, width))

    # -- 测量 ---------------------------------------------------------- #
    def style_measure(self, text: str, size: int, bold=False, italic=False,
                      mono=False, math=False) -> float:
        key = (text, size, bold, italic, mono, math)
        cached = self._measure_cache.get(key)
        if cached is not None:
            return cached
        w = self.g.measure(text, size, bold, italic, mono, math)
        if len(self._measure_cache) > 12000:
            self._measure_cache.clear()
        self._measure_cache[key] = w
        return w

    # -- 行内 tokens --------------------------------------------------- #
    def _tokens(self, segs: list[dict], size: int) -> list[dict]:
        tokens: list[dict] = []
        for seg in segs:
            text = seg["t"]
            if not text:
                continue
            flags = dict(bold=seg.get("bold", False), italic=seg.get("italic", False),
                         mono=seg.get("code", False), math=seg.get("math", False))
            tsize = size
            if seg.get("code"):
                tsize = int(size * 0.92)
            if seg.get("math"):
                tsize = int(size * 1.02)
            if seg.get("code") or seg.get("math"):
                pieces = [text]
            else:
                pieces = _WORD_RE.findall(text)
            for piece in pieces:
                if not piece:
                    continue
                is_space = piece.isspace()
                width = self.style_measure(piece, tsize, **flags)
                tokens.append({"t": piece, "w": width, "space": is_space,
                               "size": tsize, **flags})
        return tokens

    def _wrap(self, tokens: list[dict], maxw: float, base_size: int) -> list[list[dict]]:
        lines: list[list[dict]] = []
        cur: list[dict] = []
        cur_w = 0.0
        for tok in tokens:
            if tok["space"]:
                if cur:
                    cur.append(tok)
                    cur_w += tok["w"]
                continue
            if cur and cur_w + tok["w"] > maxw:
                while cur and cur[-1]["space"]:
                    cur_w -= cur.pop()["w"]
                lines.append(cur)
                cur, cur_w = [], 0.0
            if tok["w"] > maxw:
                for ch in tok["t"]:
                    cw = self.style_measure(ch, tok["size"], tok["bold"], tok["italic"],
                                            tok["mono"], tok["math"])
                    if cur and cur_w + cw > maxw:
                        while cur and cur[-1]["space"]:
                            cur_w -= cur.pop()["w"]
                        lines.append(cur)
                        cur, cur_w = [], 0.0
                    piece = dict(tok)
                    piece["t"] = ch
                    piece["w"] = cw
                    piece["space"] = ch.isspace()
                    if piece["space"] and not cur:
                        continue
                    cur.append(piece)
                    cur_w += cw
                continue
            cur.append(tok)
            cur_w += tok["w"]
        while cur and cur[-1]["space"]:
            cur.pop()
        if cur or not lines:
            lines.append(cur)
        return lines

    def _line_metrics(self, line: list[dict], base_size: int) -> tuple[float, float]:
        asc = 0.0
        desc = 0.0
        for tok in line:
            a, d = self.g.metrics(tok["size"], tok["bold"], tok["italic"],
                                  tok["mono"], tok["math"])
            asc = max(asc, a)
            desc = max(desc, d)
        if asc <= 0:
            a, d = self.g.metrics(base_size)
            asc, desc = float(a), float(d)
        return asc, desc

    # -- 段落 / 列表 / 引用 -------------------------------------------- #
    def para(self, segs: list[dict], x: float, y: float, maxw: float, size: int,
             color: str, line_extra: float = 0.20) -> float:
        tokens = self._tokens(segs, size)
        if not tokens:
            return y + size * 1.4
        lines = self._wrap(tokens, maxw, size)
        prev = self._line_color
        self._line_color = color
        try:
            for line in lines:
                asc, desc = self._line_metrics(line, size)
                baseline = y + asc
                self._draw_line(line, x, baseline)
                y += asc + desc + size * line_extra
        finally:
            self._line_color = prev
        return y

    _line_color: str = C_BODY

    def _draw_line(self, line: list[dict], x: float, baseline: float) -> None:
        i = 0
        n = len(line)
        while i < n:
            tok = line[i]
            if tok["space"]:
                x += tok["w"]
                i += 1
                continue
            j = i
            width = 0.0
            while j < n and not line[j]["space"] and \
                    line[j]["size"] == tok["size"] and \
                    line[j]["bold"] == tok["bold"] and \
                    line[j]["italic"] == tok["italic"] and \
                    line[j]["mono"] == tok["mono"] and \
                    line[j]["math"] == tok["math"]:
                width += line[j]["w"]
                j += 1
            text = "".join(line[k]["t"] for k in range(i, j))
            if tok["mono"]:
                asc, desc = self.g.metrics(tok["size"], tok["bold"], tok["italic"], True, False)
                top = baseline - asc - self.u(2)
                self.op_rrect(x - self.u(2), top, width + self.u(6),
                              asc + desc + self.u(4), self.u(3), C_CODE_BG)
                self.op_text(x, baseline, text, C_CODE_FG, tok["size"],
                             tok["bold"], tok["italic"], True, False)
            else:
                color = self._line_color
                if tok["math"] and color == C_BODY:
                    color = C_INK
                self.op_text(x, baseline, text, color, tok["size"], tok["bold"],
                             tok["italic"], False, tok["math"])
            x += width
            i = j

    def list_item(self, segs: list[dict], x: float, y: float, maxw: float, size: int,
                  marker: str, indent: float, color: str = C_BODY) -> float:
        mx = x + indent * self.u(22)
        self.op_text(mx, y + self.g.metrics(size)[0], marker, C_ACCENT, size, bold=True)
        return self.para(segs, mx + self.u(22), y, maxw - indent * self.u(22) - self.u(22),
                         size, color)

    def quote(self, segs: list[dict], x: float, y: float, maxw: float, size: int) -> float:
        pad = self.u(14)
        inner = maxw - pad * 2 - self.u(6)
        tokens = self._tokens(segs, size)
        lines = self._wrap(tokens, inner, size) if tokens else []
        heights = []
        total = 0.0
        for line in lines:
            asc, desc = self._line_metrics(line, size)
            h = asc + desc + size * 0.18
            heights.append((h, asc))
            total += h
        if not lines:
            total = size * 1.5
        box_h = total + pad * 2
        self.op_rrect(x, y, maxw, box_h, self.u(10), C_QUOTE_BG)
        self.op_rect(x, y + self.u(8), self.u(3), box_h - self.u(16), C_ACCENT)
        by = y + pad
        for line, (h, asc) in zip(lines, heights):
            self._draw_line(line, x + pad + self.u(6), by + asc)
            by += h
        return y + box_h

    # -- 卡片骨架 ------------------------------------------------------ #
    def header(self, created: _dt.datetime) -> None:
        # 顶部渐变条
        h = self.u(7)
        for i in range(h):
            t = i / max(1, h - 1)
            a = _mix(C_ACCENT, C_ACCENT_2, t)
            self.op_rect(0, i, self.W, 1, a)
        y = self.u(30)
        self.op_rrect(self.PAD, y + self.u(2), self.u(12), self.u(12), self.u(3), C_ACCENT)
        self.op_text(self.PAD + self.u(21), y + self.u(18), "划词助手", C_INK,
                     self.u(20), bold=True)
        right = self.model_label.strip()
        stamp = created.strftime("%Y-%m-%d %H:%M")
        if right:
            right = f"{right} · {stamp}"
        else:
            right = stamp
        size = self.u(12)
        rw = self.style_measure(right, size)
        self.op_text(self.W - self.PAD - rw, y + self.u(16), right, C_FAINT, size)
        y += self.u(38)
        self.op_line(self.PAD, y, self.W - self.PAD, y, C_LINE, max(1, self.u(1)))
        self.y = y + self.u(22)

    def selection_block(self, selection: str) -> None:
        text = (selection or "").strip()
        if not text:
            return
        if len(text) > 1200:
            text = text[:1200] + "…"
        pad = self.u(18)
        label_size = self.u(12)
        body_size = self.u(18.5)
        inner = self.CW - pad * 2 - self.u(6)
        segs = _parse_inline(text)
        tokens = self._tokens(segs, body_size)
        lines = self._wrap(tokens, inner, body_size)
        heights = []
        total = 0.0
        for line in lines:
            asc, desc = self._line_metrics(line, body_size)
            hh = asc + desc + body_size * 0.22
            heights.append((hh, asc))
            total += hh
        la, ld = self.g.metrics(label_size, bold=True)
        label_h = la + ld + self.u(8)
        box_h = pad * 2 + label_h + total
        self.op_rrect(self.PAD, self.y, self.CW, box_h, self.u(12), C_QUOTE_BG)
        self.op_rect(self.PAD, self.y + self.u(10), self.u(4), box_h - self.u(20), C_ACCENT)
        self.op_text(self.PAD + pad, self.y + pad + la, "选中内容", C_ACCENT,
                     label_size, bold=True)
        by = self.y + pad + label_h
        prev = self._line_color
        self._line_color = "#3b4358"
        try:
            for line, (hh, asc) in zip(lines, heights):
                self._draw_line(line, self.PAD + pad + self.u(6), by + asc)
                by += hh
        finally:
            self._line_color = prev
        self.y += box_h + self.u(24)

    def answer_label(self) -> None:
        size = self.u(12)
        asc, _ = self.g.metrics(size, bold=True)
        self.op_text(self.PAD, self.y + asc, "解释", C_ACCENT_2, size, bold=True)
        line_y = self.y + asc // 2 + self.u(2)
        self.op_line(self.PAD + self.u(46), line_y, self.W - self.PAD, line_y, C_LINE)
        self.y += asc + self.u(16)

    def footer(self, created: _dt.datetime) -> None:
        self.y += self.u(12)
        self.op_line(self.PAD, self.y, self.W - self.PAD, self.y, C_LINE)
        self.y += self.u(14)
        size = self.u(11.5)
        asc, _ = self.g.metrics(size)
        left = "由划词助手生成 · 可以继续追问"
        right = created.strftime("%Y-%m-%d %H:%M")
        self.op_text(self.PAD, self.y + asc, left, C_FAINT, size)
        rw = self.style_measure(right, size)
        self.op_text(self.W - self.PAD - rw, self.y + asc, right, C_FAINT, size)
        self.y += asc + self.u(10)

    # -- 各种块 -------------------------------------------------------- #
    def heading(self, segs: list[dict], level: int) -> None:
        size = {1: self.u(26), 2: self.u(22), 3: self.u(20)}.get(level, self.u(20))
        self.y += self.u(8)
        self.y = self.para(segs, self.PAD, self.y, self.CW, size, C_INK, 0.12)
        self.y += self.u(8)

    def hr(self) -> None:
        self.y += self.u(8)
        self.op_line(self.PAD, self.y, self.W - self.PAD, self.y, C_LINE,
                     max(1, self.u(1)))
        self.y += self.u(14)

    def code_block(self, lang: str, lines: list[str]) -> None:
        pad = self.u(14)
        size = self.u(15)
        asc, desc = self.g.metrics(size, mono=True)
        lh = asc + desc + self.u(4)
        inner = self.CW - pad * 2
        wrapped: list[str] = []
        for raw in lines:
            text = raw.expandtabs(4)
            if not text:
                wrapped.append("")
                continue
            cur = ""
            for ch in text:
                if cur and self.g.measure(cur + ch, size, mono=True) > inner:
                    wrapped.append(cur)
                    cur = " " * 4 + ch if raw[:1].isspace() else ch
                else:
                    cur += ch
            if cur:
                wrapped.append(cur)
        if not wrapped:
            wrapped = [""]
        lab_size = self.u(11.5)
        lab_h = (self.g.metrics(lab_size)[0] + self.g.metrics(lab_size)[1] + self.u(6)) \
            if lang else 0
        box_h = pad * 2 + lab_h + lh * len(wrapped)
        self.op_rrect(self.PAD, self.y, self.CW, box_h, self.u(10), C_CODE_BG,
                      border="#e7eaf2")
        by = self.y + pad
        if lang:
            self.op_text(self.PAD + pad, by + self.g.metrics(lab_size)[0],
                         lang.upper(), C_FAINT, lab_size, bold=True)
            by += lab_h
        for text in wrapped:
            self.op_text(self.PAD + pad, by + asc, text, "#38415a", size, mono=True)
            by += lh
        self.y += box_h + self.u(12)

    def display_math(self, latex: str) -> None:
        size = self.u(20)

        def measure(text: str, style: str, px: float):
            sz = max(6, int(round(px)))
            bold = style == "mb"
            italic = style == "mi"
            mono = style == "mc"
            w = self.g.measure(text, sz, bold=bold, italic=italic, mono=mono, math=True)
            a, d = self.g.metrics(sz, bold=bold, italic=italic, mono=mono, math=True)
            return (w, float(a), float(d))

        try:
            box, _err = mathfmt.layout(latex, float(size), measure)
        except Exception:
            box = None
        if box is None or box.w <= 0:
            self.y += self.u(4)
            return
        maxw = self.CW - self.u(24)
        if box.w > maxw > 0:
            factor = max(0.55, maxw / box.w)
            size = max(7, int(round(size * factor)))
            try:
                box, _err = mathfmt.layout(latex, float(size), measure)
            except Exception:
                pass
        pad_y = self.u(12)
        ox = self.PAD + max(0.0, (self.CW - box.w) / 2)
        baseline = self.y + pad_y + box.asc
        for prim in box.prims:
            kind = prim[0]
            if kind == "text":
                _, px, py, text, style, psize = prim
                self.op_text(ox + px, baseline + py, text, C_INK, max(6, int(round(psize))),
                             bold=(style == "mb"), italic=(style == "mi"),
                             mono=(style == "mc"), math=True)
            elif kind == "line":
                _, x1, y1, x2, y2, width = prim
                self.op_line(ox + x1, baseline + y1, ox + x2, baseline + y2,
                             C_INK, max(1, int(round(width))))
            elif kind == "rect":
                _, x, y, w, h = prim
                self.op_rect(ox + x, baseline + y, w, max(1.0, h), C_INK)
            elif kind == "poly":
                _, pts, width = prim
                self.op_poly([(ox + x, baseline + y) for (x, y) in pts], C_INK,
                             max(1, int(round(width))))
        self.y += pad_y * 2 + box.asc + box.desc + self.u(8)

    def user_turn(self, content: str) -> None:
        self.y += self.u(6)
        size = self.u(12)
        lab = "追问"
        lw = self.style_measure(lab, size, bold=True)
        asc, desc = self.g.metrics(size, bold=True)
        self.op_rrect(self.PAD, self.y, lw + self.u(18), asc + desc + self.u(8),
                      (asc + desc + self.u(8)) / 2, C_USER_BG)
        self.op_text(self.PAD + self.u(9), self.y + self.u(4) + asc, lab,
                     C_ACCENT, size, bold=True)
        self.y += asc + desc + self.u(16)
        self.y = self.para(_parse_inline(content), self.PAD, self.y, self.CW,
                           self.u(18.5), "#26324a")
        self.y += self.u(10)

    def error_turn(self, content: str) -> None:
        self.y += self.u(4)
        pad = self.u(12)
        size = self.u(17)
        segs = _parse_inline(content)
        tokens = self._tokens(segs, size)
        lines = self._wrap(tokens, self.CW - pad * 2, size) if tokens else []
        heights = []
        total = 0.0
        for line in lines:
            asc, desc = self._line_metrics(line, size)
            hh = asc + desc + size * 0.2
            heights.append((hh, asc))
            total += hh
        box_h = max(size * 1.8, total + pad * 2)
        self.op_rrect(self.PAD, self.y, self.CW, box_h, self.u(8), C_ERR_BG)
        prev = self._line_color
        self._line_color = C_ERR
        try:
            by = self.y + pad
            for line, (hh, asc) in zip(lines, heights):
                self._draw_line(line, self.PAD + pad, by + asc)
                by += hh
        finally:
            self._line_color = prev
        self.y += box_h + self.u(12)

    def render_block(self, block: dict) -> None:
        kind = block["k"]
        if kind == "para":
            self.y = self.para(block["segs"], self.PAD, self.y, self.CW,
                               self.u(19), C_BODY)
            self.y += self.u(11)
        elif kind == "heading":
            self.heading(block["segs"], block["level"])
        elif kind == "list":
            self.y = self.list_item(block["segs"], self.PAD, self.y, self.CW,
                                    self.u(19), block["marker"], block.get("indent", 0))
            self.y += self.u(5)
        elif kind == "quote":
            self.y = self.quote(block["segs"], self.PAD, self.y, self.CW, self.u(18))
            self.y += self.u(12)
        elif kind == "code":
            self.code_block(block.get("lang", ""), block.get("lines") or [])
        elif kind == "math":
            self.display_math(block.get("tex", ""))
        elif kind == "hr":
            self.hr()
        elif kind == "space":
            self.y += self.u(8)


# --------------------------------------------------------------------------- #
# Markdown -> 块
# --------------------------------------------------------------------------- #
_HEADING = re.compile(r"^(#{1,6})\s+(.*)$")
_HR = re.compile(r"^\s*([-*_])\1{2,}\s*$")
_LIST = re.compile(r"^(\s*)([-*+]|\d+[.)])\s+(.*)$")


def _join_lines(lines: list[str]) -> str:
    out = ""
    for piece in lines:
        piece = piece.strip()
        if not piece:
            continue
        if not out:
            out = piece
            continue
        a = out[-1]
        b = piece[0]
        cjk = "\u3000" <= a <= "\u9fff" or "\uff00" <= a <= "\uffef"
        cjk2 = "\u3000" <= b <= "\u9fff" or "\uff00" <= b <= "\uffef"
        out += ("" if (cjk or cjk2) else " ") + piece
    return out


def _blocks(md: str) -> list[dict]:
    text = (md or "").replace("\r\n", "\n").replace("\r", "\n")
    lines = text.split("\n")
    blocks: list[dict] = []
    i, n = 0, len(lines)
    while i < n:
        line = lines[i]
        stripped = line.strip()
        if not stripped:
            i += 1
            continue
        if stripped.startswith("```"):
            lang = stripped[3:].strip()
            i += 1
            body: list[str] = []
            while i < n and not lines[i].strip().startswith("```"):
                body.append(lines[i])
                i += 1
            if i < n:
                i += 1
            blocks.append({"k": "code", "lang": lang, "lines": body})
            continue
        # 独立公式
        for op, cl in (("$$", "$$"), ("\\[", "\\]")):
            if stripped.startswith(op):
                rest = stripped[len(op):]
                k = rest.find(cl)
                if k >= 0:
                    tex = rest[:k].strip()
                    if tex:
                        blocks.append({"k": "math", "tex": tex})
                    i += 1
                    break
                buf = [rest]
                j = i + 1
                closed = False
                while j < n and j - i <= 40:
                    row = lines[j].strip()
                    k = row.find(cl)
                    if k >= 0:
                        buf.append(row[:k])
                        closed = True
                        j += 1
                        break
                    buf.append(lines[j])
                    j += 1
                if closed:
                    blocks.append({"k": "math", "tex": "\n".join(buf).strip()})
                    i = j
                else:
                    i += 1
                break
        else:
            m = _HEADING.match(stripped)
            if m:
                blocks.append({"k": "heading", "level": min(3, len(m.group(1))),
                               "segs": _parse_inline(m.group(2))})
                i += 1
                continue
            if _HR.match(stripped):
                blocks.append({"k": "hr"})
                i += 1
                continue
            if stripped.startswith(">"):
                buf = []
                while i < n and lines[i].strip().startswith(">"):
                    buf.append(re.sub(r"^\s*>\s?", "", lines[i]))
                    i += 1
                blocks.append({"k": "quote", "segs": _parse_inline(_join_lines(buf))})
                continue
            m = _LIST.match(line)
            if m:
                indent = len(m.group(1)) // 2
                marker = m.group(2)
                if marker not in "-*+":
                    marker = marker.rstrip(".)") + "."
                else:
                    marker = "•"
                blocks.append({"k": "list", "marker": marker, "indent": indent,
                               "segs": _parse_inline(m.group(3))})
                i += 1
                continue
            if stripped.startswith("|") and stripped.endswith("|"):
                body = []
                while i < n and lines[i].strip().startswith("|"):
                    body.append(lines[i].strip())
                    i += 1
                blocks.append({"k": "code", "lang": "", "lines": body})
                continue
            # 普通段落：合并连续非特殊行
            buf = [line]
            i += 1
            while i < n:
                nxt = lines[i]
                s = nxt.strip()
                if (not s or s.startswith("```") or s.startswith(">")
                        or _HEADING.match(s) or _HR.match(s) or _LIST.match(nxt)
                        or s.startswith("$$") or s.startswith("\\[")
                        or (s.startswith("|") and s.endswith("|"))):
                    break
                buf.append(nxt)
                i += 1
            blocks.append({"k": "para", "segs": _parse_inline(_join_lines(buf))})
            continue
        continue
    return blocks


def _mix(a: str, b: str, t: float) -> str:
    t = max(0.0, min(1.0, t))
    aa = [int(a.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    bb = [int(b.lstrip("#")[i:i + 2], 16) for i in (0, 2, 4)]
    return "#" + "".join(f"{int(round(aa[k] + (bb[k] - aa[k]) * t)):02x}" for k in range(3))


# --------------------------------------------------------------------------- #
# PNG / 文件 / 剪贴板
# --------------------------------------------------------------------------- #
class CardImage:
    def __init__(self, width: int, height: int, rgb: bytes, png: bytes):
        self.width = width
        self.height = height
        self.rgb = rgb
        self.png = png

    def save(self, path: str | Path | None = None) -> Path:
        if path is None:
            folder = cards_dir()
            stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
            target = folder / f"解释卡片_{stamp}.png"
            n = 2
            while target.exists():
                target = folder / f"解释卡片_{stamp}_{n}.png"
                n += 1
        else:
            target = Path(path)
            target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(self.png)
        return target


def _png_rgb(width: int, height: int, rgb: bytes) -> bytes:
    raw = bytearray()
    stride = width * 3
    for y in range(height):
        raw.append(0)
        raw += rgb[y * stride:(y + 1) * stride]

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 7)) +
            chunk(b"IEND", b""))


def build_card(selection: str, turns: list[dict], model_label: str = "",
               width: int = 820) -> CardImage:
    """把一次解释（含追问）排成图片。turns 同弹窗的 transcript。"""
    width = max(560, min(1200, int(width or 820)))
    created = _dt.datetime.now()
    gdi = _Gdi()
    try:
        lay = _Layout(gdi, width, model_label)
        lay.header(created)
        lay.selection_block(selection or "")
        lay.answer_label()
        any_content = False
        for turn in turns or []:
            role = turn.get("role")
            content = (turn.get("content") or "").strip()
            if not content:
                continue
            any_content = True
            if role == "user":
                lay.user_turn(content)
            elif role == "error":
                lay.error_turn(content)
            else:
                for block in _blocks(content):
                    lay.render_block(block)
                lay.y += lay.u(10)
        if not any_content:
            lay.y = lay.para([{"t": "（没有内容）", "bold": False, "italic": True,
                               "code": False, "math": False}],
                             lay.PAD, lay.y, lay.CW, lay.u(18), C_FAINT)
        lay.footer(created)
        lay.y = max(lay.y, lay.u(240))
        h = int((lay.y + 1) // 2 * 2)
        target = _Target(lay.W, h)
        target.gdi_ref = gdi
        try:
            for op in lay.ops:
                kind = op[0]
                if kind == "text":
                    target.text(op[1], op[2], op[3], op[4], op[5], op[6], op[7],
                                op[8], op[9])
                elif kind == "rect":
                    target.rect(op[1], op[2], op[3], op[4], op[5])
                elif kind == "rrect":
                    target.rrect(op[1], op[2], op[3], op[4], op[5], op[6], op[7])
                elif kind == "line":
                    target.line(op[1], op[2], op[3], op[4], op[5], op[6])
                elif kind == "poly":
                    target.polyline(op[1], op[2], op[3])
            rgb = target.downsample(2)
            w2, h2 = target.w // 2, target.h // 2
        finally:
            target.close()
        return CardImage(w2, h2, rgb, _png_rgb(w2, h2, rgb))
    finally:
        gdi.close()


def _pictures_dir() -> Path:
    home = Path(os.environ.get("USERPROFILE") or Path.home())
    for name in ("Pictures", "图片"):
        p = home / name
        if p.is_dir():
            return p
    return home / "Pictures"


def cards_dir() -> Path:
    folder = _pictures_dir() / "划词助手"
    folder.mkdir(parents=True, exist_ok=True)
    return folder


def save_image_bytes(data: bytes, ext: str = "") -> Path:
    folder = cards_dir()
    stamp = _dt.datetime.now().strftime("%Y%m%d_%H%M%S")
    if not ext:
        if data[:8] == b"\x89PNG\r\n\x1a\n":
            ext = "png"
        elif data[:2] == b"\xff\xd8":
            ext = "jpg"
        elif data[:4] == b"RIFF" and data[8:12] == b"WEBP":
            ext = "webp"
        else:
            ext = "png"
    target = folder / f"AI配图_{stamp}.{ext}"
    n = 2
    while target.exists():
        target = folder / f"AI配图_{stamp}_{n}.{ext}"
        n += 1
    target.write_bytes(data)
    return target


def copy_to_clipboard(image: CardImage, hwnd: int | None = None) -> None:
    """把卡片以 CF_DIB 放进剪贴板。"""
    w, h = image.width, image.height
    rgb = image.rgb
    row_bytes = w * 4
    # BITMAPINFOHEADER + BGRA（自下而上）
    header = struct.pack("<IiiHHIIiiII", 40, w, h, 1, 32, 0, row_bytes * h, 0, 0, 0, 0)
    body = bytearray(row_bytes * h)
    for y in range(h):
        src = (h - 1 - y) * w * 3
        dst = y * row_bytes
        for x in range(w):
            i = src + x * 3
            j = dst + x * 4
            body[j] = rgb[i + 2]
            body[j + 1] = rgb[i + 1]
            body[j + 2] = rgb[i]
            body[j + 3] = 255
    data = header + bytes(body)
    handle = kernel32.GlobalAlloc(GMEM_MOVEABLE, len(data))
    if not handle:
        raise OSError("无法分配剪贴板内存")
    ptr = kernel32.GlobalLock(handle)
    if not ptr:
        kernel32.GlobalFree(handle)
        raise OSError("无法锁定剪贴板内存")
    try:
        ctypes.memmove(ptr, data, len(data))
    finally:
        kernel32.GlobalUnlock(handle)
    for _ in range(8):
        if user32.OpenClipboard(hwnd):
            try:
                user32.EmptyClipboard()
                if not user32.SetClipboardData(CF_DIB, handle):
                    raise OSError("写入剪贴板失败")
                handle = None
            finally:
                user32.CloseClipboard()
            return
        import time
        time.sleep(0.05)
    if handle:
        kernel32.GlobalFree(handle)
    raise OSError("剪贴板正被其他程序占用，请稍后再试")
