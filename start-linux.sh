#!/bin/sh
# 从源码启动划词助手（Linux）。
set -e
HERE=$(cd "$(dirname "$0")" && pwd)
cd "$HERE"
exec python3 main.py "$@"
