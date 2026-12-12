# Starts the ZANYRA Mini dashboard (Next.js) on http://localhost:3041 from wherever
# this project folder lives. Start the backend first (.\start-backend.ps1) in another window.
param([switch]$Install)
$ErrorActionPreference = 'Stop'
$frontend = Join-Path $PSScriptRoot 'frontend'
if (!(Get-Command node -ErrorAction SilentlyContinue)) {
    throw 'Node.js is not installed. Install Node.js 24 LTS from https://nodejs.org, then open a new PowerShell window.'
}
$listening = Get-NetTCPConnection -LocalPort 3041 -State Listen -ErrorAction SilentlyContinue
if ($listening) {
    throw "Port 3041 is already in use (process id $($listening[0].OwningProcess)). The dashboard is probably already running in another window."
}
Push-Location $frontend
try {
    if ($Install -or !(Test-Path -LiteralPath (Join-Path $frontend 'node_modules\next'))) {
        Write-Output 'Installing the dashboard packages (first time only, a few minutes)...'
        & npm.cmd install --no-audit --no-fund
        if ($LASTEXITCODE -ne 0) { throw 'npm install failed. Check the internet connection and try again.' }
    }
    Write-Output 'Open http://localhost:3041 (use localhost, not 127.0.0.1). Stop: Ctrl+C'
    & npm.cmd run dev
} finally { Pop-Location }
