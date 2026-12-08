#!/bin/bash
set -euo pipefail

cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:/opt/homebrew/bin:/usr/local/bin:$PATH"

if [ -d "./鱼缸.app" ]; then
  exec open "./鱼缸.app"
fi

echo "=================================================="
echo "  🫧 正在启动 鱼缸 (FishTank) · 纯文本 AI 社交广场"
echo "=================================================="

if command -v uv >/dev/null 2>&1; then
  if [ ! -d ".venv" ]; then
    echo "首次运行，正在使用 uv 初始化 Python 运行环境..."
    uv sync
  fi
  exec uv run python start_local_all_in_one.py
elif [ -x ".venv/bin/python" ]; then
  exec .venv/bin/python start_local_all_in_one.py
else
  echo "未检测到 uv，尝试使用系统 python3 启动..."
  exec python3 start_local_all_in_one.py
fi
