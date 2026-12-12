# Starts this project's OpenClaw gateway (the Telegram bot @zubeinsight_bot) on port 19789.
#   .\start-gateway.ps1            start (refuses if a gateway is already running)
#   .\start-gateway.ps1 -Restart   stop the running/leftover project gateway first, then start
#
# Startup takes 3-5 minutes on the teaching laptop. Wait for the line
#   [telegram] [default] starting provider (@zubeinsight_bot)
# before messaging the bot. Stop it with Ctrl+C in this window.
# Start the backend first (.\start-backend.ps1): the bot's analysis tools call it.
param([switch]$Restart)
$ErrorActionPreference = 'Stop'
$port = 19789

# Only this project's gateway processes (the zanyra-mini profile), never another OpenClaw.
function Get-ProjectGateway {
    Get-CimInstance Win32_Process -Filter "Name='node.exe'" |
        Where-Object { $_.CommandLine -match 'openclaw' -and $_.CommandLine -match 'zanyra-mini' -and $_.CommandLine -match 'gateway' }
}

$running = @(Get-ProjectGateway)
if ($running.Count -gt 0) {
    if (!$Restart) {
        throw "A project gateway is already running (process id $($running[0].ProcessId)). Use that one, or run .\start-gateway.ps1 -Restart. Two copies fight over the same Telegram bot."
    }
    Write-Output "Stopping the running project gateway ($($running.ProcessId -join ', '))..."
    foreach ($p in $running) { & taskkill.exe /T /F /PID $p.ProcessId 2>$null | Out-Null }
    Start-Sleep -Seconds 3
}
if (Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction SilentlyContinue) {
    throw "Port $port is in use by another program. Close it first."
}
if (!(Get-NetTCPConnection -LocalPort 8041 -State Listen -ErrorAction SilentlyContinue)) {
    Write-Warning 'The backend is not running on port 8041. The bot will chat, but analysis/report tools will fail until you run .\start-backend.ps1.'
}
Write-Output 'Starting the OpenClaw gateway (3-5 minutes on this laptop)...'
& (Join-Path $PSScriptRoot 'integrations\openclaw\openclaw.ps1') gateway run --port $port
