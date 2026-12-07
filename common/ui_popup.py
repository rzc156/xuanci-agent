# -*- coding: utf-8 -*-
"""划词解释浮窗。"""
from __future__ import annotations

import time
import tkinter as tk

import mathview
import theme
from theme import (ACCENT, BG, BORDER, CHIP_BG, ERROR, FAINT, MUTED, PANEL,
                   PANEL_2, TEXT)
from config import APP_TITLE


def _hover(widget: tk.Widget, normal_bg: str, hover_bg: str, normal_fg: str | None = None,
           hover_fg: str | None = None):
    def enter(_):
        try:
            widget.configure(bg=hover_bg)
            if hover_fg:
                widget.configure(fg=hover_fg)
        except Exception:
            pass

    def leave(_):
        try:
            widget.configure(bg=normal_bg)
            if normal_fg:
                widget.configure(fg=normal_fg)
        except Exception:
            pass

    widget.bind("<Enter>", enter)
    widget.bind("<Leave>", leave)


class PopupWindow:
    def __init__(self, app):
        self.app = app
        self.root = app.root
        self.S = app.scale
        self.fonts = app.fonts
        self.cfg = app.cfg
        self.transcript: list[dict] = []
        self.raw_answer = ""
        self.selection_text = ""
        self.streaming = False
        self.reason_chars = 0
        self.visible = False
        self.pinned = False
        self._force_scroll = False
        self._render_job = None
        self._tick_job = None
        self._hint_job = None
        self._t0 = 0.0
        self._model_label = ""
        self._drag_off = (0, 0)
        self._resize_start = None
        self._placeholder = "继续追问…"
        self._build()

    # ------------------------------------------------------------------ #
    def _build(self) -> None:
        S = self.S
        win = tk.Toplevel(self.root)
        self.win = win
        win.withdraw()
        win.overrideredirect(True)
        win.attributes("-topmost", True)
        win.configure(bg=BORDER)
        try:
            win.attributes("-alpha", 0.0)
        except Exception:
            pass

        outer = tk.Frame(win, bg=BORDER)
        outer.pack(fill="both", expand=True)
        inner = tk.Frame(outer, bg=BG)
        inner.pack(fill="both", expand=True, padx=1, pady=1)

        # 顶部装饰线
        tk.Frame(inner, bg=ACCENT, height=max(1, int(2 * S))).pack(fill="x")

        # ---------------- 标题栏 ----------------
        header = tk.Frame(inner, bg=BG, padx=int(12 * S), pady=int(8 * S))
        header.pack(fill="x")
        self._header = header
        icon = tk.Label(header, text="✦", bg=BG, fg=ACCENT, font=self.fonts.title)
        icon.pack(side="left")
        title = tk.Label(header, text="划词解释", bg=BG, fg=TEXT, font=self.fonts.title,
                         padx=int(6 * S))
        title.pack(side="left")
        self.model_chip = tk.Label(header, text="", bg=CHIP_BG, fg=MUTED,
                                   font=self.fonts.small, padx=int(7 * S), pady=int(2 * S))
        self.model_chip.pack(side="left", padx=int(2 * S))

        close_btn = tk.Label(header, text="✕", bg=BG, fg=MUTED, font=self.fonts.ui,
                             padx=int(6 * S), pady=int(2 * S), cursor="hand2")
        close_btn.pack(side="right")
        close_btn.bind("<Button-1>", lambda e: self.hide())
        _hover(close_btn, BG, "#3a2b31", MUTED, "#ff9d9d")

        self.pin_btn = tk.Label(header, text="固定", bg=BG, fg=MUTED,
                                font=self.fonts.small, padx=int(6 * S),
                                pady=int(2 * S), cursor="hand2")
        self.pin_btn.pack(side="right")
        self.pin_btn.bind("<Button-1>", lambda e: self._toggle_pin())
        self.pin_btn.bind("<Enter>", self._pin_hover_in)
        self.pin_btn.bind("<Leave>", self._pin_hover_out)

        menu_btn = tk.Label(header, text="⋯", bg=BG, fg=MUTED, font=self.fonts.title,
                            padx=int(6 * S), cursor="hand2")
        menu_btn.pack(side="right")
        menu_btn.bind("<Button-1>", lambda e: self._show_more_menu(menu_btn))
        _hover(menu_btn, BG, PANEL_2, MUTED, TEXT)

        self.copy_btn = tk.Label(header, text="复制", bg=BG, fg=MUTED, font=self.fonts.small,
                                 padx=int(6 * S), pady=int(2 * S), cursor="hand2")
        self.copy_btn.pack(side="right")
        self.copy_btn.bind("<Button-1>", lambda e: self.copy_answer())
        _hover(self.copy_btn, BG, PANEL_2, MUTED, TEXT)

        for drag_widget in (header, icon, title):
            drag_widget.bind("<ButtonPress-1>", self._drag_start)
            drag_widget.bind("<B1-Motion>", self._drag_move)

        # ---------------- 选中文字 ----------------
        snippet_wrap = tk.Frame(inner, bg=PANEL_2)
        snippet_wrap.pack(fill="x", padx=int(10 * S), pady=(0, int(2 * S)))
        tk.Frame(snippet_wrap, bg=ACCENT, width=max(1, int(2 * S))).pack(side="left", fill="y")
        self.snippet_label = tk.Label(
            snippet_wrap, text="", bg=PANEL_2, fg=MUTED, font=self.fonts.ui,
            anchor="w", justify="left", padx=int(8 * S), pady=int(6 * S),
            wraplength=int(420 * S),
        )
        self.snippet_label.pack(side="left", fill="x", expand=True)

        # ---------------- 答案区 ----------------
        answer_outer = tk.Frame(inner, bg=PANEL)
        answer_outer.pack(fill="both", expand=True, padx=int(10 * S), pady=(int(8 * S), 0))
        self.text = tk.Text(
            answer_outer, bg=PANEL, fg=TEXT, font=self.fonts.base,
            relief="flat", bd=0, highlightthickness=0, wrap="word",
            padx=int(12 * S), pady=int(9 * S), spacing2=int(1 * S),
            insertwidth=0, cursor="xterm", state="disabled", takefocus=True,
            selectbackground="#3d4d78", selectforeground="#ffffff",
            inactiveselectbackground="#33405f",
        )
        self.scroll = tk.Scrollbar(
            answer_outer, orient="vertical", command=self.text.yview,
            width=int(9 * S), bg=theme.SCROLL_BG, troughcolor=PANEL,
            activebackground=theme.SCROLL_THUMB, relief="flat", bd=0,
            highlightthickness=0, elementborderwidth=0,
        )
        self.text.configure(yscrollcommand=self.scroll.set)
        self.scroll.pack(side="right", fill="y")
        self.text.pack(side="left", fill="both", expand=True)
        theme.setup_markdown_tags(self.text, self.fonts)
        self.text.tag_bind("settingslink", "<Button-1>", lambda e: self.app.open_settings())
        self.text.bind("<Control-c>", self._on_copy_key)
        self.text.bind("<Control-C>", self._on_copy_key)
        self.text.bind("<Control-a>", self._select_all_text)
        self.text.bind("<Control-A>", self._select_all_text)
        self.text.bind("<Button-1>", lambda e: self.text.focus_set(), add="+")
        self.text.bind("<Button-3>", self._show_text_menu)
        self.math = mathview.MathRenderer(self.text, self.S, "#eef2ff")
        self.renderer = theme.MarkdownRenderer(self.text, self.fonts, self.math)

        # ---------------- 底部 ----------------
        tk.Frame(inner, bg=BORDER, height=1).pack(fill="x", padx=int(10 * S), pady=(int(8 * S), 0))
        footer = tk.Frame(inner, bg=BG, padx=int(12 * S), pady=int(8 * S))
        footer.pack(fill="x")
        entry_wrap = tk.Frame(footer, bg=PANEL_2, highlightthickness=1,
                              highlightbackground=BORDER, highlightcolor=theme.ACCENT_DIM)
        entry_wrap.pack(side="left", fill="x", expand=True)
        self.entry = tk.Entry(
            entry_wrap, bg=PANEL_2, fg=TEXT, font=self.fonts.ui, relief="flat", bd=0,
            insertbackground=TEXT, highlightthickness=0, selectbackground="#3d4d78",
        )
        self.entry.pack(fill="x", padx=int(8 * S), pady=int(6 * S))
        self.entry.insert(0, self._placeholder)
        self.entry.configure(fg=FAINT)
        self.entry.bind("<FocusIn>", self._entry_focus_in)
        self.entry.bind("<FocusOut>", self._entry_focus_out)
        self.entry.bind("<Return>", lambda e: self._send())
        send_btn = tk.Label(footer, text="发送", bg=ACCENT, fg="#10131b", font=self.fonts.ui,
                            padx=int(10 * S), pady=int(5 * S), cursor="hand2")
        send_btn.pack(side="right", padx=(int(8 * S), 0))
        send_btn.bind("<Button-1>", lambda e: self._send())
        _hover(send_btn, ACCENT, "#93aeff")

        status_row = tk.Frame(inner, bg=BG, padx=int(12 * S))
        status_row.pack(fill="x", pady=(0, int(8 * S)))
        self.status_label = tk.Label(status_row, text="就绪", bg=BG, fg=FAINT,
                                     font=self.fonts.small, anchor="w")
        self.status_label.pack(side="left")
        self.hint_label = tk.Label(status_row, text="点击外部关闭", bg=BG, fg="#565d70",
                                   font=self.fonts.small)
        self.hint_label.pack(side="right")

        grip = tk.Label(inner, text="◢", bg=BG, fg="#4a5062", font=self.fonts.small,
                        cursor=theme.resize_cursor())
        grip.place(relx=1.0, rely=1.0, anchor="se", x=-int(4 * S), y=-int(2 * S))
        grip.bind("<ButtonPress-1>", self._resize_start_ev)
        grip.bind("<B1-Motion>", self._resize_move)

        win.bind("<Escape>", lambda e: self.hide())
        win.bind("<Control-w>", lambda e: self.hide())

        self.entry.bind("<Escape>", lambda e: self.hide())
        self.text.bind("<Escape>", lambda e: self.hide())

        self._update_pin_ui()
        self._apply_geometry()

    # ------------------------------------------------------------------ #
    def _apply_geometry(self) -> None:
        S = self.S
        cfg_ui = self.cfg.get("ui") or {}
        w = int(cfg_ui.get("width", 480) * S)
        h = int(cfg_ui.get("height", 420) * S)
        w = max(int(360 * S), min(w, int(900 * S)))
        h = max(int(260 * S), min(h, int(900 * S)))
        self._w, self._h = w, h
        self.snippet_label.configure(wraplength=max(200, w - int(46 * S)))

    # ------------------------------------------------------------------ #
    # 显示 / 隐藏
    # ------------------------------------------------------------------ #
    def begin(self, selection: str, model_label: str) -> None:
        self.selection_text = selection
        self._model_label = model_label
        self.raw_answer = ""
        self.transcript = [{"role": "assistant", "content": ""}]
        self.streaming = True
        self.reason_chars = 0
        self._t0 = time.time()
        snippet = " ".join(selection.split())
        if len(snippet) > 160:
            snippet = snippet[:160] + "…"
        self.snippet_label.configure(text=snippet)
        label = model_label or ""
        if len(label) > 24:
            label = label[:23] + "…"
        self.model_chip.configure(text=label)
        self.copy_btn.configure(text="复制")
        self.status_label.configure(text="正在思考…", fg=FAINT)
        self.renderer.clear()
        self._entry_reset()
        self._start_tick()
        self._schedule_render()

    def show_history(self, selection: str, model_label: str, turns: list[dict],
                     raw_answer: str = "") -> None:
        """把历史记录放回浮窗，保留上下文以便继续追问。"""
        self.selection_text = selection
        self._model_label = model_label
        self.raw_answer = raw_answer or ""
        self.transcript = [dict(t) for t in (turns or [])]
        if not self.transcript:
            self.transcript = [{"role": "assistant", "content": self.raw_answer}]
        self.streaming = False
        self.reason_chars = 0
        snippet = " ".join((selection or "").split())
        if len(snippet) > 160:
            snippet = snippet[:160] + "…"
        self.snippet_label.configure(text=snippet)
        label = model_label or ""
        if len(label) > 24:
            label = label[:23] + "…"
        self.model_chip.configure(text=label)
        self.copy_btn.configure(text="复制")
        self.status_label.configure(text="来自历史记录 · 可以继续追问", fg=FAINT)
        self._entry_reset()
        self._do_render_now()

    def set_status(self, text: str, error: bool = False) -> None:
        try:
            self.status_label.configure(text=text, fg=ERROR if error else FAINT)
        except Exception:
            pass

    def show_at(self, x: int | None = None, y: int | None = None) -> None:
        if x is None or y is None:
            x, y = theme.cursor_pos()
        S = self.S
        wa_l, wa_t, wa_r, wa_b = theme.workarea_at(x, y)
        w, h = self._w, self._h
        w = min(w, max(int(320 * S), wa_r - wa_l - int(16 * S)))
        h = min(h, max(int(240 * S), wa_b - wa_t - int(16 * S)))
        margin = int(8 * S)
        px = x + int(20 * S)
        py = y + int(26 * S)
        if px + w > wa_r - margin:
            px = x - w - int(16 * S)
        if py + h > wa_b - margin:
            py = y - h - int(16 * S)
        px = theme.clamp(px, wa_l + margin, max(wa_l + margin, wa_r - w - margin))
        py = theme.clamp(py, wa_t + margin, max(wa_t + margin, wa_b - h - margin))
        self.win.geometry(f"{w}x{h}+{px}+{py}")
        self.visible = True
        try:
            self.win.attributes("-topmost", True)
            self.win.attributes("-alpha", 1.0)
        except Exception:
            pass
        theme.apply_round_corners(self.win)
        theme.show_no_activate(self.win)
        self.win.after(10, lambda: self._safe_topmost())

    def _safe_topmost(self) -> None:
        try:
            if self.visible:
                self.win.attributes("-topmost", True)
        except Exception:
            pass

    def hide(self) -> None:
        if not self.visible:
            return
        self.visible = False
        self.streaming = False
        self.pinned = False
        self._force_scroll = False
        self._update_pin_ui()
        self._cancel_jobs()
        self._save_size()
        try:
            self.win.withdraw()
        except Exception:
            pass
        self.app.on_popup_closed()

    def is_visible(self) -> bool:
        return self.visible

    def rect(self) -> tuple[int, int, int, int] | None:
        if not self.visible:
            return None
        try:
            x = self.win.winfo_rootx()
            y = self.win.winfo_rooty()
            return (x, y, x + self.win.winfo_width(), y + self.win.winfo_height())
        except Exception:
            return None

    def _save_size(self) -> None:
        try:
            S = max(self.S, 0.1)
            self.app.save_ui_size(int(self.win.winfo_width() / S),
                                  int(self.win.winfo_height() / S))
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    # 内容更新
    # ------------------------------------------------------------------ #
    def append_answer(self, delta: str) -> None:
        if not delta:
            return
        self.raw_answer += delta
        if self.transcript:
            self.transcript[-1]["content"] = self.raw_answer
        if self.streaming:
            self.status_label.configure(text="正在回答…", fg=FAINT)
        self._schedule_render()

    def finish_answer(self, elapsed: float) -> None:
        self.streaming = False
        self._stop_tick()
        if self.transcript:
            self.transcript[-1]["content"] = self.raw_answer
        self._do_render_now()
        if self.raw_answer.strip():
            self.status_label.configure(
                text=f"完成 · {elapsed:.1f}s · {len(self.raw_answer)} 字", fg=FAINT)
        else:
            self.status_label.configure(text="模型没有返回内容", fg=ERROR)

    def append_user(self, message: str) -> None:
        if self.transcript and self.transcript[-1].get("role") == "assistant" \
                and not (self.transcript[-1].get("content") or "").strip():
            self.transcript.pop()
        self.transcript.append({"role": "user", "content": message})
        self.transcript.append({"role": "assistant", "content": ""})
        self.raw_answer = ""
        self.streaming = True
        self.reason_chars = 0
        self._t0 = time.time()
        self._force_scroll = True
        self.status_label.configure(text="正在思考…", fg=FAINT)
        self._start_tick()
        self._schedule_render()

    def note_reason(self, chars: int) -> None:
        if not self.streaming or chars <= self.reason_chars:
            return
        self.reason_chars = chars
        if not self.raw_answer:
            self.status_label.configure(
                text=f"正在推理… 已思考 {chars} 字", fg=FAINT)

    def show_error(self, message: str) -> None:
        self.streaming = False
        self._stop_tick()
        if self.transcript and self.transcript[-1].get("role") == "assistant" \
                and not (self.transcript[-1].get("content") or "").strip():
            self.transcript.pop()
        self.transcript.append({"role": "error", "content": message})
        self._do_render_now()
        self.status_label.configure(text="出错了", fg=ERROR)

    def _schedule_render(self) -> None:
        if self._render_job is None:
            try:
                self._render_job = self.win.after(55, self._do_render)
            except Exception:
                self._render_job = None

    def _do_render(self) -> None:
        self._render_job = None
        try:
            math_on = bool((self.cfg.get("ui") or {}).get("math", True))
            self.renderer.math_enabled = math_on
            self.renderer.render_transcript(
                self.transcript, math_widgets=(not self.streaming and math_on))
            if self._force_scroll:
                self._force_scroll = False
                self.text.see("end")
        except Exception:
            pass

    def _do_render_now(self) -> None:
        if self._render_job is not None:
            try:
                self.win.after_cancel(self._render_job)
            except Exception:
                pass
            self._render_job = None
        self._do_render()

    def _cancel_jobs(self) -> None:
        self._stop_tick()
        self._cancel_hint_job()
        if self._render_job is not None:
            try:
                self.win.after_cancel(self._render_job)
            except Exception:
                pass
            self._render_job = None

    def _start_tick(self) -> None:
        self._stop_tick()
        self._tick_job = self.win.after(200, self._tick)

    def _stop_tick(self) -> None:
        if self._tick_job is not None:
            try:
                self.win.after_cancel(self._tick_job)
            except Exception:
                pass
            self._tick_job = None

    def _tick(self) -> None:
        self._tick_job = None
        if not self.streaming:
            return
        elapsed = time.time() - self._t0
        if self.raw_answer:
            text = f"正在回答… {elapsed:.1f}s"
        elif self.reason_chars:
            text = f"正在推理… 已思考 {self.reason_chars} 字 · {elapsed:.1f}s"
        else:
            text = f"正在思考… {elapsed:.1f}s"
        try:
            self.status_label.configure(text=text, fg=FAINT)
            self._tick_job = self.win.after(250, self._tick)
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    # 交互
    # ------------------------------------------------------------------ #
    def _copy_to_clipboard(self, content: str, hint: str) -> bool:
        content = content or ""
        if not content.strip():
            return False
        try:
            self.win.clipboard_clear()
            self.win.clipboard_append(content)
            self._flash_hint(hint)
            return True
        except Exception:
            return False

    def copy_answer(self) -> None:
        content = self.raw_answer.strip() or self.selection_text
        if not content:
            return
        hint = "已复制回答" if self.raw_answer.strip() else "已复制原文"
        if self._copy_to_clipboard(content, hint):
            try:
                self.copy_btn.configure(text="已复制")
                self.win.after(1200, lambda: self.copy_btn.configure(text="复制"))
            except Exception:
                pass

    def copy_selection(self) -> bool:
        content = self._selected_text()
        if not content:
            return False
        return self._copy_to_clipboard(content, "已复制选中文字")

    def _selected_text(self) -> str:
        try:
            ranges = self.text.tag_ranges("sel")
        except Exception:
            ranges = ()
        if not ranges:
            return ""
        try:
            return self.text.get(ranges[0], ranges[-1]).strip()
        except Exception:
            return ""

    def _ask_selected_text(self) -> None:
        content = self._selected_text()
        if not content:
            return
        self.app.ask_followup(content)

    def _explain_selected_text(self) -> None:
        content = self._selected_text()
        if not content:
            return
        x, y = theme.cursor_pos()
        self.app.explain(content, x, y)

    def _on_copy_key(self, _event=None):
        if self.copy_selection():
            return "break"
        self.copy_answer()
        return "break"

    def _select_all_text(self, _event=None):
        try:
            self.text.tag_add("sel", "1.0", "end-1c")
            self.text.mark_set("insert", "1.0")
        except Exception:
            pass
        return "break"

    def _clear_selection(self) -> None:
        try:
            self.text.tag_remove("sel", "1.0", "end")
        except Exception:
            pass

    def _show_text_menu(self, event):
        try:
            has_selection = bool(self.text.tag_ranges("sel"))
        except Exception:
            has_selection = False
        menu = tk.Menu(self.win, tearoff=0, bg=PANEL_2, fg=TEXT,
                       activebackground=theme.ACCENT_DIM, activeforeground=TEXT,
                       bd=0, relief="flat", font=self.fonts.ui)
        menu.add_command(label="复制选中文字", command=self.copy_selection,
                         state="normal" if has_selection else "disabled")
        menu.add_command(label="用选中文字追问", command=self._ask_selected_text,
                         state="normal" if has_selection else "disabled")
        menu.add_command(label="解释选中文字（新对话）", command=self._explain_selected_text,
                         state="normal" if has_selection else "disabled")
        menu.add_separator()
        menu.add_command(label="复制全部回答", command=self.copy_answer)
        menu.add_separator()
        menu.add_command(label="全选", command=self._select_all_text)
        menu.add_command(label="取消选择", command=self._clear_selection)
        try:
            menu.tk_popup(event.x_root, event.y_root)
        finally:
            try:
                menu.grab_release()
            except Exception:
                pass
        return "break"

    def _flash_hint(self, message: str) -> None:
        try:
            self.hint_label.configure(text=message, fg=ACCENT)
            self._cancel_hint_job()
            self._hint_job = self.win.after(1500, self._restore_hint)
        except Exception:
            self._hint_job = None

    def _restore_hint(self) -> None:
        self._hint_job = None
        self._update_pin_ui()

    def _cancel_hint_job(self) -> None:
        if self._hint_job is not None:
            try:
                self.win.after_cancel(self._hint_job)
            except Exception:
                pass
            self._hint_job = None

    def _toggle_pin(self) -> None:
        self.pinned = not self.pinned
        self._update_pin_ui()
        if self.pinned:
            try:
                self.win.attributes("-topmost", True)
            except Exception:
                pass

    def _update_pin_ui(self) -> None:
        try:
            if self.pinned:
                self.pin_btn.configure(text="已固定", fg=ACCENT, bg=PANEL_2)
                self.hint_label.configure(text="已固定 · 点 ✕ 关闭", fg=ACCENT)
            else:
                self.pin_btn.configure(text="固定", fg=MUTED, bg=BG)
                self.hint_label.configure(text="点击外部关闭", fg="#565d70")
        except Exception:
            pass

    def _pin_hover_in(self, _event) -> None:
        try:
            self.pin_btn.configure(bg=PANEL_2, fg=ACCENT)
        except Exception:
            pass

    def _pin_hover_out(self, _event) -> None:
        self._update_pin_ui()

    def _entry_focus_in(self, _event) -> None:
        if self.entry.get() == self._placeholder:
            self.entry.delete(0, "end")
            self.entry.configure(fg=TEXT)

    def _entry_focus_out(self, _event) -> None:
        if not self.entry.get().strip():
            self.entry.delete(0, "end")
            self.entry.insert(0, self._placeholder)
            self.entry.configure(fg=FAINT)

    def _entry_reset(self) -> None:
        try:
            self.entry.delete(0, "end")
            self.entry.insert(0, self._placeholder)
            self.entry.configure(fg=FAINT)
        except Exception:
            pass

    def _send(self) -> None:
        text = self.entry.get().strip()
        if not text or text == self._placeholder:
            return
        self.entry.delete(0, "end")
        self.entry.configure(fg=TEXT)
        self.app.ask_followup(text)
        try:
            self.entry.focus_set()
        except Exception:
            pass

    def _show_more_menu(self, anchor: tk.Widget) -> None:
        menu = tk.Menu(self.win, tearoff=0, bg=PANEL_2, fg=TEXT,
                       activebackground=theme.ACCENT_DIM, activeforeground=TEXT,
                       bd=0, relief="flat", font=self.fonts.ui)
        menu.add_command(label="生成图片卡片", command=self.app.export_current_card)
        menu.add_command(label="AI 生成示意图", command=self.app.generate_diagram)
        menu.add_command(label="取消固定窗口" if self.pinned else "固定窗口",
                         command=self._toggle_pin)
        menu.add_separator()
        menu.add_command(label="历史记录…", command=self.app.open_history)
        menu.add_command(label="打开图片文件夹", command=self.app.open_cards_folder)
        menu.add_separator()
        menu.add_command(label="设置…", command=self.app.open_settings)
        menu.add_command(
            label="暂停划词" if self.app.capture_enabled else "启用划词",
            command=self.app.toggle_capture,
        )
        menu.add_command(label="解释剪贴板内容", command=self.app.explain_clipboard)
        menu.add_separator()
        menu.add_command(label="退出划词助手", command=self.app.quit)
        try:
            menu.tk_popup(anchor.winfo_rootx(), anchor.winfo_rooty() + anchor.winfo_height())
        finally:
            try:
                menu.grab_release()
            except Exception:
                pass

    # ------------------------------------------------------------------ #
    # 窗口拖动 / 缩放
    # ------------------------------------------------------------------ #
    def _drag_start(self, event) -> None:
        self._drag_off = (event.x_root - self.win.winfo_rootx(),
                          event.y_root - self.win.winfo_rooty())

    def _drag_move(self, event) -> None:
        x = event.x_root - self._drag_off[0]
        y = event.y_root - self._drag_off[1]
        try:
            self.win.geometry(f"+{x}+{y}")
        except Exception:
            pass

    def _resize_start_ev(self, event) -> None:
        self._resize_start = (event.x_root, event.y_root,
                              self.win.winfo_width(), self.win.winfo_height())

    def _resize_move(self, event) -> None:
        if not self._resize_start:
            return
        x0, y0, w0, h0 = self._resize_start
        S = self.S
        w = max(int(360 * S), min(int(900 * S), w0 + event.x_root - x0))
        h = max(int(280 * S), min(int(900 * S), h0 + event.y_root - y0))
        try:
            self.win.geometry(f"{w}x{h}")
            self._w, self._h = w, h
            self.snippet_label.configure(wraplength=max(200, w - int(46 * S)))
        except Exception:
            pass
