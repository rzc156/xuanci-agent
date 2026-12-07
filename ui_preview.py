# -*- coding: utf-8 -*-
"""AI 配图的预览窗口（纯 Tk，支持 PNG/JPG/GIF 中 Tk 能读取的格式）。"""
from __future__ import annotations

import math
import tkinter as tk
from pathlib import Path

import card
import platform_util
import theme
from theme import ACCENT, BG, BORDER, FAINT, MUTED, PANEL, TEXT


class ImagePreview:
    def __init__(self, app):
        self.app = app
        self.S = app.scale
        self.fonts = app.fonts
        self.win: tk.Toplevel | None = None
        self.photo = None
        self.path: Path | None = None

    def show(self, path: str | Path) -> None:
        path = Path(path)
        self.close()
        try:
            photo = tk.PhotoImage(file=str(path))
        except Exception:
            try:
                platform_util.open_path(path)
            except Exception:
                pass
            return
        self.path = path
        S = self.S
        max_w, max_h = int(760 * S), int(680 * S)
        factor = max(1, int(math.ceil(max(photo.width() / max_w, photo.height() / max_h))))
        if factor > 1:
            photo = photo.subsample(factor, factor)
        self.photo = photo

        win = tk.Toplevel(self.app.root)
        self.win = win
        win.title("划词助手 · AI 示意图")
        win.configure(bg=BG)
        win.protocol("WM_DELETE_WINDOW", self.close)
        try:
            win.iconphoto(True, self.app.icon_image)
        except Exception:
            pass

        head = tk.Frame(win, bg=BG, padx=int(16 * S), pady=int(12 * S))
        head.pack(fill="x")
        tk.Label(head, text="AI 示意图", bg=BG, fg=TEXT,
                 font=self.fonts.title).pack(side="left")
        tk.Label(head, text="已保存到图片文件夹", bg=BG, fg=FAINT,
                 font=self.fonts.small).pack(side="left", padx=(int(10 * S), 0))
        close = tk.Label(head, text="✕", bg=BG, fg=MUTED, font=self.fonts.ui,
                         padx=int(6 * S), cursor="hand2")
        close.pack(side="right")
        close.bind("<Button-1>", lambda e: self.close())

        body = tk.Frame(win, bg=PANEL, highlightthickness=1,
                        highlightbackground=BORDER)
        body.pack(fill="both", expand=True, padx=int(16 * S))
        tk.Label(body, image=photo, bg=PANEL, bd=0).pack(padx=int(10 * S),
                                                         pady=int(10 * S))

        foot = tk.Frame(win, bg=BG, padx=int(16 * S), pady=int(12 * S))
        foot.pack(fill="x")
        name = path.name
        if len(name) > 48:
            name = name[:30] + "…" + name[-16:]
        tk.Label(foot, text=name, bg=BG, fg=FAINT, font=self.fonts.small,
                 anchor="w").pack(side="left", fill="x", expand=True)
        for text, cmd in (
            ("打开文件", lambda: self._open(path)),
            ("打开文件夹", lambda: self._open(card.cards_dir())),
            ("关闭", self.close),
        ):
            btn = tk.Label(foot, text=text, bg=PANEL, fg=TEXT, font=self.fonts.small,
                           padx=int(11 * S), pady=int(5 * S), cursor="hand2")
            btn.pack(side="right", padx=(int(6 * S), 0))
            btn.bind("<Button-1>", lambda e, c=cmd: c())

        win.update_idletasks()
        sw, sh = win.winfo_screenwidth(), win.winfo_screenheight()
        w, h = win.winfo_width(), win.winfo_height()
        win.geometry(f"+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2 - int(20 * S))}")
        win.bind("<Escape>", lambda e: self.close())
        win.lift()
        win.focus_force()

    @staticmethod
    def _open(path) -> None:
        try:
            platform_util.open_path(path)
        except Exception:
            pass

    def close(self) -> None:
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
            self.win = None
        self.photo = None
