#!/usr/bin/env bash
# MerchFlow 本地单服务一键启动脚本（自动托管构建后的 Web 控制台）
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")/.." && pwd)"

if [ ! -d "$ROOT_DIR/frontend/dist" ]; then
  echo "[MerchFlow] 未检测到前端构建产物，正在执行 npm run build..."
  (cd "$ROOT_DIR/frontend" && npm install --no-audit --no-fund && npm run build)
fi

if [ ! -x "$ROOT_DIR/backend/.venv/bin/uvicorn" ]; then
  echo "[MerchFlow] 未检测到 Python 虚拟环境，正在通过 uv 初始化..."
  (cd "$ROOT_DIR/backend" && uv venv .venv && uv pip install --python .venv/bin/python -e ".[dev]")
fi

echo "[MerchFlow] 正在启动服务：http://127.0.0.1:8000"
cd "$ROOT_DIR/backend"
exec .venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000
