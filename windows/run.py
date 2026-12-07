# -*- coding: utf-8 -*-
"""Windows 入口：加入共享代码与 Windows 实现目录后启动。

源码运行时用 `python windows/run.py`；
PyInstaller 打包时也以本文件为入口。
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
COMMON = HERE.parent / "common"
for path in (COMMON, HERE):
    if str(path) not in sys.path:
        sys.path.insert(0, str(path))

from main import main  # noqa: E402

if __name__ == "__main__":
    sys.exit(main())
