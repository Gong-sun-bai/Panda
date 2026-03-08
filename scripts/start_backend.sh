#!/bin/bash
# ============================================================
# 启动后端 FastAPI 服务
# ============================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
BACKEND_DIR="$PROJECT_DIR/backend"

echo "🐼 启动后端服务..."
echo "  项目目录: $PROJECT_DIR"
echo "  后端目录: $BACKEND_DIR"

# 检查 conda 环境
if ! command -v conda &> /dev/null; then
    echo "❌ 未找到 conda，请先安装 Anaconda/Miniconda"
    exit 1
fi

# 检查 MySQL
if ! docker ps | grep -q panda-mysql; then
    echo "⚠️  MySQL 容器未运行，尝试启动..."
    if docker ps -a | grep -q panda-mysql; then
        docker start panda-mysql
    else
        echo "📦 创建 MySQL 容器..."
        docker run -d --name panda-mysql \
            -e MYSQL_ROOT_PASSWORD=panda123 \
            -e MYSQL_DATABASE=panda_detection \
            -p 3306:3306 \
            mysql:8.0
    fi
    echo "⏳ 等待 MySQL 就绪..."
    sleep 10
fi

echo "✅ MySQL 已就绪"

cd "$BACKEND_DIR"
echo "🚀 启动 FastAPI (端口 8000)..."
conda run -n yolo uvicorn main:app --host 0.0.0.0 --port 8000 --reload
