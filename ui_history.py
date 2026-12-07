# -*- coding: utf-8 -*-
"""解释历史窗口：搜索、继续追问、复制、生成图片、删除。"""
from __future__ import annotations

import datetime as dt
import tkinter as tk
from tkinter import messagebox

import card
import platform_util
import theme
from config import APP_TITLE
from theme import (ACCENT, BG, BORDER, CHIP_BG, FAINT, MUTED, PANEL, PANEL_2,
                   TEXT, USER_FG)


def _hover(widget: tk.Widget, normal: str, hover: str, fg_normal: str | None = None,
           fg_hover: str | None = None):
    def enter(_):
        try:
            widget.configure(bg=hover)
            if fg_hover:
                widget.configure(fg=fg_hover)
        except Exception:
            pass

    def leave(_):
        try:
            widget.configure(bg=normal)
            if fg_normal:
                widget.configure(fg=fg_normal)
        except Exception:
            pass

    widget.bind("<Enter>", enter)
    widget.bind("<Leave>", leave)


class HistoryWindow:
    def __init__(self, app):
        self.app = app
        self.S = app.scale
        self.fonts = app.fonts
        self.win: tk.Toplevel | None = None
        self.records: list[dict] = []
        self.selected_id: str | None = None
        self._rows: dict[str, tk.Frame] = {}
        self._row_borders: dict[str, tk.Frame] = {}
        self._row_tops: dict[str, tk.Frame] = {}

    # ------------------------------------------------------------------ #
    def open(self) -> None:
        if self.win is not None:
            try:
                self.win.deiconify()
                self.win.lift()
                self.win.focus_force()
                self._refresh()
                return
            except Exception:
                self.win = None
        self._build()
        self._refresh()

    def _build(self) -> None:
        S = self.S
        win = tk.Toplevel(self.app.root)
        self.win = win
        win.title("划词助手 · 历史记录")
        win.configure(bg=BG)
        win.protocol("WM_DELETE_WINDOW", self.close)
        win.minsize(int(520 * S), int(420 * S))
        w = int(680 * S)
        h = min(int(660 * S), int(theme.workarea_at(0, 0)[3] - 80))
        sw = self.app.root.winfo_screenwidth()
        sh = self.app.root.winfo_screenheight()
        win.geometry(f"{w}x{h}+{max(0, (sw - w) // 2)}+{max(0, (sh - h) // 2 - int(10 * S))}")
        try:
            win.iconphoto(True, self.app.icon_image)
        except Exception:
            pass

        head = tk.Frame(win, bg=BG, padx=int(20 * S), pady=int(14 * S))
        head.pack(fill="x")
        tk.Label(head, text="历史记录", bg=BG, fg=TEXT, font=self.fonts.h1).pack(anchor="w")
        tk.Label(head, text="点一下选中，双击或「继续追问」回到当时的对话；搜索会匹配原文、回答和追问",
                 bg=BG, fg=FAINT, font=self.fonts.small).pack(anchor="w",
                                                              pady=(int(2 * S), 0))
        close_btn = tk.Label(head, text="✕", bg=BG, fg=MUTED, font=self.fonts.ui,
                             padx=int(6 * S), cursor="hand2")
        close_btn.place(relx=1.0, rely=0.0, anchor="ne", x=int(6 * S), y=int(2 * S))
        close_btn.bind("<Button-1>", lambda e: self.close())
        _hover(close_btn, BG, "#3a2b31", MUTED, "#ff9d9d")

        # 搜索
        search_wrap = tk.Frame(win, bg=PANEL_2, highlightthickness=1,
                               highlightbackground=BORDER, highlightcolor=theme.ACCENT_DIM)
        search_wrap.pack(fill="x", padx=int(20 * S), pady=(0, int(10 * S)))
        tk.Label(search_wrap, text="⌕", bg=PANEL_2, fg=FAINT,
                 font=self.fonts.base).pack(side="left", padx=(int(8 * S), 0))
        self.search_var = tk.StringVar()
        self.search = tk.Entry(
            search_wrap, textvariable=self.search_var, bg=PANEL_2, fg=TEXT,
            insertbackground=TEXT, relief="flat", bd=0, highlightthickness=0,
            font=self.fonts.ui,
        )
        self.search.pack(side="left", fill="x", expand=True, padx=int(6 * S),
                         pady=int(7 * S))
        self.search_var.trace_add("write", lambda *_: self._refresh())
        self.search.bind("<Escape>", lambda e: self.close())

        # 列表
        list_wrap = tk.Frame(win, bg=BG)
        list_wrap.pack(fill="both", expand=True, padx=(int(20 * S), int(12 * S)))
        self.canvas = tk.Canvas(list_wrap, bg=BG, highlightthickness=0, bd=0)
        vsb = tk.Scrollbar(
            list_wrap, orient="vertical", command=self.canvas.yview, width=int(9 * S),
            bg=theme.SCROLL_BG, troughcolor=BG, activebackground=theme.SCROLL_THUMB,
            relief="flat", bd=0, highlightthickness=0, elementborderwidth=0,
        )
        self.canvas.configure(yscrollcommand=vsb.set)
        vsb.pack(side="right", fill="y")
        self.canvas.pack(side="left", fill="both", expand=True)
        self.inner = tk.Frame(self.canvas, bg=BG)
        self.inner_id = self.canvas.create_window((0, 0), window=self.inner, anchor="nw")
        self.inner.bind("<Configure>", lambda e: self.canvas.configure(
            scrollregion=self.canvas.bbox("all")))
        self.canvas.bind("<Configure>", lambda e: self.canvas.itemconfigure(
            self.inner_id, width=e.width))
        for target in (self.canvas, self.inner):
            target.bind("<MouseWheel>", self._on_wheel)
        self.empty_label = tk.Label(
            self.inner, text="还没有历史记录。\n解释过的内容会自动保存在这里。",
            bg=BG, fg=FAINT, font=self.fonts.ui, justify="center", pady=int(50 * S),
        )

        # 底部
        footer = tk.Frame(win, bg=BG, padx=int(20 * S), pady=int(12 * S))
        footer.pack(fill="x")
        self.status_label = tk.Label(footer, text="", bg=BG, fg=FAINT,
                                     font=self.fonts.small, anchor="w")
        self.status_label.pack(side="left", fill="x", expand=True)
        self._buttons = {}
        for key, text, primary in (
            ("open", "继续追问", True),
            ("copy", "复制解释", False),
            ("image", "生成图片", False),
            ("delete", "删除", False),
            ("clear", "清空", False),
        ):
            btn = tk.Label(
                footer, text=text,
                bg=ACCENT if primary else PANEL_2,
                fg="#10131b" if primary else TEXT,
                font=self.fonts.small, padx=int(10 * S), pady=int(5 * S),
                cursor="hand2",
            )
            btn.pack(side="right", padx=(int(6 * S), 0))
            btn.bind("<Button-1>", lambda e, k=key: self._action(k))
            if primary:
                _hover(btn, ACCENT, "#93aeff")
            else:
                _hover(btn, PANEL_2, "#2e3341")
            self._buttons[key] = btn

        win.bind("<Escape>", lambda e: self.close())
        win.bind("<Return>", lambda e: self._action("open"))
        # 鼠标滚轮在子控件上也能滚动
        win.bind_all("<MouseWheel>", self._on_wheel, add="+")

    # ------------------------------------------------------------------ #
    def _on_wheel(self, event) -> None:
        try:
            self.canvas.yview_scroll(int(-event.delta / 120), "units")
        except Exception:
            pass

    def _set_status(self, text: str, error: bool = False) -> None:
        try:
            self.status_label.configure(text=text, fg=theme.ERROR if error else FAINT)
        except Exception:
            pass

    # ------------------------------------------------------------------ #
    def _refresh(self) -> None:
        if self.win is None:
            return
        try:
            y0 = self.canvas.yview()[0]
        except Exception:
            y0 = 0.0
        store = getattr(self.app, "history_store", None)
        if store is None:
            self.records = []
        else:
            try:
                self.records = store.load(self.search_var.get().strip(), limit=300)
            except Exception:
                self.records = []
        for child in self.inner.winfo_children():
            if child is not self.empty_label:
                child.destroy()
        self._rows.clear()
        self._row_borders.clear()
        self._row_tops.clear()
        if self.selected_id and not any(r.get("id") == self.selected_id
                                        for r in self.records):
            self.selected_id = None
        if self.selected_id is None and self.records:
            self.selected_id = self.records[0].get("id")
        if not self.records:
            self.empty_label.pack(fill="x")
            text = "没有匹配的记录" if self.search_var.get().strip() else \
                "还没有历史记录。\n解释过的内容会自动保存在这里。"
            self.empty_label.configure(text=text)
            self._set_status("0 条")
            return
        self.empty_label.pack_forget()
        for rec in self.records:
            self._make_row(rec)
        self._set_status(f"{len(self.records)} 条 · 可继续追问")
        try:
            self.canvas.yview_moveto(y0)
        except Exception:
            pass

    def _make_row(self, rec: dict) -> None:
        S = self.S
        rec_id = rec.get("id") or ""
        selected = rec_id == self.selected_id
        row_bg = "#262c3d" if selected else PANEL
        border = ACCENT if selected else BORDER
        outer = tk.Frame(self.inner, bg=border)
        outer.pack(fill="x", pady=(0, int(8 * S)), padx=(0, int(6 * S)))
        row = tk.Frame(outer, bg=row_bg, padx=int(12 * S), pady=int(10 * S))
        row.pack(fill="x", padx=1, pady=1)
        self._rows[rec_id] = row
        self._row_borders[rec_id] = outer

        top = tk.Frame(row, bg=row_bg)
        top.pack(fill="x")
        self._row_tops[rec_id] = top
        when = rec.get("updated") or rec.get("created") or 0
        try:
            stamp = dt.datetime.fromtimestamp(float(when)).strftime("%m-%d %H:%M")
        except Exception:
            stamp = ""
        tk.Label(top, text=stamp, bg=row_bg, fg=FAINT,
                 font=self.fonts.small).pack(side="left")
        model = (rec.get("model") or "").strip()
        if model:
            chip = tk.Label(top, text=model[:26], bg=CHIP_BG, fg=MUTED,
                            font=self.fonts.small, padx=int(6 * S), pady=int(1 * S))
            chip.pack(side="right")
        turns = rec.get("turns") or []
        followups = sum(1 for t in turns if t.get("role") == "user")
        if followups:
            tk.Label(top, text=f"追问 {followups}", bg=row_bg, fg=theme.TEAL,
                     font=self.fonts.small).pack(side="right", padx=(0, int(8 * S)))

        selection = " ".join((rec.get("selection") or "").split())
        if len(selection) > 90:
            selection = selection[:90] + "…"
        tk.Label(row, text=selection or "（无选中文字）", bg=row_bg, fg=TEXT,
                 font=self.fonts.title, anchor="w", justify="left",
                 wraplength=int(540 * S)).pack(fill="x", pady=(int(5 * S), int(3 * S)))

        user_queries = [t.get("content") or "" for t in turns
                        if isinstance(t, dict) and t.get("role") == "user"
                        and (t.get("content") or "").strip()]
        if user_queries:
            shown = user_queries[-3:]
            start = len(user_queries) - len(shown) + 1
            for offset, query in enumerate(shown):
                query = " ".join(query.split())
                if len(query) > 120:
                    query = query[:120] + "…"
                prefix = f"追问 {start + offset}：" if len(user_queries) > 1 else "追问："
                tk.Label(row, text=prefix + query, bg=row_bg, fg=USER_FG,
                         font=self.fonts.small, anchor="w", justify="left",
                         wraplength=int(540 * S)).pack(fill="x", pady=(0, int(2 * S)))
            if len(user_queries) > len(shown):
                tk.Label(row, text=f"（还有 {len(user_queries) - len(shown)} 条更早的追问，"
                                   "双击可查看完整对话）",
                         bg=row_bg, fg=FAINT, font=self.fonts.small, anchor="w",
                         justify="left", wraplength=int(540 * S)).pack(fill="x")

        answer = " ".join((rec.get("answer") or "").split())
        if len(answer) > 170:
            answer = answer[:170] + "…"
        tk.Label(row, text=answer or "（没有解释内容）", bg=row_bg, fg=MUTED,
                 font=self.fonts.small, anchor="w", justify="left",
                 wraplength=int(540 * S)).pack(fill="x")

        for widget in (row, top) + tuple(row.winfo_children()):
            widget.bind("<Button-1>", lambda e, rid=rec_id: self._select(rid))
            widget.bind("<Double-Button-1>", lambda e, rid=rec_id: self._open(rid))
        for label in row.winfo_children():
            for sub in label.winfo_children():
                sub.bind("<Button-1>", lambda e, rid=rec_id: self._select(rid))
                sub.bind("<Double-Button-1>", lambda e, rid=rec_id: self._open(rid))
        row.bind("<Enter>", lambda e, r=row, t=top, rid=rec_id: self._row_hover(
            rid, r, t, True))
        row.bind("<Leave>", lambda e, r=row, t=top, rid=rec_id: self._row_hover(
            rid, r, t, False))

    def _paint_row(self, rec_id: str, bg: str, border: str) -> None:
        outer = self._row_borders.get(rec_id)
        row = self._rows.get(rec_id)
        if outer is None or row is None:
            return
        try:
            outer.configure(bg=border)
            row.configure(bg=bg)
        except Exception:
            pass
        for child in row.winfo_children():
            if not isinstance(child, (tk.Frame, tk.Label)):
                continue
            try:
                child.configure(bg=bg)
            except Exception:
                pass
            if isinstance(child, tk.Frame):
                for sub in child.winfo_children():
                    if not isinstance(sub, (tk.Frame, tk.Label)):
                        continue
                    try:
                        if str(sub.cget("bg")).lower() == CHIP_BG.lower():
                            continue
                        sub.configure(bg=bg)
                    except Exception:
                        pass

    def _row_hover(self, rec_id: str, row: tk.Frame, top: tk.Frame, inside: bool) -> None:
        if rec_id == self.selected_id:
            return
        self._paint_row(rec_id, "#232734" if inside else PANEL, BORDER)

    def _select(self, rec_id: str) -> None:
        if not rec_id:
            return
        self.selected_id = rec_id
        for rid in self._rows:
            selected = rid == rec_id
            self._paint_row(rid, "#262c3d" if selected else PANEL,
                            ACCENT if selected else BORDER)
        self._set_status("已选中 · 双击继续追问")

    def _current(self) -> dict | None:
        if not self.selected_id:
            return None
        for rec in self.records:
            if rec.get("id") == self.selected_id:
                return rec
        return None

    # ------------------------------------------------------------------ #
    def _action(self, key: str) -> None:
        rec = self._current()
        if key == "clear":
            self._clear()
            return
        if rec is None:
            self._set_status("先在列表里选中一条记录", error=True)
            return
        if key == "open":
            self._open(rec.get("id") or "")
        elif key == "copy":
            content = (rec.get("answer") or "").strip()
            if not content:
                self._set_status("这条记录没有可复制的内容", error=True)
                return
            try:
                self.win.clipboard_clear()
                self.win.clipboard_append(content)
                self._set_status("解释已复制到剪贴板")
            except Exception as exc:
                self._set_status(f"复制失败：{exc}", error=True)
        elif key == "image":
            turns = rec.get("turns") or []
            if not (rec.get("answer") or "").strip():
                self._set_status("这条记录没有解释内容", error=True)
                return
            self._set_status("正在生成图片卡片…")
            self.app.export_card(selection=rec.get("selection") or "",
                                 turns=turns, model_label=rec.get("model") or "")
        elif key == "delete":
            self._delete(rec)

    def _open(self, rec_id: str) -> None:
        rec = None
        for item in self.records:
            if item.get("id") == rec_id:
                rec = item
                break
        if rec is None:
            return
        self.selected_id = rec_id
        try:
            self.app.open_history_record(rec)
            self._set_status("已在浮窗中打开，可以直接继续追问")
        except Exception as exc:
            self._set_status(f"打开失败：{exc}", error=True)

    def _delete(self, rec: dict) -> None:
        if not messagebox.askyesno("删除记录", "确定删除这一条解释历史吗？", parent=self.win):
            return
        store = getattr(self.app, "history_store", None)
        if store is not None:
            try:
                store.delete(rec.get("id") or "")
            except Exception as exc:
                self._set_status(f"删除失败：{exc}", error=True)
                return
        if self.selected_id == rec.get("id"):
            self.selected_id = None
        self._refresh()
        self._set_status("已删除")

    def _clear(self) -> None:
        if not self.records:
            return
        if not messagebox.askyesno("清空历史", "确定清空全部解释历史吗？此操作不可恢复。",
                                   parent=self.win):
            return
        store = getattr(self.app, "history_store", None)
        if store is not None:
            try:
                store.clear()
            except Exception as exc:
                self._set_status(f"清空失败：{exc}", error=True)
                return
        self.selected_id = None
        self._refresh()
        self._set_status("已清空")

    # ------------------------------------------------------------------ #
    def note_card_saved(self, path: str, err: str = "") -> None:
        if self.win is None:
            return
        if err:
            self._set_status(f"生成图片失败：{err}", error=True)
        elif path:
            self._set_status(f"卡片已保存：{path}")
        else:
            self._set_status("卡片已复制到剪贴板")

    def close(self) -> None:
        if self.win is None:
            return
        try:
            self.win.unbind_all("<MouseWheel>")
        except Exception:
            pass
        try:
            self.win.destroy()
        except Exception:
            pass
        self.win = None


def open_cards_folder() -> None:
    try:
        platform_util.open_path(card.cards_dir())
    except Exception:
        pass
