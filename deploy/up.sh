#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$SCRIPT_DIR/.env"
EXAMPLE_ENV="$SCRIPT_DIR/.env.example"
BASE_ARGS=(--env-file "$ENV_FILE" -f "$SCRIPT_DIR/compose.yml")

info() {
  printf '[deploy] %s\n' "$*"
}

ensure_env_file() {
  if [[ ! -f "$ENV_FILE" ]]; then
    cp "$EXAMPLE_ENV" "$ENV_FILE"
    info "已生成 deploy/.env，请按需修改后重新执行；当前先继续使用默认值"
  fi
}

choose_mode() {
  local requested="${1:-auto}"
  case "$requested" in
    cpu|gpu)
      printf '%s' "$requested"
      ;;
    auto)
      if command -v nvidia-smi >/dev/null 2>&1; then
        printf 'gpu'
      else
        printf 'cpu'
      fi
      ;;
    *)
      printf 'cpu'
      ;;
  esac
}

compose_args_for_mode() {
  local mode="$1"
  if [[ "$mode" == "gpu" ]]; then
    printf '%s\0' "${BASE_ARGS[@]}" -f "$SCRIPT_DIR/compose.gpu.yml"
  else
    printf '%s\0' "${BASE_ARGS[@]}"
  fi
}

ensure_env_file

ACTION="${1:-up}"
REQUESTED_MODE="${2:-auto}"
SELECTED_MODE="$(choose_mode "$REQUESTED_MODE")"

mapfile -d '' COMPOSE_ARGS < <(compose_args_for_mode "$SELECTED_MODE")

info "执行模式: $SELECTED_MODE"

case "$ACTION" in
  up)
    docker compose "${COMPOSE_ARGS[@]}" pull
    docker compose "${COMPOSE_ARGS[@]}" up -d
    ;;
  pull)
    docker compose "${COMPOSE_ARGS[@]}" pull
    ;;
  down)
    docker compose "${COMPOSE_ARGS[@]}" down
    ;;
  restart)
    docker compose "${COMPOSE_ARGS[@]}" down
    docker compose "${COMPOSE_ARGS[@]}" up -d
    ;;
  logs)
    docker compose "${COMPOSE_ARGS[@]}" logs -f
    ;;
  ps)
    docker compose "${COMPOSE_ARGS[@]}" ps
    ;;
  *)
    echo "用法: $0 [up|pull|down|restart|logs|ps] [auto|cpu|gpu]" >&2
    exit 1
    ;;
esac
