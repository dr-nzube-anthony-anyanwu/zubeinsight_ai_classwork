# Week 12: starts the ZANYRA Mini SCHEDULER (the alarm clock) from wherever
# this project folder lives. Leave this window open: if it is closed, or the
# computer sleeps, nothing runs at 9 AM (see the missed-run rule in the guide).
#   .\start-scheduler.ps1          check every 30 seconds until Ctrl+C
#   .\start-scheduler.ps1 -Once    check once, then exit (for testing)
param([switch]$Once)
$ErrorActionPreference = 'Stop'
$python = Join-Path $PSScriptRoot '.venv\Scripts\python.exe'
if (!(Test-Path -LiteralPath $python)) {
    throw "No Python environment at $python. Create it first (see README.md, 'First-time setup')."
}
$schedulerArgs = @('-m', 'app.scheduler')
if ($Once) { $schedulerArgs += '--once' }
Write-Output "Starting the scheduler from $PSScriptRoot"
Write-Output "Stop: Ctrl+C (once = finish the current step, twice = stop at once)"
# PYTHONPATH lets Python find the backend's 'app' package without changing folder.
$env:PYTHONPATH = Join-Path $PSScriptRoot 'backend'
& $python @schedulerArgs
exit $LASTEXITCODE
