# Always invoke this wrapper, not the computer's global openclaw command.
param([Parameter(ValueFromRemainingArguments = $true)][string[]]$ClawArgs)
$ErrorActionPreference = 'Stop'
$localRoot = $PSScriptRoot
# Program files, state, credentials and workspace all live on this computer's local
# disk (see install.ps1). OpenClaw's file locks fail on exFAT USB drives
# ("Windows error 87"), so state must not live in a project folder on such a drive.
$machineRoot = & (Join-Path $PSScriptRoot 'machine-root.ps1')
$entry = Join-Path $machineRoot 'runtime/node_modules/openclaw/openclaw.mjs'
if (!(Test-Path -LiteralPath $entry)) { throw 'Local OpenClaw is not installed on this computer. Run install.ps1 in this folder first.' }
# Restore the caller environment even if OpenClaw fails.
$overrides = @{
    OPENCLAW_STATE_DIR = (Join-Path $machineRoot 'state')
    OPENCLAW_CONFIG_PATH = (Join-Path $machineRoot 'state/openclaw.json')
    OPENCLAW_HOME = (Join-Path $machineRoot 'home')
    OPENCLAW_GATEWAY_PORT = '19789'
    OPENCLAW_PROFILE = 'zanyra-mini'
    NODE_COMPILE_CACHE = (Join-Path $machineRoot 'cache/node')
    TEMP = (Join-Path $machineRoot 'tmp')
    TMP = (Join-Path $machineRoot 'tmp')
}
$previous = @{}
try {
    foreach ($key in $overrides.Keys) {
        $previous[$key] = [Environment]::GetEnvironmentVariable($key, 'Process')
        [Environment]::SetEnvironmentVariable($key, $overrides[$key], 'Process')
    }
    foreach ($folder in @('state', 'home', 'workspace', 'cache/node', 'tmp')) {
        New-Item -ItemType Directory -Force -Path (Join-Path $machineRoot $folder) | Out-Null
    }
    Push-Location $localRoot
    try { & node $entry --profile zanyra-mini @ClawArgs; $result = $LASTEXITCODE }
    finally { Pop-Location }
} finally {
    foreach ($key in $previous.Keys) { [Environment]::SetEnvironmentVariable($key, $previous[$key], 'Process') }
}
if ($result -ne 0) { throw "Local OpenClaw exited with code $result" }
