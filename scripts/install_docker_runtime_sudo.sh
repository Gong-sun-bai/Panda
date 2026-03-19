#!/usr/bin/env bash
set -euo pipefail

# 目的：
# 1. 安装 Docker Engine / buildx / docker compose plugin
# 2. 安装 NVIDIA Container Toolkit，并配置 Docker 使用 NVIDIA runtime
# 3. 将当前用户加入 docker 组，便于后续无 sudo 运行 docker 命令

TARGET_USER="${SUDO_USER:-${USER:-}}"
CUDA_TEST_IMAGE="${CUDA_TEST_IMAGE:-nvidia/cuda:12.8.1-base-ubuntu22.04}"
APT_PROXY_FILE="/etc/apt/apt.conf.d/90panda-runtime-proxy"
APT_PROXY_ENABLED=0
DOCKER_PROXY_DIR="/etc/systemd/system/docker.service.d"
DOCKER_PROXY_FILE="${DOCKER_PROXY_DIR}/http-proxy.conf"

log() {
  printf '[install_docker_runtime] %s\n' "$*"
}

fail() {
  printf '[install_docker_runtime] ERROR: %s\n' "$*" >&2
  exit 1
}

download() {
  curl --retry 5 --retry-delay 2 --retry-all-errors -fsSL "$@"
}

configure_apt_proxy_if_needed() {
  local http_proxy_value="${HTTP_PROXY:-${http_proxy:-}}"
  local https_proxy_value="${HTTPS_PROXY:-${https_proxy:-}}"

  if [[ -z "$http_proxy_value" && -z "$https_proxy_value" ]]; then
    return 0
  fi

  log "检测到代理环境变量，临时为 apt 配置代理"
  sudo tee "$APT_PROXY_FILE" > /dev/null <<EOF
Acquire::http::Proxy "${http_proxy_value}";
Acquire::https::Proxy "${https_proxy_value:-$http_proxy_value}";
EOF
  APT_PROXY_ENABLED=1
}

cleanup_apt_proxy_if_needed() {
  if [[ "$APT_PROXY_ENABLED" == "1" ]]; then
    log "清理临时 apt 代理配置"
    sudo rm -f "$APT_PROXY_FILE"
  fi
}

configure_docker_proxy_if_needed() {
  local http_proxy_value="${HTTP_PROXY:-${http_proxy:-}}"
  local https_proxy_value="${HTTPS_PROXY:-${https_proxy:-${http_proxy_value}}}"
  local no_proxy_value="${NO_PROXY:-${no_proxy:-localhost,127.0.0.1,::1}}"

  if [[ -z "$http_proxy_value" && -z "$https_proxy_value" ]]; then
    return 0
  fi

  log "检测到代理环境变量，为 Docker daemon 写入 systemd 代理配置"
  sudo mkdir -p "$DOCKER_PROXY_DIR"
  sudo tee "$DOCKER_PROXY_FILE" > /dev/null <<EOF
[Service]
Environment="HTTP_PROXY=${http_proxy_value}"
Environment="HTTPS_PROXY=${https_proxy_value}"
Environment="NO_PROXY=${no_proxy_value}"
EOF

  sudo systemctl daemon-reload
  sudo systemctl restart docker
}

require_ubuntu() {
  [[ -f /etc/os-release ]] || fail "未找到 /etc/os-release，无法识别系统版本"
  # shellcheck disable=SC1091
  . /etc/os-release
  [[ "${ID:-}" == "ubuntu" ]] || fail "当前脚本仅支持 Ubuntu，检测到: ${ID:-unknown}"
  UBUNTU_CODENAME_VALUE="${UBUNTU_CODENAME:-${VERSION_CODENAME:-}}"
  [[ -n "$UBUNTU_CODENAME_VALUE" ]] || fail "无法识别 Ubuntu codename"
  export UBUNTU_CODENAME_VALUE
}

remove_conflicting_packages() {
  log "移除可能冲突的旧版 Docker 软件包"
  sudo apt-get remove -y \
    docker.io \
    docker-compose \
    docker-compose-v2 \
    docker-doc \
    podman-docker \
    containerd \
    runc || true
}

install_docker_repo() {
  log "安装 Docker 官方 apt 仓库"
  sudo apt-get update
  sudo apt-get install -y ca-certificates curl gnupg2

  sudo install -m 0755 -d /etc/apt/keyrings
  download https://download.docker.com/linux/ubuntu/gpg | sudo tee /etc/apt/keyrings/docker.asc > /dev/null
  sudo chmod a+r /etc/apt/keyrings/docker.asc

  sudo tee /etc/apt/sources.list.d/docker.sources > /dev/null <<EOF
Types: deb
URIs: https://download.docker.com/linux/ubuntu
Suites: ${UBUNTU_CODENAME_VALUE}
Components: stable
Signed-By: /etc/apt/keyrings/docker.asc
EOF
}

install_docker_packages() {
  log "安装 Docker Engine / buildx / compose plugin"
  sudo apt-get update
  sudo apt-get install -y \
    docker-ce \
    docker-ce-cli \
    containerd.io \
    docker-buildx-plugin \
    docker-compose-plugin

  sudo systemctl enable --now docker
}

configure_docker_group() {
  if [[ -n "$TARGET_USER" && "$TARGET_USER" != "root" ]]; then
    log "将用户 ${TARGET_USER} 加入 docker 组"
    sudo usermod -aG docker "$TARGET_USER"
  else
    log "未识别到普通用户，跳过 usermod"
  fi
}

install_nvidia_container_toolkit() {
  log "安装 NVIDIA Container Toolkit"
  sudo mkdir -p /usr/share/keyrings
  download https://nvidia.github.io/libnvidia-container/gpgkey | \
    sudo gpg --dearmor --yes -o /usr/share/keyrings/nvidia-container-toolkit-keyring.gpg

  download https://nvidia.github.io/libnvidia-container/stable/deb/nvidia-container-toolkit.list | \
    sed 's#deb https://#deb [signed-by=/usr/share/keyrings/nvidia-container-toolkit-keyring.gpg] https://#g' | \
    sudo tee /etc/apt/sources.list.d/nvidia-container-toolkit.list > /dev/null

  sudo apt-get update
  sudo apt-get install -y nvidia-container-toolkit

  log "配置 Docker 使用 NVIDIA runtime"
  sudo nvidia-ctk runtime configure --runtime=docker
  sudo systemctl restart docker
}

print_verify_commands() {
  cat <<EOF

安装步骤已执行完成。

请在新终端执行以下命令验证：

  docker --version
  docker compose version
  docker run --rm hello-world
  docker run --rm --gpus all ${CUDA_TEST_IMAGE} nvidia-smi

如果当前终端想立即使用 docker，无需重新登录也可以先执行：

  newgrp docker

EOF
}

main() {
  trap cleanup_apt_proxy_if_needed EXIT
  require_ubuntu
  configure_apt_proxy_if_needed
  remove_conflicting_packages
  install_docker_repo
  install_docker_packages
  configure_docker_group
  install_nvidia_container_toolkit
  configure_docker_proxy_if_needed
  print_verify_commands
}

main "$@"
