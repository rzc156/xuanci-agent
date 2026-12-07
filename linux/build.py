# -*- coding: utf-8 -*-
"""构建 Linux 免安装版（单文件），并生成 tar.gz。

用法（在仓库根目录或 linux 目录运行均可）：
    python3 linux/build.py

产物：
    release/xuanci-agent-linux/xuanci-agent
    release/XuanCiAgent-Linux-x86_64.tar.gz
"""
from __future__ import annotations

import os
import platform
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
ENTRY = ROOT / "linux" / "run.py"
NAME = "xuanci-agent"
BIN = ROOT / "dist" / NAME
RELEASE = ROOT / "release"
APP_DIR = RELEASE / "xuanci-agent-linux"
ARCHIVE = RELEASE / "XuanCiAgent-Linux-x86_64.tar.gz"

USAGE = """划词助手（Linux 免安装版）

1. 直接运行：
       chmod +x xuanci-agent
       ./xuanci-agent

   或者运行安装脚本，把程序放到 ~/.local/share/xuanci-agent，
   并创建 ~/.local/bin/xuanci-agent 和桌面菜单项：
       ./install.sh

2. 第一次启动会自动读取 OpenCode 配置：
       ~/.config/opencode/opencode.json
   如果读不到，会打开设置窗口，可以手动填写 Base URL、API Key 和模型名。

3. 选中一段文字后按 Ctrl+Alt+E 解释；
   Ctrl+Alt+X 解释剪贴板；
   Ctrl+Alt+S 打开设置。

   Linux 版读取 X11 的 PRIMARY 选区，松开鼠标后不需要再按 Ctrl+C。
   Ubuntu GNOME Wayland 会把快捷键写入「系统设置 -> 键盘 -> 自定义快捷键」。

4. 设置窗口底部可以暂停/启用划词、打开历史记录、退出程序。
   Linux 版没有托盘图标。

5. 导出图片卡片时：
   - Wayland 需要安装 wl-clipboard：sudo apt install wl-clipboard
   - X11 需要安装 xclip：sudo apt install xclip
   没有安装时会提示，但图片仍会正常保存到「图片/划词助手」。

配置和日志：~/.config/xuanci-agent
解释历史：~/.config/xuanci-agent/history.jsonl
日志：~/.config/xuanci-agent/logs/app.log

从源码运行需要 python3 和 python3-tk；打包后的单文件不需要安装 Python。
"""

INSTALL_SH = """#!/bin/sh
# 划词助手 Linux 安装脚本：复制到用户目录，并创建命令与桌面菜单项。
set -e

HERE=$(cd "$(dirname "$0")" && pwd)
DATA_HOME="${XDG_DATA_HOME:-$HOME/.local/share}"
BIN_HOME="${XDG_BIN_HOME:-$HOME/.local/bin}"
DEST="$DATA_HOME/xuanci-agent"
DESKTOP_DIR="$DATA_HOME/applications"

mkdir -p "$DEST" "$BIN_HOME" "$DESKTOP_DIR"
cp "$HERE/xuanci-agent" "$DEST/xuanci-agent"
chmod +x "$DEST/xuanci-agent"
if [ -f "$HERE/app.png" ]; then
    cp "$HERE/app.png" "$DEST/app.png"
fi
ln -sf "$DEST/xuanci-agent" "$BIN_HOME/xuanci-agent"

cat > "$DESKTOP_DIR/xuanci-agent.desktop" <<EOF
[Desktop Entry]
Type=Application
Version=1.0
Name=划词助手
Name[en]=XuanCi Agent
Comment=选中文字后按快捷键解释
Exec="$DEST/xuanci-agent"
Icon="$DEST/app.png"
Terminal=false
Categories=Utility;Education;
StartupNotify=false
EOF
chmod +x "$DESKTOP_DIR/xuanci-agent.desktop"

echo "已安装到：$DEST"
echo "启动命令：$BIN_HOME/xuanci-agent"
case ":$PATH:" in
    *":$BIN_HOME:"*) ;;
    *) echo "提示：$BIN_HOME 不在 PATH 中，可以把下面的行加入 ~/.profile："
       echo "    export PATH=\\"$BIN_HOME:\\$PATH\\"" ;;
esac
echo "也可以从应用菜单里搜索「划词助手」启动。"
"""


def build_binary() -> None:
    try:
        import PyInstaller  # noqa: F401
    except ImportError:
        raise SystemExit("缺少 PyInstaller，请先运行：python3 -m pip install pyinstaller")
    if not sys.platform.startswith("linux"):
        raise SystemExit("linux/build.py 需要在 Linux 上运行（推荐在 Ubuntu 或 WSL Ubuntu 中）。")
    if not (ROOT / "assets" / "app.png").exists():
        raise SystemExit("缺少 assets/app.png")
    cmd = [
        sys.executable, "-m", "PyInstaller",
        "--noconfirm", "--clean",
        "--onefile",
        "--name", NAME,
        "--paths", str(ROOT / "common"),
        "--paths", str(ROOT / "linux"),
        "--add-data", f"{ROOT / 'assets'}{os.pathsep}assets",
        str(ENTRY),
    ]
    print("正在打包 Linux 单文件 ...")
    subprocess.run(cmd, cwd=ROOT, check=True)
    if not BIN.exists():
        raise SystemExit(f"打包失败，没有找到 {BIN}")


def package() -> None:
    if APP_DIR.exists():
        shutil.rmtree(APP_DIR)
    APP_DIR.mkdir(parents=True, exist_ok=True)
    shutil.copy2(BIN, APP_DIR / NAME)
    os.chmod(APP_DIR / NAME, 0o755)
    shutil.copy2(ROOT / "assets" / "app.png", APP_DIR / "app.png")
    shutil.copy2(ROOT / "README.md", APP_DIR / "README.md")
    (APP_DIR / "使用说明.txt").write_text(USAGE, encoding="utf-8")
    install = APP_DIR / "install.sh"
    install.write_text(INSTALL_SH, encoding="utf-8")
    os.chmod(install, 0o755)

    if ARCHIVE.exists():
        ARCHIVE.unlink()
    with tarfile.open(ARCHIVE, "w:gz") as tf:
        tf.add(APP_DIR, arcname=APP_DIR.name)
    print(f"完成：{APP_DIR / NAME}")
    print(f"压缩包：{ARCHIVE}")
    print(f"大小：{ARCHIVE.stat().st_size / 1024 / 1024:.1f} MB")


if __name__ == "__main__":
    build_binary()
    package()
