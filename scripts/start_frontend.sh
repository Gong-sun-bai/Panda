#!/bin/bash
# ============================================================
# 启动前端 Vue 开发服务
# ============================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
FRONTEND_DIR="$PROJECT_DIR/frontend"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"

echo "🐼 启动前端服务..."
echo "  前端目录: $FRONTEND_DIR"

cd "$FRONTEND_DIR"

is_port_listening() {
    if command -v lsof &> /dev/null; then
        lsof -tiTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1
    else
        ss -ltn "( sport = :$1 )" 2>/dev/null | grep -q ":$1"
    fi
}

if is_port_listening "$FRONTEND_PORT"; then
    if curl -sf "http://127.0.0.1:${FRONTEND_PORT}" >/dev/null 2>&1; then
        echo "ℹ️  前端已在运行，直接复用现有服务 (端口 ${FRONTEND_PORT})"
        exit 0
    fi
    echo "❌ 端口 ${FRONTEND_PORT} 已被其他进程占用，无法启动前端"
    exit 1
fi

# 检查 node_modules
if [ ! -d "node_modules" ]; then
    echo "📦 安装前端依赖..."
    CONDA_NO_PLUGINS=true conda run -n yolo npm install
fi

echo "🚀 启动 Vite 开发服务器 (端口 ${FRONTEND_PORT})..."
CONDA_NO_PLUGINS=true conda run -n yolo npm run dev -- --host 0.0.0.0 --port "$FRONTEND_PORT"
