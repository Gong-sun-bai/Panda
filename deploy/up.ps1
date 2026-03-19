$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$EnvFile = Join-Path $ScriptDir ".env"
$ExampleEnv = Join-Path $ScriptDir ".env.example"

function Info($Message) {
  Write-Host "[deploy] $Message"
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
    docker compose @ComposeArgs pull
    docker compose @ComposeArgs up -d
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
    throw "用法: .\\up.ps1 [up|pull|down|restart|logs|ps] [auto|cpu|gpu]"
  }
}
