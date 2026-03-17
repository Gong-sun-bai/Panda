#!/usr/bin/env bash
set -euo pipefail

# 目的：
# 1. 安装 MySQL Server
# 2. 启动并设置开机自启
# 3. 创建 Panda 项目所需数据库和本地账号

DB_NAME="${DB_NAME:-panda_detection}"
DB_USER="${DB_USER:-panda}"
DB_PASSWORD="${DB_PASSWORD:-panda123}"

echo "==> 安装 MySQL Server"
sudo apt-get update
sudo DEBIAN_FRONTEND=noninteractive apt-get install -y mysql-server

echo "==> 启动并启用 MySQL 服务"
sudo systemctl enable --now mysql

echo "==> 创建数据库和项目账号"
sudo mysql <<SQL
CREATE DATABASE IF NOT EXISTS \`${DB_NAME}\`
  CHARACTER SET utf8mb4
  COLLATE utf8mb4_unicode_ci;

CREATE USER IF NOT EXISTS '${DB_USER}'@'localhost'
  IDENTIFIED WITH mysql_native_password BY '${DB_PASSWORD}';
CREATE USER IF NOT EXISTS '${DB_USER}'@'127.0.0.1'
  IDENTIFIED WITH mysql_native_password BY '${DB_PASSWORD}';

GRANT ALL PRIVILEGES ON \`${DB_NAME}\`.* TO '${DB_USER}'@'localhost';
GRANT ALL PRIVILEGES ON \`${DB_NAME}\`.* TO '${DB_USER}'@'127.0.0.1';
FLUSH PRIVILEGES;
SQL

echo "==> 校验 MySQL 服务状态"
sudo systemctl --no-pager --full status mysql | sed -n '1,12p'

echo
echo "已完成："
echo "  数据库名: ${DB_NAME}"
echo "  用户名:   ${DB_USER}"
echo "  密码:     ${DB_PASSWORD}"
echo
echo "下一步：回到 Codex 会话，告诉我“sudo 脚本已执行完成”。"
