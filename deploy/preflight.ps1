$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir = Split-Path -Parent $ScriptDir
$EnvFile = Join-Path $ScriptDir ".env"
$HasError = $false

function Info($Message) {
  Write-Host "[preflight] $Message"
}

function Warn($Message) {
  Write-Warning "[preflight] $Message"
}

function Fail($Message) {
  Write-Error "[preflight] $Message"
  $script:HasError = $true
}

Info "开始宿主机自检"

if (Get-Command docker -ErrorAction SilentlyContinue) {
  Info "Docker: 可用"
} else {
  Fail "缺少 docker 命令"
}

try {
  docker compose version | Out-Null
  Info "Docker Compose: 可用"
} catch {
  Fail "docker compose 不可用"
}

if (-not (Test-Path (Join-Path $RootDir "backend/main.py"))) {
  Fail "当前目录不是有效的 Panda 仓库根目录: $RootDir"
} else {
  Info "检测到 Panda 仓库目录: $RootDir"
}

if (Test-Path $EnvFile) {
  Info "检测到 deploy/.env"
} else {
  Warn "未检测到 deploy/.env，正式启动前需要从 deploy/.env.example 复制一份"
}

if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
  Info "检测到 nvidia-smi，可尝试使用 GPU compose 覆盖文件"
} else {
  Warn "未检测到 nvidia-smi，将默认按 CPU 模式启动"
}

if ($HasError) {
  exit 1
}

Info "自检完成，可进入 deploy/up.ps1"
