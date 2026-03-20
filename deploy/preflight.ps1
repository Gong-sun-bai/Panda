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

function Read-EnvValue($Key, $DefaultValue) {
  $Candidates = @($EnvFile, (Join-Path $ScriptDir ".env.example"))
  foreach ($File in $Candidates) {
    if (Test-Path $File) {
      $Pattern = "^{0}=" -f [regex]::Escape($Key)
      $Line = Get-Content $File | Where-Object { $_ -match $Pattern } | Select-Object -Last 1
      if ($Line) {
        return $Line.Substring($Line.IndexOf('=') + 1).Trim('"')
      }
    }
  }
  return $DefaultValue
}

function Check-Port($Port) {
  try {
    $Listeners = Get-NetTCPConnection -State Listen -LocalPort $Port -ErrorAction Stop
    if ($Listeners) {
      Warn "端口 $Port 已被占用，后续 compose up 可能失败"
    }
  } catch {
    # 某些宿主机可能没有 Get-NetTCPConnection 或端口未被占用，这里静默跳过
  }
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

$AppPort = Read-EnvValue "PANDA_APP_PORT" "18000"
$DbHostPort = Read-EnvValue "PANDA_DB_HOST_PORT" "13306"
Info "将检查宿主机端口: app=$AppPort, mysql=$DbHostPort"
Check-Port $AppPort
Check-Port $DbHostPort

if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
  Info "检测到 nvidia-smi，可尝试使用 GPU compose 覆盖文件"
} else {
  Warn "未检测到 nvidia-smi，将默认按 CPU 模式启动"
}

if ($HasError) {
  exit 1
}

Info "自检完成，可进入 deploy/up.ps1"
