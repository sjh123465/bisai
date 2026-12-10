#requires -Version 5.1
<#
  CodeMentor one-click launcher (Windows PowerShell 5.1+)

  - Reuses an already healthy backend on port 8080
  - Otherwise starts uvicorn in the background, waits for /health, then opens the browser
  - Logs: logs\server.log and logs\server.err.log
#>
$ErrorActionPreference = 'Stop'

$root = Split-Path -Parent $MyInvocation.MyCommand.Path
$backend = Join-Path $root 'backend'
$logs = Join-Path $root 'logs'
$baseUrl = 'http://127.0.0.1:8080'
$appUrl = "$baseUrl/static/index.html"
$healthUrl = "$baseUrl/health"
$port = 8080

function Test-Healthy {
  try {
    $resp = Invoke-WebRequest -UseBasicParsing -TimeoutSec 2 -Uri $healthUrl
    return $resp.StatusCode -eq 200
  } catch {
    return $false
  }
}

if (Test-Healthy) {
  Write-Host '[OK] Backend is already running. Opening browser...' -ForegroundColor Green
  Start-Process $appUrl
  exit 0
}

$listener = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue |
  Select-Object -First 1
if ($listener) {
  Write-Host "[ERR] Port $port is used by PID $($listener.OwningProcess), but /health is not responding." -ForegroundColor Red
  Write-Host '      Stop that process or free the port, then run this script again.'
  exit 1
}

$venvPython = Join-Path $backend '.venv\Scripts\python.exe'
if (Test-Path $venvPython) {
  $python = $venvPython
} else {
  $python = (Get-Command python -ErrorAction SilentlyContinue).Source
}
if (-not $python) {
  Write-Host '[ERR] Python not found. Install Python 3.11+ and add it to PATH.' -ForegroundColor Red
  exit 1
}

& $python -c "import fastapi, uvicorn, chromadb" 2>$null
if ($LASTEXITCODE -ne 0) {
  Write-Host '[ERR] Backend dependencies are missing. Run:' -ForegroundColor Red
  Write-Host "      $python -m pip install -r backend\requirements.txt"
  exit 1
}

New-Item -ItemType Directory -Force -Path $logs | Out-Null
$outLog = Join-Path $logs 'server.log'
$errLog = Join-Path $logs 'server.err.log'

Write-Host '[..] Starting backend (the first run loads the embedding model, ~10s)...'
$proc = Start-Process -FilePath $python `
  -ArgumentList @('-m', 'uvicorn', 'app.main:app', '--host', '127.0.0.1', '--port', "$port") `
  -WorkingDirectory $backend -WindowStyle Hidden `
  -RedirectStandardOutput $outLog -RedirectStandardError $errLog -PassThru

$ready = $false
for ($i = 0; $i -lt 120; $i++) {
  Start-Sleep -Milliseconds 500
  if (Test-Healthy) { $ready = $true; break }
  if ($proc.HasExited) { break }
}

if (-not $ready) {
  Write-Host '[ERR] Backend failed to become healthy. Check logs:' -ForegroundColor Red
  Write-Host "      $outLog"
  Write-Host "      $errLog"
  if (Test-Path $errLog) { Get-Content $errLog -Tail 15 }
  if (-not $proc.HasExited) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
  exit 1
}

Set-Content -Path (Join-Path $logs 'server.pid') -Value $proc.Id -Encoding ASCII
Write-Host "[OK] Backend started (PID $($proc.Id))." -ForegroundColor Green
Write-Host "     Logs: $outLog"
Write-Host "     Stop: Stop-Process -Id $($proc.Id)"
Start-Process $appUrl
exit 0
