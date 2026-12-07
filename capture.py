# -*- coding: utf-8 -*-
"""划词捕获：按平台选择实现（Windows 鼠标钩子 / Linux X11 选区轮询）。"""
from __future__ import annotations

import sys

if sys.platform.startswith("win"):
    from capture_win import SelectionCapture, read_clipboard_text  # noqa: F401
else:
    from capture_linux import SelectionCapture, read_clipboard_text  # noqa: F401
