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



from card_base import (C_BG, CardImage, cards_dir, save_image_bytes,
                       build_card as _build_card)


def build_card(selection: str, turns: list[dict], model_label: str = "",
               width: int = 820) -> CardImage:
    return _build_card(selection, turns, model_label, width, _Gdi, _Target)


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
