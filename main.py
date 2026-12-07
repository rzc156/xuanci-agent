# -*- coding: utf-8 -*-
"""划词助手：选中文字后自动弹出解释窗口，可继续追问。"""
from __future__ import annotations

import ctypes
import logging
import logging.handlers
import os
import queue
import sys
import threading
import time
import tkinter as tk

import ai
import card
import config as cfgmod
import history as histmod
import hotkeys as hotkeymod
import ipc
import platform_util
import theme
from capture import SelectionCapture
from config import APP_TITLE, ConfigError
from icons import ensure_icons
from tray import TrayIcon
from ui_history import HistoryWindow
from ui_popup import PopupWindow
from ui_preview import ImagePreview
from ui_settings import SettingsWindow

log = logging.getLogger("xuanci")


# --------------------------------------------------------------------------- #
# 单实例
# --------------------------------------------------------------------------- #
def acquire_single_instance():
    if platform_util.IS_LINUX:
        # Linux 用 Unix socket 做单实例，见 main() 里的 ipc.send / CommandServer
        return True
    try:
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.argtypes = [ctypes.c_void_p, ctypes.c_int, ctypes.c_wchar_p]
        kernel32.CreateMutexW.restype = ctypes.c_void_p
        kernel32.CloseHandle.argtypes = [ctypes.c_void_p]
        kernel32.CloseHandle.restype = ctypes.c_int
        handle = kernel32.CreateMutexW(None, False, "Local\\XuanCiAgent.Mutex.v1")
        if not handle:
            return None
        if ctypes.get_last_error() == 183:  # ERROR_ALREADY_EXISTS
            kernel32.CloseHandle(handle)
            return False
        return handle
    except Exception:
        return True


def show_message(title: str, text: str) -> None:
    if platform_util.IS_LINUX:
        if not platform_util.notify(title, text):
            print(f"{title}: {text}", file=sys.stderr)
        return
    try:
        ctypes.windll.user32.MessageBoxW(None, text, title, 0x40)
    except Exception:
        pass


# --------------------------------------------------------------------------- #
# 应用
# --------------------------------------------------------------------------- #
class App:
    def __init__(self, root: tk.Tk, cfg: dict):
        self.root = root
        self.cfg = cfg
        self.scale = max(0.8, min(3.0, root.winfo_fpixels("1i") / 96.0))
        self.fonts = theme.Fonts(root)
        self.queue: queue.Queue = queue.Queue()
        self.gen = 0
        self.cancel_event = threading.Event()
        self.streaming = False
        self.history: list[dict] = []
        self.current_selection = ""
        self.partial = ""
        self.capture_enabled = True
        self._last_size = None
        self._record_id = ""
        self._record_model = ""
        # 从历史窗口点「继续追问」时，同一次鼠标点击还会被钩子排队送达；
        # 这段时间内忽略“点击外部关闭”，否则刚打开的浮窗会立刻消失。
        self._ignore_click_until = 0.0

        hcfg = cfg.get("history") or {}
        self.history_store = histmod.HistoryStore(
            max_items=int(hcfg.get("max_items", 200) or 200),
            enabled=bool(hcfg.get("enabled", True)),
        )
        self.history_win = HistoryWindow(self)
        self.image_preview = ImagePreview(self)

        self.icon_image = None
        ico, png = ensure_icons()
        try:
            self.icon_image = tk.PhotoImage(file=str(png))
            root.iconphoto(True, self.icon_image)
        except Exception:
            log.exception("加载图标失败")

        self.popup = PopupWindow(self)
        self.settings = SettingsWindow(self)
        self.capture = SelectionCapture(
            cfg_getter=lambda: self.cfg,
            on_text=lambda text, x, y: self.queue.put(("text", text, x, y)),
            on_click=lambda x, y: self.queue.put(("click", x, y)),
            ignore_rects=self._ignore_rects,
        )
        self.tray = TrayIcon(
            png if platform_util.IS_LINUX else ico,
            on_action=lambda action: self.queue.put(("tray", action)),
            get_enabled=lambda: self.capture_enabled,
            get_autostart=cfgmod.is_autostart,
            title=APP_TITLE,
            hotkeys=hotkeymod.from_config(cfg),
        )
        self.command_server = None
        if platform_util.IS_LINUX:
            import capture_linux
            capture_linux.set_main_thread_call(self._run_on_main)
            capture_linux.set_root_getter(lambda: self.root)
        self._poll_job = None

    # ------------------------------------------------------------------ #
    def start(self) -> None:
        if platform_util.IS_LINUX:
            def _on_command(command: str) -> None:
                log.info("收到命令：%s", command)
                self.queue.put(("tray", command))

            self.command_server = ipc.CommandServer(_on_command)
            if not self.command_server.start():
                log.warning("单实例 socket 未能启动，多开时快捷键可能冲突")
        if "--no-hook" not in sys.argv:
            if not self.capture.start():
                log.warning("鼠标钩子未能启动，划词功能可能不可用")
        if "--no-tray" not in sys.argv:
            if not self.tray.start():
                log.warning("全局快捷键未能启动")
        self.root.after(40, self._poll)
        self.root.after(400, self._maybe_first_run)
        if "--settings" in sys.argv:
            self.root.after(300, self.open_settings)
        if "--history" in sys.argv:
            self.root.after(300, self.open_history)
        if "--explain-selection" in sys.argv:
            self.root.after(600, self.explain_selection)
        if "--explain-clipboard" in sys.argv:
            self.root.after(600, self.explain_clipboard)
        if "--demo" in sys.argv:
            self.root.after(500, self._demo)
        self._update_tray_tooltip()

    # ------------------------------------------------------------------ #
    def _run_on_main(self, fn):
        """把读取 X11 PRIMARY/CLIPBOARD 之类的 Tk 操作调度回主线程。"""
        if threading.current_thread() is threading.main_thread():
            return fn()
        box: dict = {}
        done = threading.Event()

        def run():
            try:
                box["value"] = fn()
            except Exception as exc:  # noqa: BLE001
                box["error"] = exc
            finally:
                done.set()

        self.queue.put(("call", run, done))
        done.wait(2.5)
        if "error" in box:
            raise box["error"]
        return box.get("value", "")

    def _demo(self) -> None:
        wa = theme.workarea_at(*theme.cursor_pos())
        text = ("Serendipity often rewards the prepared mind. "
                "这句话常被用来鼓励研究者保持好奇与积累。")
        self.explain(text, wa[0] + 120, wa[1] + 80)

    def _maybe_first_run(self) -> None:
        first = bool(self.cfg.get("first_run", True))
        silent = any(a in sys.argv for a in ("--demo", "--settings"))
        need_config = False
        try:
            cfgmod.resolve_api(self.cfg)
        except Exception:
            need_config = True
        if first:
            self.cfg["first_run"] = False
            self._save_cfg()
        if silent:
            return
        if need_config:
            self.open_settings()
            if first:
                self.tray.balloon("划词助手已启动",
                                  "还没有找到可用的接口配置，请先在设置里确认模型。")
        else:
            hk = hotkeymod.from_config(self.cfg)
            self.tray.balloon(
                "划词助手已启动",
                f"选中文字后按 {hk['explain_selection']} 解释；"
                f"{hk['explain_clipboard']} 解释剪贴板；{hk['open_settings']} 打开设置。")

    # ------------------------------------------------------------------ #
    # 事件循环
    # ------------------------------------------------------------------ #
    def _poll(self) -> None:
        try:
            while True:
                event = self.queue.get_nowait()
                kind = event[0]
                if kind == "text":
                    _, text, x, y = event
                    self.explain(text, x, y)
                elif kind == "click":
                    _, x, y = event
                    self._on_global_click(x, y)
                elif kind == "delta":
                    _, gen, delta = event
                    if gen == self.gen and self.streaming:
                        self.partial += delta
                        self.popup.append_answer(delta)
                elif kind == "reason":
                    _, gen, count = event
                    if gen == self.gen and self.streaming:
                        self.popup.note_reason(count)
                elif kind == "done":
                    _, gen, elapsed, content = event
                    self._on_done(gen, elapsed, content)
                elif kind == "error":
                    _, gen, message = event
                    self._on_error(gen, message)
                elif kind == "card_built":
                    _, image, path = event
                    self._on_card_built(image, path)
                elif kind == "card_error":
                    _, message = event
                    self._on_card_error(message)
                elif kind == "diagram_done":
                    _, path = event
                    self._on_diagram_done(path)
                elif kind == "diagram_error":
                    _, message = event
                    self._on_diagram_error(message)
                elif kind == "cancelled":
                    pass
                elif kind == "tray":
                    self._on_tray(event[1])
                elif kind == "clip":
                    _, text, x, y = event
                    if text:
                        self.explain(text, x, y)
                    else:
                        hk = hotkeymod.from_config(self.cfg)
                        self.tray.balloon("剪贴板是空的",
                                          f"先复制一段文字，再用 {hk['explain_clipboard']}。")
                elif kind == "selection":
                    _, text, x, y = event
                    if text:
                        self.explain(text, x, y)
                    else:
                        hk = hotkeymod.from_config(self.cfg)
                        self.tray.balloon("没有检测到选中的文字",
                                          f"先选中文字，再按 {hk['explain_selection']}。")
                elif kind == "call":
                    _, fn, done = event
                    try:
                        fn()
                    finally:
                        done.set()
        except queue.Empty:
            pass
        except Exception:
            log.exception("事件循环异常")
        try:
            self._poll_job = self.root.after(40, self._poll)
        except Exception:
            pass

    def _ignore_rects(self):
        rects = []
        r = self.popup.rect()
        if r:
            rects.append(r)
        win = self.settings.win if self.settings else None
        if win is not None:
            try:
                x, y = win.winfo_rootx(), win.winfo_rooty()
                rects.append((x, y, x + win.winfo_width(), y + win.winfo_height()))
            except Exception:
                pass
        return rects

    def _on_global_click(self, x: int, y: int) -> None:
        if time.time() < self._ignore_click_until:
            return
        if not self.popup.is_visible():
            return
        if self.popup.pinned:
            return
        r = self.popup.rect()
        if r and r[0] <= x <= r[2] and r[1] <= y <= r[3]:
            return
        self.popup.hide()

    # ------------------------------------------------------------------ #
    # 解释流程
    # ------------------------------------------------------------------ #
    def explain(self, text: str, x: int | None = None, y: int | None = None) -> None:
        text = (text or "").strip()
        if not text:
            return
        try:
            api = cfgmod.resolve_api(self.cfg)
        except ConfigError as exc:
            self._show_config_error(text, str(exc), x, y)
            return
        except Exception as exc:
            log.exception("解析接口配置失败")
            self._show_config_error(text, f"读取接口配置失败：{exc}", x, y)
            return

        self.current_selection = text
        self.partial = ""
        self._record_id = ""
        self._record_model = api["model_label"]
        log.info("开始解释：%d 字 · %s", len(text), api["model"])
        self.history = [
            {"role": "system", "content": self.cfg.get("prompt") or cfgmod.DEFAULT_PROMPT},
            {"role": "user", "content": "请解释这段文字：\n\n" + text},
        ]
        self.popup.begin(text, api["model_label"])
        self.popup.show_at(x, y)
        self._start_request(api)

    def _show_config_error(self, text: str, message: str, x, y) -> None:
        self.current_selection = ""
        self.popup.begin(text, "未配置")
        self.popup.show_at(x, y)
        self.popup.show_error(message)

    def ask_followup(self, message: str) -> None:
        message = (message or "").strip()
        if not message or not self.current_selection:
            return
        try:
            api = cfgmod.resolve_api(self.cfg)
        except Exception as exc:
            self.popup.show_error(str(exc))
            return
        if self.streaming:
            if self.partial.strip():
                self.history.append({"role": "assistant", "content": self.partial})
            self.cancel_event.set()
        self.history.append({"role": "user", "content": message})
        self.history = self._trim_history(self.history)
        self.partial = ""
        self.popup.append_user(message)
        self._start_request(api)

    def _start_request(self, api: dict) -> None:
        self.gen += 1
        gen = self.gen
        try:
            self.cancel_event.set()
        except Exception:
            pass
        self.cancel_event = threading.Event()
        cancel = self.cancel_event
        self.streaming = True
        messages = [dict(m) for m in self.history]
        reason_count = 0
        reason_sent = 0

        def on_reason(piece: str) -> None:
            nonlocal reason_count, reason_sent
            reason_count += len(piece)
            if reason_count - reason_sent >= 40:
                reason_sent = reason_count
                self.queue.put(("reason", gen, reason_count))

        def worker():
            try:
                result = ai.stream_chat(
                    api, messages,
                    on_delta=lambda piece: self.queue.put(("delta", gen, piece)),
                    on_reason=on_reason,
                    cancel=cancel,
                )
                self.queue.put(("done", gen, result.get("elapsed", 0.0),
                                result.get("content", "")))
            except ai.Cancelled:
                self.queue.put(("cancelled", gen))
            except Exception as exc:
                self.queue.put(("error", gen, str(exc)))

        threading.Thread(target=worker, name="Chat", daemon=True).start()

    def _on_done(self, gen: int, elapsed: float, content: str) -> None:
        if gen != self.gen:
            return
        self.streaming = False
        self.history.append({"role": "assistant", "content": content or self.partial})
        log.info("回答完成：%.1fs · %d 字", elapsed, len(content or self.partial))
        self.partial = ""
        self.popup.finish_answer(elapsed)
        self._save_record()
        self._update_tray_tooltip()

    def _on_error(self, gen: int, message: str) -> None:
        if gen != self.gen:
            return
        log.warning("请求失败：%s", message)
        self.streaming = False
        self.partial = ""
        self.popup.show_error(message)
        self._save_record()

    def _save_record(self) -> None:
        """把当前对话写入解释历史（只保留有效的问答轮次）。"""
        try:
            turns: list[dict] = []
            answer = ""
            for turn in self.popup.transcript:
                role = turn.get("role")
                content = (turn.get("content") or "").strip()
                if role not in ("user", "assistant") or not content:
                    continue
                turns.append({"role": role, "content": turn.get("content") or ""})
                if role == "assistant":
                    answer = content
            if not answer or not self.current_selection:
                return
            record = {
                "id": self._record_id or "",
                "selection": self.current_selection,
                "model": self._record_model or self._model_label(),
                "turns": turns,
                "answer": answer,
            }
            self._record_id = self.history_store.upsert(record)
        except Exception:
            log.exception("写入解释历史失败")

    @staticmethod
    def _trim_history(history: list[dict]) -> list[dict]:
        if len(history) <= 25:
            return history
        head = history[:2]
        tail = history[-16:]
        if tail and tail[0].get("role") == "assistant":
            tail = tail[1:]
        return head + tail

    def on_popup_closed(self) -> None:
        self.gen += 1
        try:
            self.cancel_event.set()
        except Exception:
            pass
        self.streaming = False
        self.partial = ""
        self.current_selection = ""
        self._record_id = ""

    # ------------------------------------------------------------------ #
    # 历史 / 图片
    # ------------------------------------------------------------------ #
    def open_history(self) -> None:
        if self.popup.is_visible():
            self.popup.hide()
        self.history_win.open()

    def open_history_record(self, record: dict) -> None:
        selection = (record.get("selection") or "").strip()
        if not selection:
            raise ValueError("这条记录没有选中文字")
        turns = [t for t in (record.get("turns") or [])
                 if t.get("role") in ("user", "assistant")
                 and (t.get("content") or "").strip()]
        answer = (record.get("answer") or "").strip()
        if not turns and answer:
            turns = [{"role": "assistant", "content": answer}]
        if not answer:
            for turn in reversed(turns):
                if turn.get("role") == "assistant":
                    answer = turn.get("content") or ""
                    break

        self.gen += 1
        try:
            self.cancel_event.set()
        except Exception:
            pass
        self.streaming = False
        self.partial = ""
        self.current_selection = selection
        self._record_id = record.get("id") or ""
        self._record_model = (record.get("model") or "").strip() or self._model_label()
        self.history = [
            {"role": "system", "content": self.cfg.get("prompt") or cfgmod.DEFAULT_PROMPT},
            {"role": "user", "content": "请解释这段文字：\n\n" + selection},
        ]
        for turn in turns:
            role = turn.get("role")
            content = turn.get("content") or ""
            if role == "assistant" and not content.strip():
                continue
            self.history.append({"role": role, "content": content})
        self.history = self._trim_history(self.history)
        self._ignore_click_until = time.time() + 0.6
        self.popup.show_history(selection, self._record_model, turns, answer)
        wa = theme.workarea_at(*theme.cursor_pos())
        self.popup.show_at(wa[0] + int(80 * self.scale), wa[1] + int(70 * self.scale))

    def export_current_card(self) -> None:
        if self.popup.streaming:
            self.popup.set_status("等这次回答结束后再生成图片", error=True)
            return
        selection = self.popup.selection_text or self.current_selection
        if not selection:
            self.popup.set_status("还没有可以生成图片的内容", error=True)
            return
        self.popup.set_status("正在生成图片卡片…")
        self.export_card(selection, self.popup.transcript, self.popup._model_label)

    def export_card(self, selection: str, turns: list[dict], model_label: str = "") -> None:
        width = int((self.cfg.get("ui") or {}).get("card_width", 820) or 820)
        selection = (selection or "").strip()
        clean_turns = [dict(t) for t in (turns or [])
                       if t.get("role") in ("user", "assistant", "error")
                       and (t.get("content") or "").strip()]

        def worker():
            try:
                image = card.build_card(selection, clean_turns, model_label or "", width)
                path = image.save()
                self.queue.put(("card_built", image, str(path)))
            except Exception as exc:
                log.exception("生成图片卡片失败")
                self.queue.put(("card_error", str(exc)))

        threading.Thread(target=worker, name="Card", daemon=True).start()

    def _on_card_built(self, image, path: str) -> None:
        copied = False
        copy_err = ""
        try:
            card.copy_to_clipboard(image)
            copied = True
        except Exception as exc:
            copy_err = str(exc)
            log.warning("复制图片卡片到剪贴板失败：%s", exc)
        note = "图片卡片已保存到图片\\划词助手" + ("，并复制到剪贴板。" if copied else "。")
        self.popup.set_status(note, error=False)
        if copied:
            self.history_win.note_card_saved(path)
        else:
            self.history_win.note_card_saved(path, copy_err or "复制剪贴板失败")
        try:
            self.tray.balloon("图片卡片已生成", note)
        except Exception:
            pass

    def _on_card_error(self, message: str) -> None:
        self.popup.set_status(f"生成图片失败：{message}", error=True)
        try:
            self.tray.balloon("生成图片失败", message[:200] or "请稍后重试。")
        except Exception:
            pass

    def _diagram_prompt(self) -> str:
        selection = (self.current_selection or "").strip()[:500]
        answer = ""
        for turn in reversed(self.popup.transcript):
            if turn.get("role") == "assistant" and (turn.get("content") or "").strip():
                answer = (turn.get("content") or "").strip()
                break
        answer = answer[:900]
        return (
            "Create a clean, modern flat-vector infographic that visually explains "
            "the concept below. Light background, soft blue-purple palette, clear "
            "structure, arrows, grouped boxes and simple icons. Avoid long text; use "
            "only a few short labels if necessary. No photo, no realistic people.\n\n"
            f"Concept / 要解释的概念：\n{selection}\n\n"
            f"Key points / 讲解要点：\n{answer or '（见概念本身）'}"
        )

    def generate_diagram(self) -> None:
        if self.popup.streaming:
            self.popup.set_status("等这次回答结束后再生成示意图", error=True)
            return
        selection = self.popup.selection_text or self.current_selection
        if not selection:
            self.popup.set_status("先解释一段文字，再生成示意图", error=True)
            return
        try:
            api = cfgmod.resolve_api(self.cfg)
        except Exception as exc:
            self.popup.set_status(str(exc), error=True)
            return
        image_cfg = self.cfg.get("image") or {}
        model = (image_cfg.get("model") or "").strip()
        if not model:
            model = cfgmod.guess_image_model(api.get("provider") or "")
        if not model:
            message = ("当前接口没有可用的图片生成模型。请在设置 → 图片生成里填写模型，"
                       "例如 gpt-image-1、dall-e-3、flux.1 等。")
            self.popup.set_status(message, error=True)
            try:
                self.tray.balloon("无法生成示意图", "请先在设置里填写图片生成模型。")
            except Exception:
                pass
            return
        size = (image_cfg.get("size") or "1024x1024").strip()
        prompt = self._diagram_prompt()
        self.popup.set_status(f"正在生成示意图（{model}）…")
        open_after = bool(image_cfg.get("open_after", True))

        def worker():
            try:
                result = ai.generate_image(api, prompt, model=model, size=size)
                path = card.save_image_bytes(result["data"], result.get("ext") or "")
                self.queue.put(("diagram_done", str(path)))
            except Exception as exc:
                log.warning("生成示意图失败：%s", exc)
                self.queue.put(("diagram_error", str(exc)))

        threading.Thread(target=worker, name="Image", daemon=True).start()

    def _on_diagram_done(self, path: str) -> None:
        self.popup.set_status("示意图已生成，已保存到图片\\划词助手")
        try:
            self.tray.balloon("示意图已生成", "已保存到图片\\划词助手。")
        except Exception:
            pass
        if bool((self.cfg.get("image") or {}).get("open_after", True)):
            self.image_preview.show(path)

    def _on_diagram_error(self, message: str) -> None:
        self.popup.set_status(f"生成示意图失败：{message}", error=True)
        try:
            self.tray.balloon("生成示意图失败", message[:200] or "请稍后重试。")
        except Exception:
            pass

    def open_cards_folder(self) -> None:
        try:
            platform_util.open_path(card.cards_dir())
        except Exception:
            log.exception("打开图片文件夹失败")

    # ------------------------------------------------------------------ #
    # 命令
    # ------------------------------------------------------------------ #
    def _on_tray(self, action: str) -> None:
        if action == "toggle":
            self.toggle_capture()
        elif action == "clipboard":
            self.explain_clipboard()
        elif action == "explain_selection":
            self.explain_selection()
        elif action == "settings":
            self.open_settings()
        elif action == "history":
            self.open_history()
        elif action == "autostart":
            enabled = not cfgmod.is_autostart()
            cfgmod.set_autostart(enabled)
            self.cfg.setdefault("behavior", {})["autostart"] = enabled
            self._save_cfg()
            self.tray.set_tooltip(self._tooltip_text())
        elif action == "quit":
            self.quit()

    def toggle_capture(self) -> None:
        self.capture_enabled = not self.capture_enabled
        self.capture.set_enabled(self.capture_enabled)
        self.tray.set_tooltip(self._tooltip_text())
        if not self.capture_enabled:
            self.tray.balloon("已暂停划词", "可在设置窗口重新启用。")
        else:
            self.tray.balloon("已启用划词", "选中文字后按快捷键即可解释。")

    def explain_clipboard(self) -> None:
        if self.popup.is_visible():
            self.popup.hide()

        def worker():
            try:
                from capture import read_clipboard_text
                text = read_clipboard_text() or ""
            except Exception:
                text = ""
            x, y = theme.cursor_pos()
            self.queue.put(("clip", text.strip(), x, y))

        threading.Thread(target=worker, name="Clipboard", daemon=True).start()

    def explain_selection(self) -> None:
        log.info("触发：解释选中文字")
        if self.popup.is_visible():
            self.popup.hide()

        try:
            hk = hotkeymod.from_config(self.cfg)
            parsed = hotkeymod.parse(hk.get("explain_selection"))
            trigger_vk = int(parsed[1]) if parsed else None
        except Exception:
            trigger_vk = None

        def worker():
            text = self.capture.capture_selection_now(trigger_vk=trigger_vk)
            x, y = theme.cursor_pos()
            self.queue.put(("selection", text.strip(), x, y))

        threading.Thread(target=worker, name="SelectionHotkey", daemon=True).start()

    def open_settings(self) -> None:
        if self.popup.is_visible():
            self.popup.hide()
        self.settings.open()

    def apply_new_config(self, new_cfg: dict) -> None:
        self.cfg = new_cfg
        self.cfg["behavior"] = self.cfg.get("behavior") or {}
        self.cfg["first_run"] = False
        self.popup.cfg = self.cfg
        try:
            self.popup._apply_geometry()
        except Exception:
            pass
        hcfg = self.cfg.get("history") or {}
        try:
            self.history_store.enabled = bool(hcfg.get("enabled", True))
            self.history_store.max_items = max(20, int(hcfg.get("max_items", 200) or 200))
        except Exception:
            pass
        self._save_cfg()
        self._update_tray_tooltip()
        try:
            self.tray.set_hotkeys(hotkeymod.from_config(self.cfg))
        except Exception:
            log.exception("应用快捷键失败")
        log.info("配置已更新：mode=%s model=%s",
                 (self.cfg.get("api") or {}).get("mode"),
                 (self.cfg.get("api") or {}).get("model"))

    def save_ui_size(self, width: int, height: int) -> None:
        width = max(360, min(900, int(width)))
        height = max(280, min(900, int(height)))
        if self._last_size == (width, height):
            return
        ui = self.cfg.setdefault("ui", {})
        if ui.get("width") == width and ui.get("height") == height:
            self._last_size = (width, height)
            return
        ui["width"], ui["height"] = width, height
        self._last_size = (width, height)
        self._save_cfg()

    def _save_cfg(self) -> None:
        try:
            cfgmod.save_config(self.cfg)
        except Exception:
            log.exception("保存配置失败")

    def _model_label(self) -> str:
        try:
            return cfgmod.resolve_api(self.cfg)["model_label"]
        except Exception:
            return "未配置"

    def _tooltip_text(self) -> str:
        if not self.capture_enabled:
            return f"{APP_TITLE} · 划词已暂停"
        return f"{APP_TITLE} · {self._model_label()} · 按快捷键解释"

    def _update_tray_tooltip(self) -> None:
        try:
            self.tray.set_tooltip(self._tooltip_text())
        except Exception:
            pass

    def quit(self) -> None:
        log.info("退出")
        try:
            self.capture.set_enabled(False)
            self.capture.stop()
        except Exception:
            pass
        try:
            self.tray.stop()
        except Exception:
            pass
        try:
            if self.command_server is not None:
                self.command_server.stop()
        except Exception:
            pass
        try:
            self.cancel_event.set()
        except Exception:
            pass
        try:
            self.popup.hide()
        except Exception:
            pass
        try:
            self.root.quit()
            self.root.destroy()
        except Exception:
            pass


# --------------------------------------------------------------------------- #
def setup_logging() -> None:
    cfgmod.ensure_dirs()
    path = cfgmod.LOG_DIR / "app.log"
    fmt = logging.Formatter("%(asctime)s %(levelname)s [%(threadName)s] %(name)s: %(message)s")
    root_logger = logging.getLogger()
    root_logger.setLevel(logging.INFO)
    for handler in list(root_logger.handlers):
        root_logger.removeHandler(handler)
    try:
        fh = logging.handlers.RotatingFileHandler(path, maxBytes=1_000_000,
                                                  backupCount=3, encoding="utf-8")
        fh.setFormatter(fmt)
        root_logger.addHandler(fh)
    except Exception:
        pass
    if sys.stderr is not None:
        sh = logging.StreamHandler(sys.stderr)
        sh.setFormatter(fmt)
        sh.setLevel(logging.INFO)
        root_logger.addHandler(sh)


def main() -> int:
    theme.enable_dpi_awareness()
    if platform_util.IS_LINUX:
        # 已有实例时，把命令转过去后立即退出（GNOME 自定义快捷键也走这里）。
        if ipc.send(ipc.command_from_args(sys.argv)):
            return 0
    mutex = acquire_single_instance()
    if mutex is False:
        show_message(APP_TITLE,
                     "划词助手已经在运行了。\n\n"
                     "可以在设置窗口或快捷键继续使用。")
        return 0
    setup_logging()
    log.info("启动，python=%s", sys.version.replace("\n", " "))
    cfg = cfgmod.load_config()

    try:
        root = tk.Tk()
    except Exception as exc:
        log.exception("创建 Tk 失败")
        show_message(APP_TITLE, f"无法创建窗口：{exc}")
        return 1
    root.withdraw()
    root.title(APP_TITLE)
    try:
        dpi = root.winfo_fpixels("1i")
        root.tk.call("tk", "scaling", max(1.0, dpi / 72.0))
    except Exception:
        pass

    def report_exception(exc, val, tb):
        log.error("Tk 回调异常", exc_info=(exc, val, tb))

    root.report_callback_exception = report_exception

    app = App(root, cfg)
    app.start()

    def on_close():
        app.quit()

    try:
        root.protocol("WM_DELETE_WINDOW", on_close)
    except Exception:
        pass
    try:
        root.mainloop()
    except KeyboardInterrupt:
        app.quit()
    return 0


if __name__ == "__main__":
    sys.exit(main())
