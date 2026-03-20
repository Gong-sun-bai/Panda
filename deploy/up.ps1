$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$EnvFile = Join-Path $ScriptDir ".env"
$ExampleEnv = Join-Path $ScriptDir ".env.example"

function Info($Message) {
  Write-Host "[deploy] $Message"
}

function Read-EnvValue($Key, $DefaultValue) {
  if (Test-Path Env:$Key) {
    return (Get-Item "Env:$Key").Value
  }

  foreach ($File in @($EnvFile, $ExampleEnv)) {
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

function Print-AfterUp($RequestedMode, $SelectedMode) {
  $AppPort = Read-EnvValue "PANDA_APP_PORT" "18000"
  $ExecHint = "docker compose --env-file deploy/.env -f deploy/compose.yml"
  if ($SelectedMode -eq "gpu") {
    $ExecHint += " -f deploy/compose.gpu.yml"
  }
  $ExecHint += " exec app bash"

  Info "系统地址: http://127.0.0.1:$AppPort"
  Info "健康检查: http://127.0.0.1:$AppPort/api/health"
  Info "默认账号: admin / panda2026"
  Info "查看状态: .\deploy\up.ps1 ps $RequestedMode"
  Info "查看日志: .\deploy\up.ps1 logs $RequestedMode"
  Info "进入 app 容器: $ExecHint"
  Info "容器内不使用 conda，统一使用 python / pip / bash"
}

function Ensure-EnvFile {
  if (-not (Test-Path $EnvFile)) {
    Copy-Item $ExampleEnv $EnvFile
    Info "已生成 deploy/.env，请按需修改后重新执行；当前先继续使用默认值"
  }
}

function Select-Mode($RequestedMode) {
  if ($RequestedMode -eq "cpu" -or $RequestedMode -eq "gpu") {
    return $RequestedMode
  }

  if (Get-Command nvidia-smi -ErrorAction SilentlyContinue) {
    return "gpu"
  }

  return "cpu"
}

Ensure-EnvFile

$Action = if ($args.Length -ge 1) { $args[0] } else { "up" }
$RequestedMode = if ($args.Length -ge 2) { $args[1] } else { "auto" }
$SelectedMode = Select-Mode $RequestedMode

$ComposeArgs = @("--env-file", $EnvFile, "-f", (Join-Path $ScriptDir "compose.yml"))
if ($SelectedMode -eq "gpu") {
  $ComposeArgs += @("-f", (Join-Path $ScriptDir "compose.gpu.yml"))
}

Info "执行模式: $SelectedMode"

switch ($Action) {
  "up" {
    docker compose @ComposeArgs up -d
    Print-AfterUp $RequestedMode $SelectedMode
  }
  "deploy" {
    docker compose @ComposeArgs pull
    docker compose @ComposeArgs up -d
    Print-AfterUp $RequestedMode $SelectedMode
  }
  "pull" {
    docker compose @ComposeArgs pull
  }
  "down" {
    docker compose @ComposeArgs down
  }
  "restart" {
    docker compose @ComposeArgs down
    docker compose @ComposeArgs up -d
  }
  "logs" {
    docker compose @ComposeArgs logs -f
  }
  "ps" {
    docker compose @ComposeArgs ps
  }
  default {
    throw "用法: .\\up.ps1 [up|deploy|pull|down|restart|logs|ps] [auto|cpu|gpu]"
  }
}
