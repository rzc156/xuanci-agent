# -*- coding: utf-8 -*-
"""图片卡片的 Linux 绘制后端（ctypes + libcairo，无第三方 Python 依赖）。"""
from __future__ import annotations

import ctypes
import logging
import os
import shutil
import subprocess
import tempfile
from pathlib import Path

from card_base import (C_BG, CardImage, cards_dir, save_image_bytes,
                       build_card as _build_card)

log = logging.getLogger(__name__)

c_void_p = ctypes.c_void_p
c_double = ctypes.c_double
c_int = ctypes.c_int

# cairo 常量
CAIRO_FORMAT_RGB24 = 1
CAIRO_FONT_SLANT_NORMAL = 0
CAIRO_FONT_SLANT_ITALIC = 1
CAIRO_FONT_WEIGHT_NORMAL = 0
CAIRO_FONT_WEIGHT_BOLD = 1

_SANS_CANDIDATES = (
    "Noto Sans CJK SC", "Noto Sans SC", "Source Han Sans SC",
    "WenQuanYi Micro Hei", "WenQuanYi Zen Hei",
    "Microsoft YaHei UI", "Microsoft YaHei", "DejaVu Sans",
)
_MONO_CANDIDATES = (
    "Noto Sans Mono CJK SC", "Noto Sans Mono", "WenQuanYi Zen Hei Mono",
    "WenQuanYi Micro Hei Mono", "Microsoft YaHei UI", "Microsoft YaHei",
    "DejaVu Sans Mono", "Liberation Mono",
)
_MATH_CANDIDATES = (
    "DejaVu Serif", "Noto Serif CJK SC", "Liberation Serif", "FreeSerif",
    "Noto Serif", "STIX Two Math",
)


def _installed_families() -> set[str]:
    try:
        out = subprocess.run(["fc-list", "-f", "%{family[0]}\n"],
                             capture_output=True, timeout=5)
        text = out.stdout.decode("utf-8", "replace")
        return {line.strip() for line in text.splitlines() if line.strip()}
    except Exception:
        return set()


def _pick_family(candidates: tuple[str, ...], fallback: str) -> str:
    families = _installed_families()
    for name in candidates:
        if name in families:
            return name
    return fallback


SANS = _pick_family(_SANS_CANDIDATES, "sans-serif")
MONO = _pick_family(_MONO_CANDIDATES, "monospace")
MATH = _pick_family(_MATH_CANDIDATES, "serif")


class _TextExtents(ctypes.Structure):
    _fields_ = [("x_bearing", c_double), ("y_bearing", c_double),
                ("width", c_double), ("height", c_double),
                ("x_advance", c_double), ("y_advance", c_double)]


class _FontExtents(ctypes.Structure):
    _fields_ = [("ascent", c_double), ("descent", c_double), ("height", c_double),
                ("max_x_advance", c_double), ("max_y_advance", c_double)]


def _load_cairo():
    for name in ("libcairo.so.2", "libcairo.so", "libcairo-2.dll"):
        try:
            lib = ctypes.CDLL(name)
        except OSError:
            continue
        lib.cairo_image_surface_create.argtypes = [c_int, c_int, c_int]
        lib.cairo_image_surface_create.restype = c_void_p
        lib.cairo_create.argtypes = [c_void_p]
        lib.cairo_create.restype = c_void_p
        lib.cairo_destroy.argtypes = [c_void_p]
        lib.cairo_surface_destroy.argtypes = [c_void_p]
        lib.cairo_set_source_rgb.argtypes = [c_void_p, c_double, c_double, c_double]
        lib.cairo_paint.argtypes = [c_void_p]
        lib.cairo_rectangle.argtypes = [c_void_p, c_double, c_double, c_double, c_double]
        lib.cairo_fill.argtypes = [c_void_p]
        lib.cairo_set_line_width.argtypes = [c_void_p, c_double]
        lib.cairo_move_to.argtypes = [c_void_p, c_double, c_double]
        lib.cairo_line_to.argtypes = [c_void_p, c_double, c_double]
        lib.cairo_stroke.argtypes = [c_void_p]
        lib.cairo_new_path.argtypes = [c_void_p]
        lib.cairo_close_path.argtypes = [c_void_p]
        lib.cairo_arc.argtypes = [c_void_p, c_double, c_double, c_double, c_double, c_double]
        lib.cairo_select_font_face.argtypes = [c_void_p, ctypes.c_char_p, c_int, c_int]
        lib.cairo_set_font_size.argtypes = [c_void_p, c_double]
        lib.cairo_show_text.argtypes = [c_void_p, ctypes.c_char_p]
        lib.cairo_text_extents.argtypes = [c_void_p, ctypes.c_char_p,
                                           ctypes.POINTER(_TextExtents)]
        lib.cairo_font_extents.argtypes = [c_void_p, ctypes.POINTER(_FontExtents)]
        lib.cairo_surface_flush.argtypes = [c_void_p]
        lib.cairo_image_surface_get_data.argtypes = [c_void_p]
        lib.cairo_image_surface_get_data.restype = ctypes.POINTER(ctypes.c_ubyte)
        lib.cairo_image_surface_get_stride.argtypes = [c_void_p]
        lib.cairo_image_surface_get_stride.restype = c_int
        return lib
    return None


cairo = _load_cairo()
if cairo is None:
    raise OSError("没有找到 libcairo（Ubuntu 可安装 libcairo2）")


def _rgba(color: str) -> tuple[float, float, float]:
    color = color.lstrip("#")
    return (int(color[0:2], 16) / 255.0,
            int(color[2:4], 16) / 255.0,
            int(color[4:6], 16) / 255.0)


class _Gdi:
    """字体选择与测量（cairo 后端）。"""

    def __init__(self):
        self._surface = cairo.cairo_image_surface_create(CAIRO_FORMAT_RGB24, 4, 4)
        self.cr = cairo.cairo_create(self._surface)
        self._metrics: dict[tuple, tuple[int, int]] = {}
        self._measures: dict[tuple, float] = {}

    def _apply(self, cr, size: int, bold: bool, italic: bool, mono: bool, math: bool):
        family = MONO if mono else (MATH if math else SANS)
        cairo.cairo_select_font_face(
            cr, family.encode("utf-8"),
            CAIRO_FONT_SLANT_ITALIC if italic else CAIRO_FONT_SLANT_NORMAL,
            CAIRO_FONT_WEIGHT_BOLD if bold else CAIRO_FONT_WEIGHT_NORMAL,
        )
        cairo.cairo_set_font_size(cr, float(max(1, int(round(size)))))

    def font(self, size: int, bold=False, italic=False, mono=False, math=False):
        return (int(round(size)), bool(bold), bool(italic), bool(mono), bool(math))

    def select(self, handle) -> None:
        if isinstance(handle, tuple) and len(handle) == 5:
            self._apply(self.cr, *handle)

    def metrics(self, size: int, bold=False, italic=False, mono=False,
                math=False) -> tuple[int, int]:
        key = (int(round(size)), bool(bold), bool(italic), bool(mono), bool(math))
        cached = self._metrics.get(key)
        if cached is not None:
            return cached
        self._apply(self.cr, *key)
        ext = _FontExtents()
        cairo.cairo_font_extents(self.cr, ctypes.byref(ext))
        asc = max(1, int(round(ext.ascent)))
        desc = max(1, int(round(ext.descent)))
        self._metrics[key] = (asc, desc)
        return asc, desc

    def measure(self, text: str, size: int, bold=False, italic=False, mono=False,
                math=False) -> float:
        if not text:
            return 0.0
        key = (text, int(round(size)), bool(bold), bool(italic), bool(mono), bool(math))
        cached = self._measures.get(key)
        if cached is not None:
            return cached
        self._apply(self.cr, *key[1:])
        ext = _TextExtents()
        cairo.cairo_text_extents(self.cr, text.encode("utf-8"), ctypes.byref(ext))
        w = float(ext.x_advance)
        if len(self._measures) > 12000:
            self._measures.clear()
        self._measures[key] = w
        return w

    def close(self) -> None:
        try:
            cairo.cairo_destroy(self.cr)
        except Exception:
            pass
        try:
            cairo.cairo_surface_destroy(self._surface)
        except Exception:
            pass


class _Target:
    """把排版操作真正画到 cairo 图像表面上。"""

    def __init__(self, w: int, h: int):
        self.w, self.h = w, h
        self.surface = cairo.cairo_image_surface_create(CAIRO_FORMAT_RGB24, w, h)
        self.cr = cairo.cairo_create(self.surface)
        self.rect(0, 0, w, h, C_BG)

    def _color(self, color: str) -> None:
        r, g, b = _rgba(color)
        cairo.cairo_set_source_rgb(self.cr, r, g, b)

    def rect(self, x: float, y: float, w: float, h: float, color: str) -> None:
        self._color(color)
        cairo.cairo_rectangle(self.cr, x, y, w, h)
        cairo.cairo_fill(self.cr)

    def _rounded_path(self, x, y, w, h, r) -> None:
        radius = max(0.0, float(r))
        if radius <= 0 or w <= 0 or h <= 0:
            cairo.cairo_rectangle(self.cr, x, y, w, h)
            return
        radius = min(radius, w / 2.0, h / 2.0)
        pi = 3.141592653589793
        cairo.cairo_new_path(self.cr)
        cairo.cairo_arc(self.cr, x + radius, y + radius, radius, pi, 1.5 * pi)
        cairo.cairo_arc(self.cr, x + w - radius, y + radius, radius, 1.5 * pi, 2.0 * pi)
        cairo.cairo_arc(self.cr, x + w - radius, y + h - radius, radius, 0.0, 0.5 * pi)
        cairo.cairo_arc(self.cr, x + radius, y + h - radius, radius, 0.5 * pi, pi)
        cairo.cairo_close_path(self.cr)

    def rrect(self, x: float, y: float, w: float, h: float, r: float, color: str,
              border: str | None = None, bw: int = 1) -> None:
        self._rounded_path(x, y, w, h, r)
        self._color(color)
        cairo.cairo_fill(self.cr)
        if border:
            self._rounded_path(x, y, w, h, r)
            self._color(border)
            cairo.cairo_set_line_width(self.cr, max(1.0, float(bw)))
            cairo.cairo_stroke(self.cr)

    def line(self, x1: float, y1: float, x2: float, y2: float, color: str,
             width: int = 1) -> None:
        self._color(color)
        cairo.cairo_set_line_width(self.cr, max(1.0, float(width)))
        cairo.cairo_move_to(self.cr, x1, y1)
        cairo.cairo_line_to(self.cr, x2, y2)
        cairo.cairo_stroke(self.cr)

    def polyline(self, pts: list[tuple[float, float]], color: str, width: int = 1) -> None:
        if len(pts) < 2:
            return
        self._color(color)
        cairo.cairo_set_line_width(self.cr, max(1.0, float(width)))
        cairo.cairo_move_to(self.cr, pts[0][0], pts[0][1])
        for px, py in pts[1:]:
            cairo.cairo_line_to(self.cr, px, py)
        cairo.cairo_stroke(self.cr)

    def text(self, x: float, baseline: float, text: str, color: str, size: int,
             bold=False, italic=False, mono=False, math=False) -> None:
        if not text:
            return
        family = MONO if mono else (MATH if math else SANS)
        cairo.cairo_select_font_face(
            self.cr, family.encode("utf-8"),
            CAIRO_FONT_SLANT_ITALIC if italic else CAIRO_FONT_SLANT_NORMAL,
            CAIRO_FONT_WEIGHT_BOLD if bold else CAIRO_FONT_WEIGHT_NORMAL,
        )
        cairo.cairo_set_font_size(self.cr, float(max(1, int(round(size)))))
        self._color(color)
        cairo.cairo_move_to(self.cr, x, baseline)
        cairo.cairo_show_text(self.cr, text.encode("utf-8"))

    def downsample(self, factor: int = 2) -> bytes:
        cairo.cairo_surface_flush(self.surface)
        stride = int(cairo.cairo_image_surface_get_stride(self.surface))
        ptr = cairo.cairo_image_surface_get_data(self.surface)
        src = ctypes.string_at(ptr, stride * self.h)
        w, h = self.w // factor, self.h // factor
        out = bytearray(w * h * 3)
        pos = 0
        if factor == 2:
            for oy in range(h):
                row = oy * 2 * stride
                for ox in range(w):
                    i = row + ox * 8
                    b = (src[i] + src[i + 4] + src[i + stride] + src[i + stride + 4]) >> 2
                    g = (src[i + 1] + src[i + 5] + src[i + stride + 1]
                         + src[i + stride + 5]) >> 2
                    r = (src[i + 2] + src[i + 6] + src[i + stride + 2]
                         + src[i + stride + 6]) >> 2
                    out[pos] = r
                    out[pos + 1] = g
                    out[pos + 2] = b
                    pos += 3
        else:
            n = factor * factor
            for oy in range(h):
                for ox in range(w):
                    rr = gg = bb = 0
                    for sy in range(factor):
                        base = (oy * factor + sy) * stride + ox * factor * 4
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
            cairo.cairo_destroy(self.cr)
        except Exception:
            pass
        try:
            cairo.cairo_surface_destroy(self.surface)
        except Exception:
            pass


def build_card(selection: str, turns: list[dict], model_label: str = "",
               width: int = 820) -> CardImage:
    return _build_card(selection, turns, model_label, width, _Gdi, _Target)


def copy_to_clipboard(image: CardImage, hwnd: int | None = None) -> None:
    """把 PNG 放进系统剪贴板（需要 wl-copy 或 xclip）。"""
    wl_copy = shutil.which("wl-copy")
    xclip = shutil.which("xclip")
    if os.environ.get("WAYLAND_DISPLAY") and wl_copy:
        cmd = [wl_copy, "--type", "image/png"]
    elif xclip:
        cmd = [xclip, "-selection", "clipboard", "-t", "image/png", "-i"]
    elif wl_copy:
        cmd = [wl_copy, "--type", "image/png"]
    else:
        raise OSError("没有找到 wl-copy 或 xclip，请安装 wl-clipboard 或 xclip")
    fd, name = tempfile.mkstemp(prefix="xuanci-", suffix=".png")
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(image.png)
        with open(name, "rb") as fh:
            subprocess.run(cmd, stdin=fh, stdout=subprocess.DEVNULL,
                           stderr=subprocess.DEVNULL, timeout=6, check=True)
    finally:
        try:
            os.unlink(name)
        except OSError:
            pass
