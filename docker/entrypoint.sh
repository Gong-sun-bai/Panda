#!/usr/bin/env bash
set -euo pipefail

REPO_DIR="${PANDA_REPO_DIR:-/workspace/Panda}"
BACKEND_DIR="$REPO_DIR/backend"
FRONTEND_DIR="$REPO_DIR/frontend"
DEFAULT_MODEL_PATH_IN_IMAGE="${PANDA_DEFAULT_MODEL_PATH:-/opt/panda-assets/runs/yolo26n_exp/weights/best.pt}"

log() {
  printf '[panda-entrypoint] %s\n' "$*"
}

fail() {
  printf '[panda-entrypoint] ERROR: %s\n' "$*" >&2
  exit 1
}

require_repo() {
  [[ -f "$BACKEND_DIR/main.py" ]] || fail "未检测到挂载后的仓库代码，请确认宿主机已把 Panda 仓库挂载到 $REPO_DIR"
  [[ -f "$REPO_DIR/scripts/init_db.py" ]] || fail "缺少 scripts/init_db.py，当前挂载目录不是有效的 Panda 仓库"
}

wait_for_mysql() {
  local host="${DB_HOST:-mysql}"
  local port="${DB_PORT:-3306}"
  local user="${DB_USER:-panda}"
  local password="${DB_PASSWORD:-panda123}"
  local retries="${PANDA_DB_WAIT_RETRIES:-60}"
  local sleep_seconds="${PANDA_DB_WAIT_SECONDS:-2}"
  local i

  for ((i = 1; i <= retries; i++)); do
    if MYSQL_PWD="$password" mysqladmin \
      --protocol=tcp \
      -h "$host" \
      -P "$port" \
      -u "$user" \
      ping --silent >/dev/null 2>&1; then
      log "MySQL 已就绪: ${user}@${host}:${port}"
      return 0
    fi
    sleep "$sleep_seconds"
  done

  fail "等待 MySQL 超时: ${user}@${host}:${port}"
}

build_frontend_if_needed() {
  local should_build="${PANDA_BUILD_FRONTEND_ON_START:-1}"
  local force_build="${PANDA_FORCE_FRONTEND_BUILD:-0}"
  local npm_registry="${PANDA_NPM_REGISTRY:-https://registry.npmmirror.com}"

  [[ "$should_build" == "1" ]] || {
    log "已跳过前端构建"
    return 0
  }

  [[ -f "$FRONTEND_DIR/package.json" ]] || {
    log "未找到 frontend/package.json，跳过前端构建"
    return 0
  }

  if [[ "$force_build" != "1" && -f "$FRONTEND_DIR/dist/index.html" ]]; then
    log "检测到已存在的 frontend/dist，跳过前端构建"
    return 0
  fi

  log "开始构建前端静态资源"
  pushd "$FRONTEND_DIR" >/dev/null

  if [[ -f package-lock.json ]]; then
    npm ci --registry="$npm_registry"
  else
    npm install --registry="$npm_registry"
  fi

  npm run build
  popd >/dev/null
  log "前端静态资源构建完成"
}

bootstrap_database() {
  pushd "$REPO_DIR" >/dev/null
  python scripts/init_db.py
  popd >/dev/null
}

start_backend() {
  local port="${BACKEND_PORT:-8000}"

  pushd "$BACKEND_DIR" >/dev/null
  exec uvicorn main:app --host 0.0.0.0 --port "$port"
}

print_runtime_summary() {
  log "应用版本: ${APP_VERSION:-0.3.0}"
  log "运行模式: ${PANDA_RUNTIME_MODE:-cpu}"
  log "仓库目录: $REPO_DIR"
  log "镜像内 video 目录: ${PANDA_ASSET_VIDEO_DIR:-/opt/panda-assets/video}"
  log "镜像内 runs 目录: ${PANDA_ASSET_RUNS_DIR:-/opt/panda-assets/runs}"
  log "默认模型路径(预期): $DEFAULT_MODEL_PATH_IN_IMAGE"
  log "数据库地址: ${DB_USER:-panda}@${DB_HOST:-mysql}:${DB_PORT:-3306}/${DB_NAME:-panda_detection}"
  log "YOLO_DEVICE: ${YOLO_DEVICE:-auto}"

  if command -v nvidia-smi >/dev/null 2>&1; then
    log "检测到 nvidia-smi，可进一步尝试 GPU 运行"
  else
    log "未检测到 nvidia-smi，运行时将依赖应用内的 CPU 回落逻辑"
  fi
}

export DB_HOST="${DB_HOST:-mysql}"
export DB_PORT="${DB_PORT:-3306}"
export DB_USER="${DB_USER:-panda}"
export DB_PASSWORD="${DB_PASSWORD:-panda123}"
export DB_NAME="${DB_NAME:-panda_detection}"
export PANDA_ASSET_VIDEO_DIR="${PANDA_ASSET_VIDEO_DIR:-/opt/panda-assets/video}"
export PANDA_ASSET_RUNS_DIR="${PANDA_ASSET_RUNS_DIR:-/opt/panda-assets/runs}"
export PANDA_DEFAULT_MODEL_PATH="${PANDA_DEFAULT_MODEL_PATH:-$DEFAULT_MODEL_PATH_IN_IMAGE}"

require_repo
print_runtime_summary
wait_for_mysql
build_frontend_if_needed
bootstrap_database
start_backend
