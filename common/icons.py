# -*- coding: utf-8 -*-
"""纯标准库生成应用图标（PNG + 多尺寸 ICO）。"""
from __future__ import annotations

import struct
import sys
import zlib
from pathlib import Path

if getattr(sys, "frozen", False):
    ASSETS = Path(getattr(sys, "_MEIPASS", Path(sys.executable).resolve().parent)) / "assets"
else:
    ASSETS = Path(__file__).resolve().parent.parent / "assets"
ICO_FILE = ASSETS / "app.ico"
PNG_FILE = ASSETS / "app.png"


def _lerp(a, b, t):
    return tuple(int(round(a[i] + (b[i] - a[i]) * t)) for i in range(len(a)))


def _rounded_rect(x, y, x0, y0, x1, y1, r):
    if x < x0 or x > x1 or y < y0 or y > y1:
        return False
    if x0 + r <= x <= x1 - r or y0 + r <= y <= y1 - r:
        return True
    cx = x0 + r if x < x0 + r else x1 - r
    cy = y0 + r if y < y0 + r else y1 - r
    return (x - cx) ** 2 + (y - cy) ** 2 <= r * r


def _triangle(x, y, p1, p2, p3):
    def sign(a, b, c):
        return (a[0] - c[0]) * (b[1] - c[1]) - (b[0] - c[0]) * (a[1] - c[1])
    d1 = sign((x, y), p1, p2)
    d2 = sign((x, y), p2, p3)
    d3 = sign((x, y), p3, p1)
    has_neg = (d1 < 0) or (d2 < 0) or (d3 < 0)
    has_pos = (d1 > 0) or (d2 > 0) or (d3 > 0)
    return not (has_neg and has_pos)


def _sample(x: float, y: float):
    """返回该采样点的 RGBA（0-255）。坐标范围 0..64。"""
    top = (0x6F, 0x8D, 0xFF)
    bottom = (0x9B, 0x6A, 0xFF)
    bg = _lerp(top, bottom, min(max(y / 64.0, 0.0), 1.0))
    if not _rounded_rect(x, y, 2, 2, 62, 62, 15):
        return (0, 0, 0, 0)
    # 内部高光
    if y < 18 and _rounded_rect(x, y, 2, 2, 62, 62, 15):
        bg = _lerp(bg, (255, 255, 255), 0.10 * max(0.0, (18 - y) / 16.0))
    bubble = _rounded_rect(x, y, 12, 13, 52, 43, 7) or _triangle(
        x, y, (19, 39), (17, 53), (32, 42))
    if bubble:
        color = (255, 255, 255)
        if (x < 12.6 or x > 51.4 or y < 13.6) and _rounded_rect(x, y, 12, 13, 52, 43, 7):
            color = (238, 243, 255)
        # 三条文字线
        bar_color = (0x5A, 0x6D, 0xE8)
        for (bx0, by0, bx1, by1) in ((19, 21, 45, 25), (19, 29.5, 40, 33.5), (19, 38, 34, 41.2)):
            if _rounded_rect(x, y, bx0, by0, bx1, by1, 2):
                color = bar_color
                break
        return color + (255,)
    return bg + (255,)


def _render(size: int, supersample: int = 4):
    n = size * supersample
    out = []
    for j in range(size):
        row = []
        for i in range(size):
            r = g = b = a = 0
            for sy in range(supersample):
                for sx in range(supersample):
                    px = (i + (sx + 0.5) / supersample) * 64.0 / size
                    py = (j + (sy + 0.5) / supersample) * 64.0 / size
                    sr, sg, sb, sa = _sample(px, py)
                    r += sr * sa
                    g += sg * sa
                    b += sb * sa
                    a += sa
            if a:
                row.append((round(r / a), round(g / a), round(b / a), round(a / (supersample ** 2))))
            else:
                row.append((0, 0, 0, 0))
        out.append(row)
    return out


def _png_bytes(rows) -> bytes:
    h = len(rows)
    w = len(rows[0])
    raw = bytearray()
    for row in rows:
        raw.append(0)
        for (r, g, b, a) in row:
            raw += bytes((r, g, b, a))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    return (b"\x89PNG\r\n\x1a\n" +
            chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 6, 0, 0, 0)) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def _ico_bytes(images: dict[int, list]) -> bytes:
    entries = []
    blobs = []
    offset = 6 + 16 * len(images)
    for size, rows in images.items():
        width = size
        height = size
        # BMP: BITMAPINFOHEADER + bottom-up BGRA + AND mask
        header = struct.pack("<IiiHHIIiiII", 40, width, height * 2, 1, 32, 0,
                             width * height * 4, 0, 0, 0, 0)
        xor = bytearray()
        for row in reversed(rows):
            for (r, g, b, a) in row:
                xor += bytes((b, g, r, a))
        mask_row = (width + 31) // 32 * 4
        mask = b"\x00" * (mask_row * height)
        blob = header + bytes(xor) + mask
        blobs.append(blob)
        entries.append(struct.pack("<BBBBHHII", 0 if width >= 256 else width,
                                   0 if height >= 256 else height, 0, 0, 1, 32,
                                   len(blob), offset))
        offset += len(blob)
    return struct.pack("<HHH", 0, 1, len(images)) + b"".join(entries) + b"".join(blobs)


def ensure_icons(force: bool = False) -> tuple[Path, Path]:
    ASSETS.mkdir(parents=True, exist_ok=True)
    if force or not PNG_FILE.exists() or not ICO_FILE.exists():
        small = _render(64)
        PNG_FILE.write_bytes(_png_bytes(small))
        sizes = (16, 24, 32, 48, 64, 128, 256)
        images = {s: (_render(s, 4 if s <= 64 else 2)) for s in sizes}
        ICO_FILE.write_bytes(_ico_bytes(images))
    return ICO_FILE, PNG_FILE


if __name__ == "__main__":
    ico, png = ensure_icons(force=True)
    print(ico)
    print(png)

