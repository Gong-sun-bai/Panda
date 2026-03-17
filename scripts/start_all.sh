#!/bin/bash
# ============================================================
# 一键启动前后端服务
# Ctrl+C 时停止本次脚本接管的全部服务
# ============================================================
set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
BACKEND_PORT="${BACKEND_PORT:-8000}"
FRONTEND_PORT="${FRONTEND_PORT:-5173}"
BACKEND_PID=""
FRONTEND_PID=""

is_port_listening() {
    if command -v lsof &> /dev/null; then
        lsof -tiTCP:"$1" -sTCP:LISTEN >/dev/null 2>&1
    else
        ss -ltn "( sport = :$1 )" 2>/dev/null | grep -q ":$1"
    fi
}

wait_for_http() {
    local url="$1"
    local label="$2"
    local retries="${3:-20}"
    local i

    for ((i = 1; i <= retries; i++)); do
        if curl -sf "$url" >/dev/null 2>&1; then
            return 0
        fi
        sleep 1
    done

    echo "❌ ${label} 启动超时: ${url}"
    return 1
}

wait_for_port_free() {
    local port="$1"
    local label="$2"
    local retries="${3:-20}"
    local i

    for ((i = 1; i <= retries; i++)); do
        if ! is_port_listening "$port"; then
            return 0
        fi
        sleep 1
    done

    echo "❌ ${label} 端口 ${port} 未释放"
    return 1
}

cleanup_started() {
    if [ -n "$FRONTEND_PID" ] && kill -0 "$FRONTEND_PID" 2>/dev/null; then
        kill -TERM -- "-$FRONTEND_PID" 2>/dev/null || kill "$FRONTEND_PID" 2>/dev/null || true
        wait "$FRONTEND_PID" 2>/dev/null || true
    fi
    if [ -n "$BACKEND_PID" ] && kill -0 "$BACKEND_PID" 2>/dev/null; then
        kill -TERM -- "-$BACKEND_PID" 2>/dev/null || kill "$BACKEND_PID" 2>/dev/null || true
        wait "$BACKEND_PID" 2>/dev/null || true
    fi
}

stop_existing_backend_if_needed() {
    if ! is_port_listening "$BACKEND_PORT"; then
        return 0
    fi

    local listener_pids cmds
    listener_pids="$(lsof -tiTCP:${BACKEND_PORT} -sTCP:LISTEN 2>/dev/null || true)"
    cmds="$(printf '%s\n' "$listener_pids" | xargs -r ps -o cmd= -p)"
    if printf '%s\n' "$cmds" | grep -q "uvicorn main:app"; then
        echo "ℹ️  检测到已有 Panda 后端，先停止旧进程再重启"
        pkill -f "uvicorn main:app --host 0.0.0.0 --port ${BACKEND_PORT} --reload" 2>/dev/null || true
        wait_for_port_free "$BACKEND_PORT" "后端服务"
        return 0
    fi

    echo "❌ 端口 ${BACKEND_PORT} 已被其他进程占用，无法接管"
    lsof -iTCP:${BACKEND_PORT} -sTCP:LISTEN -n -P 2>/dev/null | sed -n '2,$p'
    exit 1
}

stop_existing_frontend_if_needed() {
    if ! is_port_listening "$FRONTEND_PORT"; then
        return 0
    fi

    local listener_pids cmds
    listener_pids="$(lsof -tiTCP:${FRONTEND_PORT} -sTCP:LISTEN 2>/dev/null || true)"
    cmds="$(printf '%s\n' "$listener_pids" | xargs -r ps -o cmd= -p)"
    if printf '%s\n' "$cmds" | grep -Eq "vite|frontend/node_modules/.bin/vite"; then
        echo "ℹ️  检测到已有 Panda 前端，先停止旧进程再重启"
        pkill -f "vite --host 0.0.0.0" 2>/dev/null || true
        wait_for_port_free "$FRONTEND_PORT" "前端服务"
        return 0
    fi

    echo "❌ 端口 ${FRONTEND_PORT} 已被其他进程占用，无法接管"
    lsof -iTCP:${FRONTEND_PORT} -sTCP:LISTEN -n -P 2>/dev/null | sed -n '2,$p'
    exit 1
}

handle_interrupt() {
    echo ""
    echo "🛑 收到中断信号，正在停止前后端服务..."
    cleanup_started
    exit 130
}

echo "🐼 ========================================="
echo "🐼  熊猫食物检测系统 - 一键启动"
echo "🐼 ========================================="
echo ""

echo "▶ [1/2] 启动后端..."
stop_existing_backend_if_needed
setsid bash "$SCRIPT_DIR/start_backend.sh" &
BACKEND_PID=$!
if ! wait_for_http "http://127.0.0.1:${BACKEND_PORT}/api/health" "后端服务"; then
    cleanup_started
    exit 1
fi

echo ""
echo "▶ [2/2] 启动前端..."
stop_existing_frontend_if_needed
setsid bash "$SCRIPT_DIR/start_frontend.sh" &
FRONTEND_PID=$!
if ! wait_for_http "http://127.0.0.1:${FRONTEND_PORT}" "前端服务"; then
    cleanup_started
    exit 1
fi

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

trap handle_interrupt INT TERM

wait -n "$BACKEND_PID" "$FRONTEND_PID"
STATUS=$?

echo ""
echo "⚠️  检测到有服务退出，正在停止其余服务..."
cleanup_started
exit "$STATUS"
