#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
ENV_FILE="$SCRIPT_DIR/.env"
EXAMPLE_ENV="$SCRIPT_DIR/.env.example"
CAMERA_OVERRIDE_FILE="$SCRIPT_DIR/.compose.camera.generated.yml"
BASE_ARGS=(--env-file "$ENV_FILE" -f "$SCRIPT_DIR/compose.yml")

info() {
  printf '[deploy] %s\n' "$*"
}

read_env_value() {
  local key="$1"
  local default_value="$2"
  local value file line

  value="${!key:-}"
  if [[ -n "$value" ]]; then
    printf '%s' "$value"
    return 0
  fi

  for file in "$ENV_FILE" "$EXAMPLE_ENV"; do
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

print_after_up() {
  local app_port exec_hint
  app_port="$(read_env_value PANDA_APP_PORT 18000)"
  exec_hint="docker compose --env-file deploy/.env -f deploy/compose.yml"
  if [[ "$SELECTED_MODE" == "gpu" ]]; then
    exec_hint+=" -f deploy/compose.gpu.yml"
  fi
  exec_hint+=" exec app bash"

  info "系统地址: http://127.0.0.1:${app_port}"
  info "健康检查: http://127.0.0.1:${app_port}/api/health"
  info "默认账号: admin / panda2026"
  info "查看状态: bash deploy/up.sh ps ${REQUESTED_MODE}"
  info "查看日志: bash deploy/up.sh logs ${REQUESTED_MODE}"
  info "进入 app 容器: ${exec_hint}"
  info "容器内不使用 conda，统一使用 python / pip / bash"
}

ensure_env_file() {
  if [[ ! -f "$ENV_FILE" ]]; then
    cp "$EXAMPLE_ENV" "$ENV_FILE"
    info "已生成 deploy/.env，请按需修改后重新执行；当前先继续使用默认值"
  fi
}

prepare_camera_override() {
  local devices=()
  local device

  for device in /dev/video*; do
    [[ -e "$device" ]] || continue
    devices+=("$device")
  done

  if [[ "${#devices[@]}" -eq 0 ]]; then
    rm -f "$CAMERA_OVERRIDE_FILE"
    return 0
  fi

  {
    printf 'services:\n'
    printf '  app:\n'
    printf '    device_cgroup_rules:\n'
    printf "      - 'c 81:* rmw'\n"
    printf '    devices:\n'
    for device in "${devices[@]}"; do
      printf '      - %s:%s\n' "$device" "$device"
    done
  } >"$CAMERA_OVERRIDE_FILE"

  info "检测到宿主机视频设备: ${devices[*]}"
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
    if [[ -f "$CAMERA_OVERRIDE_FILE" ]]; then
      printf '%s\0' "${BASE_ARGS[@]}" -f "$SCRIPT_DIR/compose.gpu.yml" -f "$CAMERA_OVERRIDE_FILE"
    else
      printf '%s\0' "${BASE_ARGS[@]}" -f "$SCRIPT_DIR/compose.gpu.yml"
    fi
  else
    if [[ -f "$CAMERA_OVERRIDE_FILE" ]]; then
      printf '%s\0' "${BASE_ARGS[@]}" -f "$CAMERA_OVERRIDE_FILE"
    else
      printf '%s\0' "${BASE_ARGS[@]}"
    fi
  fi
}

ensure_env_file
prepare_camera_override

ACTION="${1:-up}"
REQUESTED_MODE="${2:-auto}"
SELECTED_MODE="$(choose_mode "$REQUESTED_MODE")"

mapfile -d '' COMPOSE_ARGS < <(compose_args_for_mode "$SELECTED_MODE")

info "执行模式: $SELECTED_MODE"

case "$ACTION" in
  up)
    docker compose "${COMPOSE_ARGS[@]}" up -d
    print_after_up
    ;;
  deploy)
    docker compose "${COMPOSE_ARGS[@]}" pull
    docker compose "${COMPOSE_ARGS[@]}" up -d
    print_after_up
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
    echo "用法: $0 [up|deploy|pull|down|restart|logs|ps] [auto|cpu|gpu]" >&2
    exit 1
    ;;
esac
