#!/bin/bash
# ============================================================
# 启动前端 Vue 开发服务
# ============================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
FRONTEND_DIR="$PROJECT_DIR/frontend"

echo "🐼 启动前端服务..."
echo "  前端目录: $FRONTEND_DIR"

cd "$FRONTEND_DIR"

# 检查 node_modules
if [ ! -d "node_modules" ]; then
    echo "📦 安装前端依赖..."
    conda run -n yolo npm install
fi

echo "🚀 启动 Vite 开发服务器 (端口 5173)..."
conda run -n yolo npm run dev -- --host 0.0.0.0
