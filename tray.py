# -*- coding: utf-8 -*-
"""托盘与全局快捷键：按平台选择实现（Windows 托盘 / Linux 快捷键）。"""
from __future__ import annotations

import sys

if sys.platform.startswith("win"):
    from tray_win import TrayIcon  # noqa: F401
else:
    from tray_linux import TrayIcon  # noqa: F401
