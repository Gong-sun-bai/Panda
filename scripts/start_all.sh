#!/bin/bash
# ============================================================
# 一键启动前后端服务
# ============================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"

echo "🐼 ========================================="
echo "🐼  熊猫食物检测系统 - 一键启动"
echo "🐼 ========================================="
echo ""

# 启动后端（后台运行）
echo "▶ [1/2] 启动后端..."
bash "$SCRIPT_DIR/start_backend.sh" &
BACKEND_PID=$!
sleep 8

# 启动前端（后台运行）
echo ""
echo "▶ [2/2] 启动前端..."
bash "$SCRIPT_DIR/start_frontend.sh" &
FRONTEND_PID=$!
sleep 3

echo ""
echo "🐼 ========================================="
echo "🐼  系统已启动！"
echo "🐼 ========================================="
echo ""
echo "  前端地址: http://localhost:5173"
echo "  后端地址: http://localhost:8000"
echo "  API 文档: http://localhost:8000/docs"
echo ""
echo "  登录信息:"
echo "    用户名: admin"
echo "    密码:   panda2026"
echo ""
echo "  按 Ctrl+C 停止所有服务"
echo ""

# 等待任一进程退出
wait $BACKEND_PID $FRONTEND_PID
