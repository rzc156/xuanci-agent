# -*- coding: utf-8 -*-
"""构建 Windows 免安装版，并生成可以直接发给别人的 zip。

用法（在仓库根目录或 windows 目录运行均可）：
    python windows/build.py

产物：
    release/划词助手/划词助手.exe
    release/划词助手-Windows.zip
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENTRY = ROOT / "windows" / "run.py"
NAME = "XuanCiAgent"
EXE = ROOT / "dist" / f"{NAME}.exe"
RELEASE = ROOT / "release"
APP_DIR = RELEASE / "划词助手"
ZIP_FILE = RELEASE / "划词助手-Windows.zip"

USAGE = """划词助手（Windows 免安装版）

1. 双击“划词助手.exe”启动，不需要安装 Python。
2. 第一次启动会自动读取 OpenCode 配置；如果读不到，会打开设置窗口，
   可以手动填写 Base URL、API Key 和模型名。
3. 启动后程序常驻系统托盘（右下角）。
   选中文字后按 Ctrl+Alt+E 解释；
   Ctrl+Alt+X 解释剪贴板；
   Ctrl+Alt+S 打开设置。
4. 快捷键、模型、提示词、开机自启都可以在设置里修改。
5. 弹窗右上角“⋯”菜单可以：
   - 生成图片卡片（保存到“图片\\划词助手”，并复制到剪贴板）；
   - 用 AI 生成示意图（需要接口支持图片生成，不支持时会提示）；
   - 打开历史记录。
6. 弹窗底部输入框可以连续追问，按回车发送。
   点标题栏“固定”后，点击窗口外部不会关闭，适合边看边追问；点“✕”或 Esc 可关闭。
   回答区的文字可以用鼠标拖动选中，按 Ctrl+C 或右键复制，不会触发新的划词解释。
   右键选中的文字还可以“用选中文字追问”或“解释选中文字（新对话）”。
7. 托盘图标右键 →“历史记录…”可以查看过去的解释，双击记录或点“继续追问”可继续追问。
   历史搜索会匹配选中原文、回答、模型和所有追问内容，列表中会显示最近的追问摘要。
8. 彻底退出：托盘图标右键 → 退出。

配置和日志位置：%APPDATA%\\XuanCiAgent
解释历史：%APPDATA%\\XuanCiAgent\\history.jsonl
导出图片：用户“图片”文件夹下的“划词助手”
遇到问题先看 logs\\app.log。

提示：如果 Windows 提示“已保护你的电脑”，点“更多信息 → 仍要运行”。
程序没有购买代码签名证书，这是正常提示。
"""


def build_exe() -> None:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        raise SystemExit("缺少 PyInstaller，请先运行：python -m pip install pyinstaller")
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--onefile", "--windowed",
        "--name", NAME,
        "--paths", str(ROOT / "common"),
        "--paths", str(ROOT / "windows"),
        "--icon", str(ROOT / "assets" / "app.ico"),
        "--add-data", f"{ROOT / 'assets'}{os.pathsep}assets",
        str(ENTRY),
    ]
    print("正在打包 exe ...")
    subprocess.run(cmd, cwd=ROOT, check=True)
    if not EXE.exists():
        raise SystemExit(f"打包失败，没有找到 {EXE}")


def package() -> None:
    if APP_DIR.exists():
        shutil.rmtree(APP_DIR)
    APP_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(EXE, APP_DIR / "划词助手.exe")
    shutil.copy2(ROOT / "README.md", APP_DIR / "README.md")
    (APP_DIR / "使用说明.txt").write_text(USAGE, encoding="utf-8-sig")

    if ZIP_FILE.exists():
        ZIP_FILE.unlink()
    with zipfile.ZipFile(ZIP_FILE, "w", zipfile.ZIP_DEFLATED) as zf:
        for path in sorted(APP_DIR.rglob("*")):
            if path.is_file():
                zf.write(path, path.relative_to(RELEASE).as_posix())

    print(f"完成：{APP_DIR / '划词助手.exe'}")
    print(f"压缩包：{ZIP_FILE}")
    print(f"大小：{ZIP_FILE.stat().st_size / 1024 / 1024:.1f} MB")


if __name__ == "__main__":
    build_exe()
    package()
