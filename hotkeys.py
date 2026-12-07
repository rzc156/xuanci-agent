# -*- coding: utf-8 -*-
"""全局快捷键的解析、格式化与默认值。"""
from __future__ import annotations

import sys

MOD_ALT = 0x0001
MOD_CONTROL = 0x0002
MOD_SHIFT = 0x0004
MOD_WIN = 0x0008
MOD_NOREPEAT = 0x4000

DEFAULTS = {
    "explain_selection": "Ctrl+Alt+E",
    "explain_clipboard": "Ctrl+Alt+X",
    "open_settings": "Ctrl+Alt+S",
}

MOD_NAMES = {
    "CTRL": MOD_CONTROL,
    "CONTROL": MOD_CONTROL,
    "ALT": MOD_ALT,
    "SHIFT": MOD_SHIFT,
    "WIN": MOD_WIN,
    "WINDOWS": MOD_WIN,
    "META": MOD_WIN,
    "SUPER": MOD_WIN,
}

_NAMED_KEYS = {
    "SPACE": 0x20,
    "TAB": 0x09,
    "ENTER": 0x0D,
    "RETURN": 0x0D,
    "ESC": 0x1B,
    "ESCAPE": 0x1B,
    "BACKSPACE": 0x08,
    "DELETE": 0x2E,
    "DEL": 0x2E,
    "INSERT": 0x2D,
    "INS": 0x2D,
    "HOME": 0x24,
    "END": 0x23,
    "PAGEUP": 0x21,
    "PRIOR": 0x21,
    "PAGEDOWN": 0x22,
    "NEXT": 0x22,
    "UP": 0x26,
    "DOWN": 0x28,
    "LEFT": 0x25,
    "RIGHT": 0x27,
    "MINUS": 0xBD,
    "EQUAL": 0xBB,
    "PLUS": 0xBB,
    "COMMA": 0xBC,
    "PERIOD": 0xBE,
    "SLASH": 0xBF,
    "BACKSLASH": 0xDC,
    "SEMICOLON": 0xBA,
    "QUOTE": 0xDE,
    "LBRACKET": 0xDB,
    "RBRACKET": 0xDD,
    "BACKTICK": 0xC0,
}

_CODE_NAMES = {code: name for name, code in _NAMED_KEYS.items()
               if name not in ("RETURN", "ESCAPE", "DEL", "INS", "PRIOR", "NEXT")}
_CODE_NAMES[0x0D] = "Enter"
_CODE_NAMES[0x1B] = "Esc"
_CODE_NAMES[0x2E] = "Delete"
_CODE_NAMES[0x2D] = "Insert"
_CODE_NAMES[0x21] = "PageUp"
_CODE_NAMES[0x22] = "PageDown"
_CODE_NAMES[0x20] = "Space"
_CODE_NAMES[0x09] = "Tab"
_CODE_NAMES[0x08] = "Backspace"
_CODE_NAMES[0x24] = "Home"
_CODE_NAMES[0x23] = "End"
_CODE_NAMES[0x26] = "Up"
_CODE_NAMES[0x28] = "Down"
_CODE_NAMES[0x25] = "Left"
_CODE_NAMES[0x27] = "Right"
_CODE_NAMES[0xBD] = "Minus"
_CODE_NAMES[0xBB] = "Equal"
_CODE_NAMES[0xBC] = "Comma"
_CODE_NAMES[0xBE] = "Period"
_CODE_NAMES[0xBF] = "Slash"
_CODE_NAMES[0xDC] = "Backslash"
_CODE_NAMES[0xBA] = "Semicolon"
_CODE_NAMES[0xDE] = "Quote"
_CODE_NAMES[0xDB] = "Lbracket"
_CODE_NAMES[0xDD] = "Rbracket"
_CODE_NAMES[0xC0] = "Backtick"


def _key_code(token: str) -> int | None:
    token = token.strip().upper()
    if not token:
        return None
    if token in _NAMED_KEYS:
        return _NAMED_KEYS[token]
    if len(token) == 1:
        ch = token
        if "A" <= ch <= "Z" or "0" <= ch <= "9":
            return ord(ch)
    if token.startswith("F") and token[1:].isdigit():
        n = int(token[1:])
        if 1 <= n <= 24:
            return 0x70 + n - 1
    return None


def _key_name(code: int) -> str:
    if 0x70 <= code <= 0x87:
        return f"F{code - 0x6F}"
    if 0x41 <= code <= 0x5A or 0x30 <= code <= 0x39:
        return chr(code)
    return _CODE_NAMES.get(code, f"0x{code:02X}")


def parse(text: str | None) -> tuple[int, int] | None:
    """把 'Ctrl+Alt+E' 解析为 (modifiers, virtual-key)，非法时返回 None。"""
    if not isinstance(text, str) or not text.strip():
        return None
    parts = [p.strip() for p in text.replace(" ", "").split("+")]
    parts = [p for p in parts if p]
    if not parts:
        return None
    mods = 0
    code = None
    for part in parts:
        upper = part.upper()
        if upper in MOD_NAMES:
            if code is not None:
                return None
            mods |= MOD_NAMES[upper]
        else:
            if code is not None:
                return None
            code = _key_code(part)
            if code is None:
                return None
    if code is None:
        return None
    # 普通按键必须带修饰键；F1-F24 允许单独使用。
    if mods == 0 and not (0x70 <= code <= 0x87):
        return None
    return mods, code


def normalize(text: str | None) -> str | None:
    """返回规范写法（Ctrl+Alt+E）；非法时返回 None。"""
    parsed = parse(text)
    if not parsed:
        return None
    mods, code = parsed
    names = []
    if mods & MOD_CONTROL:
        names.append("Ctrl")
    if mods & MOD_ALT:
        names.append("Alt")
    if mods & MOD_SHIFT:
        names.append("Shift")
    if mods & MOD_WIN:
        names.append("Super" if sys.platform.startswith("linux") else "Win")
    names.append(_key_name(code))
    return "+".join(names)


def from_config(cfg: dict) -> dict:
    """读取配置中的快捷键，缺失或非法时回到默认值。"""
    stored = (cfg or {}).get("hotkey") or {}
    out = {}
    for action, default in DEFAULTS.items():
        value = normalize(stored.get(action))
        out[action] = value or default
    return out
