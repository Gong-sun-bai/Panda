#!/usr/bin/env bash
set -euo pipefail

# 目的：
# 1. 为 Docker daemon 配置 HTTP/HTTPS 代理
# 2. 重启 Docker 服务，使 daemon 能通过代理拉取镜像

DOCKER_PROXY_DIR="/etc/systemd/system/docker.service.d"
DOCKER_PROXY_FILE="${DOCKER_PROXY_DIR}/http-proxy.conf"

HTTP_PROXY_VALUE="${HTTP_PROXY:-${http_proxy:-}}"
HTTPS_PROXY_VALUE="${HTTPS_PROXY:-${https_proxy:-${HTTP_PROXY_VALUE}}}"
NO_PROXY_VALUE="${NO_PROXY:-${no_proxy:-localhost,127.0.0.1,::1}}"

log() {
  printf '[configure_docker_proxy] %s\n' "$*"
}

fail() {
  printf '[configure_docker_proxy] ERROR: %s\n' "$*" >&2
  exit 1
}

require_proxy_env() {
  [[ -n "$HTTP_PROXY_VALUE" || -n "$HTTPS_PROXY_VALUE" ]] || {
    fail "当前 shell 未检测到 HTTP_PROXY/HTTPS_PROXY，请先在同一终端确认代理环境变量存在"
  }
}

main() {
  require_proxy_env

  log "为 Docker daemon 写入 systemd 代理配置"
  sudo mkdir -p "$DOCKER_PROXY_DIR"
  sudo tee "$DOCKER_PROXY_FILE" > /dev/null <<EOF
[Service]
Environment="HTTP_PROXY=${HTTP_PROXY_VALUE}"
Environment="HTTPS_PROXY=${HTTPS_PROXY_VALUE}"
Environment="NO_PROXY=${NO_PROXY_VALUE}"
EOF

  log "重载 systemd 并重启 Docker"
  sudo systemctl daemon-reload
  sudo systemctl restart docker

  log "当前 Docker daemon 环境："
  systemctl show docker --property=Environment --no-pager || true

  cat <<'EOF'

下一步请在同一终端重新验证：

  docker run --rm hello-world
  docker run --rm --gpus all nvidia/cuda:12.8.1-base-ubuntu22.04 nvidia-smi

如果当前终端仍提示 docker.sock 权限问题，先执行：

  newgrp docker

EOF
}

main "$@"
