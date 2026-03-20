#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ROOT_DIR="$(dirname "$SCRIPT_DIR")"
ENV_FILE="$SCRIPT_DIR/.env"
HAS_ERROR=0

info() {
  printf '[preflight] %s\n' "$*"
}

warn() {
  printf '[preflight] WARN: %s\n' "$*" >&2
}

fail() {
  printf '[preflight] ERROR: %s\n' "$*" >&2
  HAS_ERROR=1
}

check_cmd() {
  local cmd="$1"
  local label="$2"
  if command -v "$cmd" >/dev/null 2>&1; then
    info "$label: $(command -v "$cmd")"
  else
    fail "缺少命令: $cmd"
  fi
}

check_port() {
  local port="$1"
  if command -v lsof >/dev/null 2>&1 && lsof -iTCP:"$port" -sTCP:LISTEN -n -P >/dev/null 2>&1; then
    warn "端口 $port 已被占用，后续 compose up 可能失败"
  elif command -v ss >/dev/null 2>&1 && ss -ltnH | awk '{print $4}' | grep -Eq "[:.]$port$"; then
    warn "端口 $port 已被占用，后续 compose up 可能失败"
  fi
}

read_env_value() {
  local key="$1"
  local default_value="$2"
  local file line value

  for file in "$ENV_FILE" "$SCRIPT_DIR/.env.example"; do
    if [[ -f "$file" ]]; then
      line="$(grep -E "^${key}=" "$file" | tail -n 1 || true)"
      if [[ -n "$line" ]]; then
        value="${line#*=}"
        value="${value%\"}"
        value="${value#\"}"
        printf '%s' "$value"
        return 0
      fi
    fi
  done

  printf '%s' "$default_value"
}

info "开始宿主机自检"

check_cmd docker "Docker"
if docker compose version >/dev/null 2>&1; then
  info "Docker Compose: 可用"
else
  fail "docker compose 不可用"
fi

if [[ ! -f "$ROOT_DIR/backend/main.py" ]]; then
  fail "当前目录不是有效的 Panda 仓库根目录: $ROOT_DIR"
else
  info "检测到 Panda 仓库目录: $ROOT_DIR"
fi

if [[ ! -f "$ENV_FILE" ]]; then
  warn "未检测到 deploy/.env，正式启动前需要从 deploy/.env.example 复制一份"
else
  info "检测到 deploy/.env"
fi

ARCH="$(uname -m)"
if [[ "$ARCH" != "x86_64" && "$ARCH" != "amd64" ]]; then
  warn "当前架构为 $ARCH，本方案默认按 amd64 设计"
else
  info "宿主机架构: $ARCH"
fi

APP_PORT="$(read_env_value PANDA_APP_PORT 18000)"
DB_HOST_PORT="$(read_env_value PANDA_DB_HOST_PORT 13306)"
info "将检查宿主机端口: app=$APP_PORT, mysql=$DB_HOST_PORT"
check_port "$APP_PORT"
check_port "$DB_HOST_PORT"

if command -v nvidia-smi >/dev/null 2>&1; then
  info "检测到 nvidia-smi，可尝试使用 GPU compose 覆盖文件"
else
  warn "未检测到 nvidia-smi，将默认按 CPU 模式启动"
fi

if [[ "$HAS_ERROR" -ne 0 ]]; then
  exit 1
fi

info "自检完成，可进入 deploy/up.sh"
