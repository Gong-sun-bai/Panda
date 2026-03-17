#!/bin/bash
# ============================================================
# 启动后端 FastAPI 服务
# ============================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
BACKEND_DIR="$PROJECT_DIR/backend"
BACKEND_PORT="${BACKEND_PORT:-8000}"

echo "🐼 启动后端服务..."
echo "  项目目录: $PROJECT_DIR"
echo "  后端目录: $BACKEND_DIR"

# 检查 conda 环境
if ! command -v conda &> /dev/null; then
    echo "❌ 未找到 conda，请先安装 Anaconda/Miniconda"
    exit 1
fi

export DB_HOST="${DB_HOST:-127.0.0.1}"
export DB_PORT="${DB_PORT:-3306}"
export DB_USER="${DB_USER:-panda}"
export DB_PASSWORD="${DB_PASSWORD:-panda123}"
export DB_NAME="${DB_NAME:-panda_detection}"

echo "  数据库配置: ${DB_USER}@${DB_HOST}:${DB_PORT}/${DB_NAME}"

if ! command -v mysqladmin &> /dev/null; then
    echo "❌ 未找到 mysqladmin，请先安装并初始化 MySQL"
    exit 1
fi

echo "⏳ 检查 MySQL 连通性..."
if ! MYSQL_PWD="$DB_PASSWORD" mysqladmin \
    --protocol=tcp \
    -h "$DB_HOST" \
    -P "$DB_PORT" \
    -u "$DB_USER" \
    ping --silent; then
    echo "❌ MySQL 未就绪，请先确认 mysql 服务已启动且数据库账号可用"
    exit 1
fi

echo "✅ MySQL 已就绪"

is_port_listening() {
    if command -v lsof &> /dev/null; then
        lsof -tiTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1
    else
        ss -ltn "( sport = :$1 )" 2>/dev/null | grep -q ":$1"
    fi
}

if is_port_listening "$BACKEND_PORT"; then
    if curl -sf "http://127.0.0.1:${BACKEND_PORT}/api/health" >/dev/null 2>&1; then
        echo "ℹ️  后端已在运行，直接复用现有服务 (端口 ${BACKEND_PORT})"
        exit 0
    fi
    echo "❌ 端口 ${BACKEND_PORT} 已被其他进程占用，无法启动后端"
    exit 1
fi

cd "$BACKEND_DIR"
echo "🚀 启动 FastAPI (端口 ${BACKEND_PORT})..."
CONDA_NO_PLUGINS=true conda run -n yolo uvicorn main:app --host 0.0.0.0 --port "$BACKEND_PORT" --reload
