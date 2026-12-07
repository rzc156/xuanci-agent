# -*- coding: utf-8 -*-
"""图片卡片：按平台选择绘制后端（Windows GDI / Linux cairo）。"""
from __future__ import annotations

import sys

if sys.platform.startswith("win"):
    from card_win import (C_BG, CardImage, build_card, cards_dir,  # noqa: F401
                          copy_to_clipboard, save_image_bytes)
else:
    from card_linux import (C_BG, CardImage, build_card, cards_dir,  # noqa: F401
                            copy_to_clipboard, save_image_bytes)
