# -*- coding: utf-8 -*-
"""公式在 Tk 文本里的显示：行内转 Unicode，独立公式用 Canvas 排版。"""
from __future__ import annotations

import tkinter as tk
import tkinter.font as tkfont

import mathfmt
import theme


def _pick_family(root: tk.Misc) -> str:
    try:
        families = set(tkfont.families(root))
    except Exception:
        families = set()
    for name in ("Cambria Math", "STIX Two Math", "Cambria", "Times New Roman", "Georgia"):
        if name in families:
            return name
    return "Segoe UI"


class MathRenderer:
    """缓存字体、测量文本，并把公式画到 Canvas 上。"""

    def __init__(self, root: tk.Misc, scale: float = 1.0, color: str | None = None):
        self.root = root
        self.scale = max(0.8, min(3.0, scale))
        self.family = _pick_family(root)
        self.color = color or theme.TEXT
        self.base_px = 14.0 * self.scale
        self._fonts: dict[tuple[str, int], tkfont.Font] = {}
        self._measure_cache: dict[tuple[str, str, int], tuple[float, float, float]] = {}

    # ------------------------------------------------------------------ #
    def font(self, style: str, px: float) -> tkfont.Font:
        px = max(6, int(round(px)))
        key = (style, px)
        font = self._fonts.get(key)
        if font is None:
            kwargs = {"family": self.family, "size": -px}
            if style == "mi":
                kwargs["slant"] = "italic"
            elif style == "mb":
                kwargs["weight"] = "bold"
            elif style == "mc":
                kwargs = {"family": "Consolas", "size": -px}
            try:
                font = tkfont.Font(root=self.root, **kwargs)
            except Exception:
                font = tkfont.Font(root=self.root, family="Segoe UI", size=-px)
            self._fonts[key] = font
        return font

    def measure(self, text: str, style: str, px: float) -> tuple[float, float, float]:
        px = max(6, int(round(px)))
        key = (text, style, px)
        cached = self._measure_cache.get(key)
        if cached is not None:
            return cached
        font = self.font(style, px)
        try:
            w = float(font.measure(text))
            asc = float(font.metrics("ascent"))
            desc = float(font.metrics("descent"))
        except Exception:
            w, asc, desc = len(text) * px * 0.5, px * 0.75, px * 0.25
        result = (w, asc, desc)
        if len(self._measure_cache) > 4000:
            self._measure_cache.clear()
        self._measure_cache[key] = result
        return result

    # ------------------------------------------------------------------ #
    def canvas_for(self, latex: str, max_width: float = 0.0,
                   size_px: float | None = None) -> tk.Canvas:
        """把公式排版成一个 Canvas（已画好内容）。"""
        size = size_px or self.base_px * 1.06
        box, _err = mathfmt.layout(latex, size, self.measure)
        if max_width and box.w + 8 > max_width and box.w > 0:
            factor = max(0.55, (max_width - 8) / (box.w + 8))
            size = max(7.0, size * factor)
            box, _err = mathfmt.layout(latex, size, self.measure)
        pad_x = 4.0 * self.scale
        pad_y = 5.0 * self.scale
        w = max(1, int(round(box.w + pad_x * 2)))
        h = max(1, int(round(box.asc + box.desc + pad_y * 2)))
        canvas = tk.Canvas(self.root, width=w, height=h, bg=theme.PANEL,
                           highlightthickness=0, bd=0, takefocus=0)
        self.paint(canvas, box, pad_x, pad_y + box.asc)
        return canvas

    def paint(self, canvas: tk.Canvas, box: mathfmt.Box, ox: float, baseline: float) -> None:
        for prim in box.prims:
            kind = prim[0]
            try:
                if kind == "text":
                    _, x, y, text, style, px = prim
                    if not text:
                        continue
                    canvas.create_text(ox + x, baseline + y, text=text, anchor="sw",
                                       font=self.font(style, px), fill=self.color)
                elif kind == "line":
                    _, x1, y1, x2, y2, width = prim
                    canvas.create_line(ox + x1, baseline + y1, ox + x2, baseline + y2,
                                       fill=self.color, width=max(1, int(round(width))))
                elif kind == "rect":
                    _, x, y, w, h = prim
                    canvas.create_rectangle(ox + x, baseline + y,
                                            ox + x + w, baseline + y + max(1, h),
                                            fill=self.color, outline="")
                elif kind == "poly":
                    _, pts, width = prim
                    flat = []
                    for (x, y) in pts:
                        flat.extend((ox + x, baseline + y))
                    if len(flat) >= 4:
                        canvas.create_line(*flat, fill=self.color, width=max(1, int(round(width))),
                                           capstyle="round", joinstyle="round")
            except Exception:
                continue


# --------------------------------------------------------------------------- #
# Markdown 中的公式切分
# --------------------------------------------------------------------------- #
def split_inline_math(text: str):
    """把文本切成 [(是否公式, 内容)]，只识别成对的 $...$ / \\(...\\)。"""
    out = []
    buf = []
    i = 0
    n = len(text)
    while i < n:
        ch = text[i]
        if ch == "$" and (i + 1 >= n or text[i + 1] != "$"):
            j = text.find("$", i + 1)
            while j > 0 and text[j - 1] == "\\":
                j = text.find("$", j + 1)
            if j > i + 1:
                if buf:
                    out.append((False, "".join(buf)))
                    buf = []
                out.append((True, text[i + 1:j]))
                i = j + 1
                continue
        if text.startswith("\\(", i):
            j = text.find("\\)", i + 2)
            if j > 0:
                if buf:
                    out.append((False, "".join(buf)))
                    buf = []
                out.append((True, text[i + 2:j]))
                i = j + 2
                continue
        buf.append(ch)
        i += 1
    if buf:
        out.append((False, "".join(buf)))
    return out


def display_math_open(line: str) -> bool:
    s = line.strip()
    return s.startswith("$$") or s.startswith("\\[")


def display_math_close(line: str) -> bool:
    s = line.strip()
    return s.endswith("$$") or s.endswith("\\]")
