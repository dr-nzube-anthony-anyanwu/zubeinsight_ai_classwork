# Starts the ZANYRA Mini backend on http://127.0.0.1:8041 from wherever this project
# folder lives (external SSD, C:, another computer). No virtual-environment activation needed.
#   .\start-backend.ps1            normal start (reloads when code changes)
#   .\start-backend.ps1 -NoReload  start without auto-reload
param([int]$Port = 8041, [switch]$NoReload)
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    throw "No Python environment at $python. Create it first (see README.md, 'First-time setup')."
}
$listening = Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue
if ($listening) {
    throw "Port $Port is already in use (process id $($listening[0].OwningProcess)). A backend is probably already running in another terminal; use that one, or stop it first."
}
$uvicornArgs = @('-m', 'uvicorn', 'app.main:app', '--app-dir', (Join-Path $PSScriptRoot 'backend'), '--host', '127.0.0.1', '--port', $Port)
if (!$NoReload) { $uvicornArgs += '--reload' }
Write-Output "Starting backend from $PSScriptRoot"
Write-Output "API docs: http://127.0.0.1:$Port/docs   Health: http://127.0.0.1:$Port/health   Stop: Ctrl+C"
Push-Location $PSScriptRoot
try { & $python @uvicornArgs } finally { Pop-Location }
