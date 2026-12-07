# -*- coding: utf-8 -*-
"""设置窗口。"""
from __future__ import annotations

import copy
import queue
import threading
import tkinter as tk
from tkinter import messagebox, ttk

import ai
import config as cfgmod
import hotkeys as hotkeymod
import platform_util
import theme
from theme import (ACCENT, BG, BORDER, ERROR, FAINT, MUTED, PANEL, PANEL_2,
                   TEAL, TEXT)


class HotkeyEntry(tk.Entry):
    """点击后直接按组合键录入，例如 Ctrl+Alt+E。"""

    _MODIFIER_KEYS = {
        "Control_L", "Control_R", "Alt_L", "Alt_R", "Shift_L", "Shift_R",
        "Super_L", "Super_R", "Win_L", "Win_R", "Caps_Lock", "Num_Lock",
    }
    _NAMED = {
        "space": "Space", "Tab": "Tab", "Return": "Enter", "Escape": "Esc",
        "BackSpace": "Backspace", "Delete": "Delete", "Insert": "Insert",
        "Home": "Home", "End": "End", "Prior": "PageUp", "Next": "PageDown",
        "Up": "Up", "Down": "Down", "Left": "Left", "Right": "Right",
        "minus": "Minus", "equal": "Equal", "comma": "Comma", "period": "Period",
        "slash": "Slash", "backslash": "Backslash", "semicolon": "Semicolon",
        "apostrophe": "Quote", "bracketleft": "Lbracket",
        "bracketright": "Rbracket", "grave": "Backtick",
    }

    def __init__(self, master, var: tk.StringVar, suspend=None, resume=None, **kw):
        super().__init__(master, textvariable=var, **kw)
        self._var = var
        self._suspend = suspend
        self._resume = resume
        self._last_valid = var.get()
        self.insertwidth = 0
        self.bind("<FocusIn>", self._on_focus_in)
        self.bind("<FocusOut>", self._on_focus_out)
        self.bind("<KeyPress>", self._on_key)
        for seq in ("<<Paste>>", "<<Cut>>", "<<Clear>>"):
            self.bind(seq, lambda e: "break")

    def _on_focus_in(self, _event=None):
        if self._suspend:
            try:
                self._suspend()
            except Exception:
                pass
        try:
            self.selection_range(0, "end")
            self.icursor("end")
        except Exception:
            pass

    def _on_focus_out(self, _event=None):
        if hotkeymod.normalize(self._var.get()) is None:
            self._var.set(self._last_valid)
        if self._resume:
            try:
                self._resume()
            except Exception:
                pass

    def _on_key(self, event):
        keysym = event.keysym
        if keysym == "Escape":
            self._var.set(self._last_valid)
            return "break"
        if keysym == "Tab" and not (event.state & (0x4 | 0x8 | 0x20000)):
            return None
        if keysym in self._MODIFIER_KEYS:
            self._preview(event.state)
            return "break"
        name = self._key_name(keysym)
        if not name:
            return "break"
        mods = []
        if event.state & 0x4:
            mods.append("Ctrl")
        if event.state & (0x8 | 0x20000):
            mods.append("Alt")
        if event.state & 0x1:
            mods.append("Shift")
        text = "+".join(mods + [name])
        normalized = hotkeymod.normalize(text)
        if not normalized:
            self._preview(event.state)
            return "break"
        self._var.set(normalized)
        self._last_valid = normalized
        try:
            self.selection_range(0, "end")
            self.icursor("end")
        except Exception:
            pass
        return "break"

    def _preview(self, state: int) -> None:
        mods = []
        if state & 0x4:
            mods.append("Ctrl")
        if state & (0x8 | 0x20000):
            mods.append("Alt")
        if state & 0x1:
            mods.append("Shift")
        if mods:
            self._var.set("+".join(mods) + "+…")

    @classmethod
    def _key_name(cls, keysym: str) -> str | None:
        if len(keysym) == 1:
            ch = keysym.upper()
            if ("A" <= ch <= "Z") or ch.isdigit():
                return ch
            return None
        if keysym.startswith("F") and keysym[1:].isdigit():
            n = int(keysym[1:])
            if 1 <= n <= 24:
                return keysym
        return cls._NAMED.get(keysym)



class SettingsWindow:
    def __init__(self, app):
        self.app = app
        self.S = app.scale
        self.fonts = app.fonts
        self.win: tk.Toplevel | None = None
        self.providers: dict = {}
        self.default_model = ""
        self.used_files: list = []
        self._test_queue: queue.Queue = queue.Queue()
        self._testing = False
        self._pause_btn: tk.Label | None = None

    # ------------------------------------------------------------------ #
    def open(self) -> None:
        if self.win is not None:
            try:
                self.win.deiconify()
                self.win.lift()
                self.win.focus_force()
                return
            except Exception:
                self.win = None
        self.providers, self.default_model, self.used_files = cfgmod.read_opencode_providers()
        self.cfg = copy.deepcopy(self.app.cfg)
        self._build()
        self._refresh_mode_state()
        self._refresh_pause_button()
        self._poll_test_queue()

    # ------------------------------------------------------------------ #
    def _build(self) -> None:
        S = self.S
        win = tk.Toplevel(self.app.root)
        self.win = win
        win.title("划词助手 · 设置")
        win.configure(bg=BG)
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.minsize(int(520 * S), int(420 * S))
        w = int(600 * S)
        h = min(int(660 * S), int(theme.workarea_at(0, 0)[3] - 70))
        sw = self.app.root.winfo_screenwidth()
        sh = self.app.root.winfo_screenheight()
        x = max(0, (sw - w) // 2)
        y = max(0, (sh - h) // 2 - int(10 * S))
        win.geometry(f"{w}x{h}+{x}+{y}")
        try:
            win.iconphoto(True, self.app.icon_image)
        except Exception:
            pass

        # -------- 顶部 --------
        head = tk.Frame(win, bg=BG, padx=int(20 * S), pady=int(14 * S))
        head.pack(fill="x")
        tk.Label(head, text="设置", bg=BG, fg=TEXT, font=self.fonts.h1).pack(anchor="w")
        tk.Label(head, text="按快捷键解释 · API 与 OpenCode 共用", bg=BG, fg=FAINT,
                 font=self.fonts.small).pack(anchor="w", pady=(int(2 * S), 0))

        # -------- 可滚动主体 --------
        body_wrap = tk.Frame(win, bg=BG)
        body_wrap.pack(fill="both", expand=True)
        canvas = tk.Canvas(body_wrap, bg=BG, highlightthickness=0, bd=0)
        vsb = tk.Scrollbar(body_wrap, orient="vertical", command=canvas.yview,
                           width=int(9 * S), bg=theme.SCROLL_BG, troughcolor=BG,
                           activebackground=theme.SCROLL_THUMB, relief="flat", bd=0,
                           highlightthickness=0, elementborderwidth=0)
        canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        body = tk.Frame(canvas, bg=BG, padx=int(20 * S), pady=int(2 * S))
        body_id = canvas.create_window((0, 0), window=body, anchor="nw")
        body.bind("<Configure>", lambda e: canvas.configure(scrollregion=canvas.bbox("all")))
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(body_id, width=e.width))
        win.bind("<MouseWheel>", lambda e: canvas.yview_scroll(int(-e.delta / 120), "units"))

        # -------- 模型服务 --------
        self._section(body, "模型服务")
        mode_row = tk.Frame(body, bg=BG)
        mode_row.pack(fill="x", pady=(int(4 * S), int(6 * S)))
        self.mode_var = tk.StringVar(value=(self.cfg.get("api", {}).get("mode") or "opencode"))
        for val, label in (("opencode", "使用 OpenCode 中配置的接口"), ("manual", "手动填写")):
            rb = tk.Radiobutton(
                mode_row, text=label, value=val, variable=self.mode_var,
                command=self._refresh_mode_state, bg=BG, fg=TEXT, font=self.fonts.ui,
                selectcolor=PANEL_2, activebackground=BG, activeforeground=TEXT,
                highlightthickness=0, bd=0, padx=0,
            )
            rb.pack(side="left", padx=(0, int(16 * S)))

        self.source_label = tk.Label(body, text="", bg=BG, fg=FAINT, font=self.fonts.small,
                                     anchor="w", justify="left", wraplength=int(520 * S))
        self.source_label.pack(fill="x", pady=(0, int(6 * S)))
        reread = tk.Label(body, text="重新读取 OpenCode 配置", bg=BG, fg=ACCENT,
                          font=self.fonts.small, cursor="hand2")
        reread.pack(anchor="w", pady=(0, int(8 * S)))
        reread.bind("<Button-1>", lambda e: self._reload_opencode())

        # provider / model
        row = tk.Frame(body, bg=BG)
        row.pack(fill="x", pady=(int(2 * S), int(6 * S)))
        col1 = tk.Frame(row, bg=BG)
        col1.pack(side="left", fill="x", expand=True, padx=(0, int(8 * S)))
        col2 = tk.Frame(row, bg=BG)
        col2.pack(side="left", fill="x", expand=True, padx=(int(8 * S), 0))
        tk.Label(col1, text="服务提供方", bg=BG, fg=MUTED, font=self.fonts.small).pack(anchor="w")
        self.provider_var = tk.StringVar(value=self.cfg.get("api", {}).get("provider") or "")
        self.provider_cb = ttk.Combobox(
            col1, textvariable=self.provider_var, state="readonly",
            style="Dark.TCombobox", font=self.fonts.ui, values=[],
        )
        self.provider_cb.pack(fill="x", pady=(int(3 * S), 0))
        self.provider_cb.bind("<<ComboboxSelected>>", lambda e: self._on_provider_change())
        tk.Label(col2, text="模型", bg=BG, fg=MUTED, font=self.fonts.small).pack(anchor="w")
        self.model_var = tk.StringVar(value=self.cfg.get("api", {}).get("model") or "")
        self.model_cb = ttk.Combobox(
            col2, textvariable=self.model_var, state="readonly",
            style="Dark.TCombobox", font=self.fonts.ui, values=[],
        )
        self.model_cb.pack(fill="x", pady=(int(3 * S), 0))
        self.model_cb.bind("<<ComboboxSelected>>", lambda e: self._refresh_preview())

        self.base_var = tk.StringVar(value=self.cfg.get("api", {}).get("base_url") or "")
        self._labeled_entry(body, "API 地址（Base URL）", self.base_var)
        self._key_placeholder = "由 OpenCode 提供（无需填写）"
        self._manual_key = self.cfg.get("api", {}).get("api_key") or ""
        self._last_mode = self.mode_var.get()
        self.key_var = tk.StringVar(value=self._manual_key)
        key_row = tk.Frame(body, bg=BG)
        key_row.pack(fill="x", pady=(0, int(4 * S)))
        tk.Label(key_row, text="API Key", bg=BG, fg=MUTED, font=self.fonts.small).pack(anchor="w")
        key_inner = tk.Frame(key_row, bg=BG)
        key_inner.pack(fill="x", pady=(int(3 * S), 0))
        self.key_entry = tk.Entry(
            key_inner, textvariable=self.key_var, show="•", bg=PANEL_2, fg=TEXT,
            insertbackground=TEXT, relief="flat", highlightthickness=1,
            highlightbackground=BORDER, highlightcolor=theme.ACCENT_DIM,
            disabledbackground=PANEL, disabledforeground=FAINT, font=self.fonts.ui,
        )
        self.key_entry.pack(side="left", fill="x", expand=True, ipady=int(4 * S))
        self.show_key_var = tk.BooleanVar(value=False)
        tk.Checkbutton(
            key_inner, text="显示", variable=self.show_key_var, command=self._toggle_key_show,
            bg=BG, fg=MUTED, font=self.fonts.small, selectcolor=PANEL_2,
            activebackground=BG, activeforeground=TEXT, highlightthickness=0, bd=0,
        ).pack(side="left", padx=(int(8 * S), 0))

        test_row = tk.Frame(body, bg=BG)
        test_row.pack(fill="x", pady=(int(4 * S), int(2 * S)))
        self.test_btn = tk.Label(test_row, text="测试连接", bg=PANEL_2, fg=TEXT,
                                 font=self.fonts.small, padx=int(10 * S), pady=int(4 * S),
                                 cursor="hand2")
        self.test_btn.pack(side="left")
        self.test_btn.bind("<Button-1>", lambda e: self._test_connection())
        self.test_label = tk.Label(test_row, text="", bg=BG, fg=FAINT, font=self.fonts.small,
                                   anchor="w", justify="left", wraplength=int(400 * S))
        self.test_label.pack(side="left", padx=(int(10 * S), 0), fill="x", expand=True)

        # -------- 解释方式 --------
        self._section(body, "解释方式")
        tk.Label(body, text="系统提示词", bg=BG, fg=MUTED, font=self.fonts.small).pack(anchor="w")
        prompt_wrap = tk.Frame(body, bg=BORDER, padx=1, pady=1)
        prompt_wrap.pack(fill="x", pady=(int(3 * S), int(6 * S)))
        self.prompt_text = tk.Text(
            prompt_wrap, height=5, bg=PANEL_2, fg=TEXT, font=self.fonts.ui,
            relief="flat", bd=0, highlightthickness=0, wrap="word",
            insertbackground=TEXT, padx=int(8 * S), pady=int(6 * S),
            selectbackground="#3d4d78",
        )
        self.prompt_text.pack(fill="x")
        self.prompt_text.insert("1.0", self.cfg.get("prompt") or cfgmod.DEFAULT_PROMPT)

        small_row = tk.Frame(body, bg=BG)
        small_row.pack(fill="x", pady=(int(2 * S), 0))
        tk.Label(small_row, text="选中的文字最多解释", bg=BG, fg=MUTED,
                 font=self.fonts.small).pack(side="left")
        self.maxchars_var = tk.StringVar(value=str((self.cfg.get("trigger") or {}).get("max_chars", 6000)))
        tk.Spinbox(
            small_row, from_=200, to=50000, increment=500, width=7, textvariable=self.maxchars_var,
            bg=PANEL_2, fg=TEXT, buttonbackground=PANEL_2, relief="flat", bd=0,
            highlightthickness=1, highlightbackground=BORDER, font=self.fonts.small,
            insertbackground=TEXT,
        ).pack(side="left", padx=(int(6 * S), int(6 * S)))
        tk.Label(small_row, text="字，超出部分会截断", bg=BG, fg=FAINT,
                 font=self.fonts.small).pack(side="left")

        # -------- 触发方式 --------
        self._section(body, "触发与行为")
        trig = self.cfg.get("trigger") or {}
        self.drag_var = tk.BooleanVar(value=bool(trig.get("drag", False)))
        self.dbl_var = tk.BooleanVar(value=bool(trig.get("double_click", False)))
        self.restore_var = tk.BooleanVar(value=bool(trig.get("restore_clipboard", True)))
        self.autostart_var = tk.BooleanVar(value=cfgmod.is_autostart())
        checks = tk.Frame(body, bg=BG)
        checks.pack(fill="x", pady=(int(2 * S), int(4 * S)))
        for var, text in ((self.drag_var, "拖拽划词"), (self.dbl_var, "双击选词"),
                          (self.restore_var, "捕获后恢复原剪贴板")):
            tk.Checkbutton(
                checks, text=text, variable=var, bg=BG, fg=TEXT, font=self.fonts.ui,
                selectcolor=PANEL_2, activebackground=BG, activeforeground=TEXT,
                highlightthickness=0, bd=0,
            ).pack(side="left", padx=(0, int(18 * S)))

        row2 = tk.Frame(body, bg=BG)
        row2.pack(fill="x", pady=(int(2 * S), int(4 * S)))
        tk.Label(row2, text="选中后等待", bg=BG, fg=MUTED, font=self.fonts.small).pack(side="left")
        self.delay_var = tk.StringVar(value=str(trig.get("copy_delay_ms", 60)))
        tk.Spinbox(
            row2, from_=0, to=1000, increment=20, width=5, textvariable=self.delay_var,
            bg=PANEL_2, fg=TEXT, buttonbackground=PANEL_2, relief="flat", bd=0,
            highlightthickness=1, highlightbackground=BORDER, font=self.fonts.small,
            insertbackground=TEXT,
        ).pack(side="left", padx=int(6 * S))
        tk.Label(row2, text="毫秒后发送复制（应用卡顿时可调大）", bg=BG, fg=FAINT,
                 font=self.fonts.small).pack(side="left")

        tk.Checkbutton(
            body, text="开机自动启动", variable=self.autostart_var, bg=BG, fg=TEXT,
            font=self.fonts.ui, selectcolor=PANEL_2, activebackground=BG,
            activeforeground=TEXT, highlightthickness=0, bd=0,
        ).pack(anchor="w", pady=(int(2 * S), int(4 * S)))

        # -------- 快捷键 --------
        self._section(body, "快捷键")
        tk.Label(body, text="点进输入框后直接按组合键即可录制；F1-F24 可单独使用，其他按键需搭配 Ctrl / Alt / Shift / Win。",
                 bg=BG, fg=FAINT, font=self.fonts.small, anchor="w", justify="left",
                 wraplength=int(520 * S)).pack(fill="x", pady=(0, int(6 * S)))
        stored_hk = hotkeymod.from_config(self.cfg)
        self.hotkey_vars: dict[str, tk.StringVar] = {}
        hk_grid = tk.Frame(body, bg=BG)
        hk_grid.pack(fill="x", pady=(0, int(4 * S)))
        hk_rows = (
            ("explain_selection", "解释选中的文字"),
            ("explain_clipboard", "解释剪贴板"),
            ("open_settings", "打开设置"),
        )
        for i, (action, label) in enumerate(hk_rows):
            tk.Label(hk_grid, text=label, bg=BG, fg=MUTED, font=self.fonts.small,
                     anchor="w").grid(row=i, column=0, sticky="w",
                                      pady=(0, int(5 * S)))
            var = tk.StringVar(value=stored_hk.get(action, ""))
            self.hotkey_vars[action] = var
            entry = HotkeyEntry(
                hk_grid, var=var,
                suspend=getattr(getattr(self.app, "tray", None), "suspend_hotkeys", None),
                resume=getattr(getattr(self.app, "tray", None), "reload_hotkeys", None),
                bg=PANEL_2, fg=TEXT, insertbackground=TEXT, relief="flat",
                highlightthickness=1, highlightbackground=BORDER,
                highlightcolor=theme.ACCENT_DIM, font=self.fonts.ui, width=18,
                justify="center",
            )
            entry.grid(row=i, column=1, sticky="w", padx=(int(10 * S), int(8 * S)),
                       pady=(0, int(5 * S)), ipady=int(3 * S))
            reset = tk.Label(hk_grid, text="恢复默认", bg=BG, fg=ACCENT,
                             font=self.fonts.small, cursor="hand2")
            reset.grid(row=i, column=2, sticky="w", pady=(0, int(5 * S)))
            reset.bind("<Button-1>",
                       lambda e, a=action, v=var, en=entry: self._reset_hotkey(a, v, en))
        hk_grid.columnconfigure(1, weight=1)
        if platform_util.IS_LINUX:
            mode = getattr(getattr(self.app, "tray", None), "mode", "")
            if mode == "gnome":
                hk_hint = ("Wayland 下快捷键由 GNOME 托管，保存后会写入"
                           "「系统设置 → 键盘 → 自定义快捷键」，可自行查看或调整。")
            elif mode == "unsupported":
                hk_hint = ("当前桌面不支持自动注册全局快捷键。可在系统设置的自定义快捷键里"
                           "把命令设为「划词助手可执行文件 --explain-selection」等。")
            else:
                hk_hint = "X11 下快捷键全局生效；点进输入框直接按组合键即可修改。"
            tk.Label(body, text=hk_hint, bg=BG, fg=FAINT, font=self.fonts.small,
                     anchor="w", justify="left",
                     wraplength=int(520 * S)).pack(fill="x", pady=(int(2 * S), 0))

        # -------- 公式、图片与历史 --------        self._section(body, "公式、图片与历史")
        ui_cfg = self.cfg.get("ui") or {}
        image_cfg = self.cfg.get("image") or {}
        hist_cfg = self.cfg.get("history") or {}

        self.math_var = tk.BooleanVar(value=bool(ui_cfg.get("math", True)))
        tk.Checkbutton(
            body, text="渲染 LaTeX 公式（$…$ 行内、$$…$$ 独立成块）",
            variable=self.math_var, bg=BG, fg=TEXT, font=self.fonts.ui,
            selectcolor=PANEL_2, activebackground=BG, activeforeground=TEXT,
            highlightthickness=0, bd=0,
        ).pack(anchor="w", pady=(int(2 * S), int(2 * S)))

        card_row = tk.Frame(body, bg=BG)
        card_row.pack(fill="x", pady=(int(4 * S), int(2 * S)))
        tk.Label(card_row, text="图片卡片宽度", bg=BG, fg=MUTED,
                 font=self.fonts.small).pack(side="left")
        self.card_width_var = tk.StringVar(value=str(ui_cfg.get("card_width", 820)))
        tk.Spinbox(
            card_row, from_=560, to=1200, increment=40, width=7,
            textvariable=self.card_width_var, bg=PANEL_2, fg=TEXT,
            buttonbackground=PANEL_2, relief="flat", bd=0,
            highlightthickness=1, highlightbackground=BORDER, font=self.fonts.small,
            insertbackground=TEXT,
        ).pack(side="left", padx=(int(6 * S), int(6 * S)))
        tk.Label(card_row, text="像素，越大越清晰（导出 PNG 用）", bg=BG, fg=FAINT,
                 font=self.fonts.small).pack(side="left")

        img_row = tk.Frame(body, bg=BG)
        img_row.pack(fill="x", pady=(int(6 * S), int(2 * S)))
        img_col1 = tk.Frame(img_row, bg=BG)
        img_col1.pack(side="left", fill="x", expand=True, padx=(0, int(8 * S)))
        img_col2 = tk.Frame(img_row, bg=BG)
        img_col2.pack(side="left", fill="x", expand=True, padx=(int(8 * S), 0))
        tk.Label(img_col1, text="AI 示意图模型（留空自动挑选）", bg=BG, fg=MUTED,
                 font=self.fonts.small).pack(anchor="w")
        self.image_model_var = tk.StringVar(value=image_cfg.get("model") or "")
        self.image_model_entry = tk.Entry(
            img_col1, textvariable=self.image_model_var, bg=PANEL_2, fg=TEXT,
            insertbackground=TEXT, relief="flat", highlightthickness=1,
            highlightbackground=BORDER, highlightcolor=theme.ACCENT_DIM,
            font=self.fonts.ui,
        )
        self.image_model_entry.pack(fill="x", pady=(int(3 * S), 0), ipady=int(4 * S))
        self.image_model_entry.bind("<KeyRelease>", lambda e: self._update_image_hint())
        tk.Label(img_col2, text="图片尺寸", bg=BG, fg=MUTED,
                 font=self.fonts.small).pack(anchor="w")
        self.image_size_var = tk.StringVar(value=image_cfg.get("size") or "1024x1024")
        self.image_size_cb = ttk.Combobox(
            img_col2, textvariable=self.image_size_var,
            values=["1024x1024", "1024x1792", "1792x1024", "512x512",
                    "768x768", "1536x1024", "1024x1536"],
            style="Dark.TCombobox", font=self.fonts.ui,
        )
        self.image_size_cb.pack(fill="x", pady=(int(3 * S), 0))

        self.image_hint = tk.Label(
            body, text="", bg=BG, fg=FAINT, font=self.fonts.small, anchor="w",
            justify="left", wraplength=int(520 * S),
        )
        self.image_hint.pack(fill="x", pady=(int(4 * S), 0))
        self._update_image_hint()

        self.image_open_var = tk.BooleanVar(value=bool(image_cfg.get("open_after", True)))
        self.history_enabled_var = tk.BooleanVar(value=bool(hist_cfg.get("enabled", True)))
        flag_row = tk.Frame(body, bg=BG)
        flag_row.pack(fill="x", pady=(int(6 * S), int(2 * S)))
        tk.Checkbutton(
            flag_row, text="生成示意图后自动打开", variable=self.image_open_var,
            bg=BG, fg=TEXT, font=self.fonts.ui, selectcolor=PANEL_2,
            activebackground=BG, activeforeground=TEXT, highlightthickness=0, bd=0,
        ).pack(side="left", padx=(0, int(18 * S)))
        tk.Checkbutton(
            flag_row, text="保存解释历史", variable=self.history_enabled_var,
            bg=BG, fg=TEXT, font=self.fonts.ui, selectcolor=PANEL_2,
            activebackground=BG, activeforeground=TEXT, highlightthickness=0, bd=0,
        ).pack(side="left")

        hist_row = tk.Frame(body, bg=BG)
        hist_row.pack(fill="x", pady=(int(4 * S), int(2 * S)))
        tk.Label(hist_row, text="历史最多保留", bg=BG, fg=MUTED,
                 font=self.fonts.small).pack(side="left")
        self.history_max_var = tk.StringVar(value=str(hist_cfg.get("max_items", 200)))
        tk.Spinbox(
            hist_row, from_=20, to=5000, increment=50, width=7,
            textvariable=self.history_max_var, bg=PANEL_2, fg=TEXT,
            buttonbackground=PANEL_2, relief="flat", bd=0,
            highlightthickness=1, highlightbackground=BORDER, font=self.fonts.small,
            insertbackground=TEXT,
        ).pack(side="left", padx=(int(6 * S), int(6 * S)))
        tk.Label(hist_row, text="条，超出后自动删除最旧的", bg=BG, fg=FAINT,
                 font=self.fonts.small).pack(side="left")
        hist_hint = ("历史记录保存在本机配置目录，可点下方「历史记录」查看和继续追问。"
                     if platform_util.IS_LINUX else
                     "历史记录保存在本机配置目录，可在托盘菜单「历史记录…」中查看和继续追问。")
        tk.Label(
            body, text=hist_hint,
            bg=BG, fg=FAINT, font=self.fonts.small, anchor="w", justify="left",
            wraplength=int(520 * S),
        ).pack(fill="x", pady=(int(3 * S), 0))

        # -------- 底部按钮 --------
        footer = tk.Frame(win, bg=BG, padx=int(20 * S), pady=int(12 * S))
        footer.pack(fill="x")
        hint = ("快捷键可在上方「快捷键」区自定义" if not platform_util.IS_LINUX
                else "Linux 版没有托盘图标，这里可以暂停、看历史或退出")
        tk.Label(footer, text=hint, bg=BG,
                 fg="#565d70", font=self.fonts.small).pack(side="left")
        save_btn = tk.Label(footer, text="保存并应用", bg=ACCENT, fg="#10131b",
                            font=self.fonts.ui, padx=int(16 * S), pady=int(6 * S),
                            cursor="hand2")
        save_btn.pack(side="right")
        save_btn.bind("<Button-1>", lambda e: self._save())
        cancel_btn = tk.Label(footer, text="取消", bg=PANEL_2, fg=TEXT, font=self.fonts.ui,
                              padx=int(14 * S), pady=int(6 * S), cursor="hand2")
        cancel_btn.pack(side="right", padx=(0, int(8 * S)))
        cancel_btn.bind("<Button-1>", lambda e: self.close())

        if platform_util.IS_LINUX:
            self._pause_btn = self._footer_button(
                footer, "暂停划词", self._toggle_capture, side="right")
            self._footer_button(footer, "历史记录", self._open_history, side="right")
            self._footer_button(footer, "退出", self._quit_app, side="right")

        self._setup_ttk()
        self._reload_provider_values()

    # ------------------------------------------------------------------ #
    def _setup_ttk(self) -> None:
        style = ttk.Style(self.win)
        try:
            style.theme_use("clam")
        except Exception:
            pass
        style.configure("Dark.TCombobox", fieldbackground=PANEL_2, background=PANEL_2,
                        foreground=TEXT, arrowcolor=MUTED, bordercolor=BORDER,
                        lightcolor=PANEL_2, darkcolor=PANEL_2, padding=4)
        style.map("Dark.TCombobox",
                  fieldbackground=[("readonly", PANEL_2), ("disabled", PANEL)],
                  foreground=[("readonly", TEXT), ("disabled", FAINT)],
                  selectbackground=[("readonly", PANEL_2)],
                  selectforeground=[("readonly", TEXT)],
                  arrowcolor=[("disabled", "#4a5062")],
                  background=[("active", PANEL_2)])
        self.win.option_add("*TCombobox*Listbox.background", PANEL_2)
        self.win.option_add("*TCombobox*Listbox.foreground", TEXT)
        self.win.option_add("*TCombobox*Listbox.selectBackground", ACCENT)
        self.win.option_add("*TCombobox*Listbox.selectForeground", "#10131b")
        self.win.option_add("*TCombobox*Listbox.font", self.fonts.ui)

    def _section(self, parent: tk.Widget, title: str) -> None:
        S = self.S
        wrap = tk.Frame(parent, bg=BG)
        wrap.pack(fill="x", pady=(int(14 * S), int(2 * S)))
        tk.Label(wrap, text=title, bg=BG, fg=TEAL, font=self.fonts.bold).pack(side="left")
        tk.Frame(wrap, bg="#2c3140", height=1).pack(side="left", fill="x", expand=True,
                                                      padx=(int(8 * S), 0), pady=(int(6 * S), 0))

    def _footer_button(self, parent: tk.Widget, text: str, command,
                       side: str = "right") -> tk.Label:
        S = self.S
        btn = tk.Label(parent, text=text, bg=PANEL_2, fg=TEXT, font=self.fonts.small,
                       padx=int(10 * S), pady=int(6 * S), cursor="hand2")
        btn.pack(side=side, padx=(0, int(6 * S)))
        btn.bind("<Button-1>", lambda e: command())
        return btn

    def _toggle_capture(self) -> None:
        try:
            self.app.toggle_capture()
        except Exception:
            pass
        self._refresh_pause_button()

    def _refresh_pause_button(self) -> None:
        if self._pause_btn is None:
            return
        try:
            self._pause_btn.configure(
                text="暂停划词" if self.app.capture_enabled else "启用划词")
        except Exception:
            pass

    def _open_history(self) -> None:
        try:
            self.app.open_history()
        except Exception:
            pass

    def _quit_app(self) -> None:
        try:
            self.app.quit()
        except Exception:
            pass

    def _labeled_entry(self, parent: tk.Widget, label: str, var: tk.StringVar) -> tk.Entry:
        S = self.S
        tk.Label(parent, text=label, bg=BG, fg=MUTED, font=self.fonts.small).pack(anchor="w")
        entry = tk.Entry(
            parent, textvariable=var, bg=PANEL_2, fg=TEXT, insertbackground=TEXT,
            relief="flat", highlightthickness=1, highlightbackground=BORDER,
            highlightcolor=theme.ACCENT_DIM, disabledbackground=PANEL,
            disabledforeground=FAINT, font=self.fonts.ui,
        )
        entry.pack(fill="x", pady=(int(3 * S), int(6 * S)), ipady=int(4 * S))
        if label.startswith("API 地址"):
            self.base_entry = entry
        return entry

    # ------------------------------------------------------------------ #
    def _reload_provider_values(self) -> None:
        ids = list(self.providers.keys())
        self.provider_cb.configure(values=ids)
        api = self.cfg.get("api") or {}
        pid = api.get("provider") or ""
        if pid not in self.providers:
            pid, mid = cfgmod.default_model_for(self.providers, self.default_model)
            if not pid and ids:
                pid = ids[0]
                mid = (self.providers[pid].get("models") or [""])[0]
            self.provider_var.set(pid)
            if mid:
                self.model_var.set(mid)
        else:
            self.provider_var.set(pid)
        self._on_provider_change(keep_model=True)

    def _update_image_hint(self) -> None:
        if not hasattr(self, "image_hint"):
            return
        try:
            model = self.image_model_var.get().strip()
        except Exception:
            model = ""
        if model:
            text = f"当前使用：{model}。调用 /images/generations；接口不支持时会给出提示。"
        else:
            guess = cfgmod.guess_image_model(self.provider_var.get() or "")
            text = (f"留空则自动挑选：{guess or '未检测到可用模型'}。"
                    "本地图片卡片不依赖图片模型，始终可用。")
        self.image_hint.configure(text=text)

    def _on_provider_change(self, keep_model: bool = False) -> None:
        pid = self.provider_var.get()
        pdata = self.providers.get(pid) or {}
        models = list(pdata.get("models") or [])
        self.model_cb.configure(values=models)
        mid = self.model_var.get()
        if not keep_model or mid not in models:
            if mid not in models:
                for want in ("deepseek-flash-2", "deepseek-v4-flash-ascend",
                             "deepseek-flash", "deepseek-v4-flash-ascend1"):
                    if want in models:
                        mid = want
                        break
                else:
                    if models:
                        mid = models[0]
            self.model_var.set(mid)
        self._refresh_mode_state()
        self._update_image_hint()

    def _reload_opencode(self) -> None:
        self.providers, self.default_model, self.used_files = cfgmod.read_opencode_providers()
        self._reload_provider_values()
        self._refresh_preview()

    def _opencode_info_text(self) -> str:
        if self.used_files:
            src = str(self.used_files[0])
            if len(src) > 70:
                src = src[:30] + "…" + src[-36:]
        else:
            src = "未找到 OpenCode 配置文件"
        pid = self.provider_var.get()
        pdata = self.providers.get(pid) or {}
        name = pdata.get("name") or pid or "—"
        base = pdata.get("base_url") or "—"
        return f"来源：{src}\n服务：{name} · {base}"

    def _refresh_mode_state(self) -> None:
        mode = self.mode_var.get()
        opencode = mode == "opencode"
        # 切离手动模式时，记住用户填过的 Key
        if self._last_mode == "manual" and mode != "manual":
            current = self.key_var.get().strip()
            if current and current != self._key_placeholder:
                self._manual_key = current
        self._last_mode = mode
        state = "disabled" if opencode else "normal"
        self.base_entry.configure(state=state)
        self.provider_cb.configure(state="readonly" if opencode else "disabled")
        self.model_cb.configure(state="readonly" if opencode else "normal")
        if opencode:
            self.source_label.configure(text=self._opencode_info_text(), fg=FAINT)
            try:
                api = cfgmod.resolve_api(self._candidate_cfg())
                self.base_var.set(api["base_url"])
                self.key_var.set(self._key_placeholder)
                self.key_entry.configure(state="disabled", show="",
                                         disabledforeground=FAINT)
            except Exception as exc:
                self.source_label.configure(text=str(exc), fg=ERROR)
                self.base_var.set("")
                self.key_var.set("")
                self.key_entry.configure(state="disabled", show="",
                                         disabledforeground=FAINT)
            self.show_key_var.set(False)
        else:
            self.source_label.configure(text="手动填写任意 OpenAI 兼容接口（/v1/chat/completions）。")
            self.key_var.set(self._manual_key)
            self.key_entry.configure(state="normal",
                                     show="" if self.show_key_var.get() else "•")

    def _refresh_preview(self) -> None:
        if self.mode_var.get() != "opencode":
            return
        try:
            api = cfgmod.resolve_api(self._candidate_cfg())
            self.source_label.configure(text=self._opencode_info_text(), fg=FAINT)
        except Exception as exc:
            self.source_label.configure(text=str(exc), fg=ERROR)

    def _candidate_cfg(self) -> dict:
        cfg = copy.deepcopy(self.app.cfg)
        api = cfg.setdefault("api", {})
        api["mode"] = self.mode_var.get()
        if api["mode"] == "opencode":
            api["provider"] = self.provider_var.get()
            api["model"] = self.model_var.get()
        else:
            api["base_url"] = self.base_var.get().strip()
            api["model"] = self.model_var.get().strip()
            key = self.key_var.get().strip()
            api["api_key"] = "" if key == self._key_placeholder else key
        trig = cfg.setdefault("trigger", {})
        trig["drag"] = bool(self.drag_var.get())
        trig["double_click"] = bool(self.dbl_var.get())
        trig["restore_clipboard"] = bool(self.restore_var.get())
        try:
            trig["copy_delay_ms"] = max(0, min(1000, int(float(self.delay_var.get()))))
        except Exception:
            trig["copy_delay_ms"] = 60
        try:
            trig["max_chars"] = max(200, min(50000, int(float(self.maxchars_var.get()))))
        except Exception:
            trig["max_chars"] = 6000
        prompt = self.prompt_text.get("1.0", "end-1c").strip()
        cfg["prompt"] = prompt or cfgmod.DEFAULT_PROMPT
        ui = cfg.setdefault("ui", {})
        ui["math"] = bool(self.math_var.get())
        try:
            ui["card_width"] = max(560, min(1200, int(float(self.card_width_var.get()))))
        except Exception:
            ui["card_width"] = 820
        image = cfg.setdefault("image", {})
        image["model"] = self.image_model_var.get().strip()
        image["size"] = (self.image_size_var.get().strip().lower()
                         .replace("×", "x").replace(" ", "")) or "1024x1024"
        image["open_after"] = bool(self.image_open_var.get())
        hist = cfg.setdefault("history", {})
        hist["enabled"] = bool(self.history_enabled_var.get())
        try:
            hist["max_items"] = max(20, min(5000, int(float(self.history_max_var.get()))))
        except Exception:
            hist["max_items"] = 200
        return cfg

    def _toggle_key_show(self) -> None:
        try:
            if self.key_entry.cget("state") == "disabled":
                return
            self.key_entry.configure(show="" if self.show_key_var.get() else "•")
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    def _test_connection(self) -> None:
        if self._testing:
            return
        try:
            cfg = self._candidate_cfg()
            api = cfgmod.resolve_api(cfg)
        except Exception as exc:
            self.test_label.configure(text=str(exc), fg=ERROR)
            return
        self._testing = True
        self.test_btn.configure(text="测试中…", bg=PANEL, fg=FAINT)
        self.test_label.configure(text=f"正在请求 {api['model']} …", fg=FAINT)

        def worker():
            try:
                result = ai.test_connection(api)
                self._test_queue.put(("ok", result, api))
            except Exception as exc:
                self._test_queue.put(("err", str(exc), api))

        threading.Thread(target=worker, daemon=True).start()

    def _poll_test_queue(self) -> None:
        if self.win is None:
            return
        try:
            while True:
                kind, payload, api = self._test_queue.get_nowait()
                self._testing = False
                try:
                    self.test_btn.configure(text="测试连接", bg=PANEL_2, fg=TEXT)
                except Exception:
                    pass
                if kind == "ok":
                    self.test_label.configure(
                        text=f"连接成功 · {api['model']} · {payload['latency']:.1f}s",
                        fg=TEAL)
                else:
                    self.test_label.configure(text=str(payload), fg=ERROR)
        except queue.Empty:
            pass
        try:
            self.win.after(120, self._poll_test_queue)
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    def _reset_hotkey(self, action: str, var: tk.StringVar, entry: "HotkeyEntry") -> None:
        value = hotkeymod.DEFAULTS[action]
        var.set(value)
        entry._last_valid = value

    def _collect_hotkeys(self) -> tuple[dict, str]:
        values: dict[str, str] = {}
        labels = {
            "explain_selection": "解释选中的文字",
            "explain_clipboard": "解释剪贴板",
            "open_settings": "打开设置",
        }
        for action, var in self.hotkey_vars.items():
            raw = var.get()
            normalized = hotkeymod.normalize(raw)
            if not normalized or "…" in raw:
                return {}, f"「{labels[action]}」的快捷键无效：{raw or '空'}。请点进输入框重新按组合键。"
            values[action] = normalized
        seen: dict[str, str] = {}
        for action, value in values.items():
            key = value.upper()
            if key in seen:
                return {}, (f"「{labels[seen[key]]}」和「{labels[action]}」都设置成了 {value}，"
                            "请改成不同的组合键。")
            seen[key] = action
        return values, ""

    def _save(self) -> None:
        hotkeys, err = self._collect_hotkeys()
        if err:
            messagebox.showerror("快捷键设置有误", err, parent=self.win)
            return
        cfg = self._candidate_cfg()
        cfg["hotkey"] = hotkeys
        try:
            cfgmod.resolve_api(cfg)
        except Exception as exc:
            messagebox.showerror("配置不完整", str(exc), parent=self.win)
            return
        try:
            cfgmod.set_autostart(bool(self.autostart_var.get()))
        except Exception:
            pass
        self.app.apply_new_config(cfg)
        failed = list(getattr(getattr(self.app, "tray", None), "last_failures", []) or [])
        if failed:
            messagebox.showwarning(
                "部分快捷键不可用",
                "以下快捷键已被其他程序占用，暂时无法全局生效：\n\n"
                + "\n".join(f"· {item}" for item in failed)
                + "\n\n可以在设置里换一个组合键。",
                parent=self.win,
            )
        self.close()

    def close(self) -> None:
        if self.win is not None:
            try:
                self.win.destroy()
            except Exception:
                pass
            self.win = None
        # 关闭窗口时确保快捷键恢复注册（录制期间曾被暂停）
        try:
            tray = getattr(self.app, "tray", None)
            if tray is not None:
                tray.reload_hotkeys()
        except Exception:
            pass
