# Week 11: add the ZANYRA Mini Telegram Assistant plugin to THIS project's OpenClaw.
#
#   .\integrations\openclaw\install-week11-plugin.ps1            # install / repair
#   .\integrations\openclaw\install-week11-plugin.ps1 -DryRun    # only check the change
#
# What it does (and nothing else):
#   1. Creates the bridge secret file if it does not exist yet. The backend and
#      the plugin both read it from this computer; it is never typed or shown.
#   2. Backs up openclaw.json, then adds the plugin's folder to plugins.load.paths
#      and enables it, and gives every Telegram sender a separate conversation
#      (session.dmScope), using OpenClaw's own "config patch" command.
# Safe to run again. Run it again after moving the project folder.
param([switch]$DryRun)
$ErrorActionPreference = 'Stop'

$machineRoot = & (Join-Path $PSScriptRoot 'machine-root.ps1')
$stateDir = Join-Path $machineRoot 'state'
$configFile = Join-Path $stateDir 'openclaw.json'
$wrapper = Join-Path $PSScriptRoot 'openclaw.ps1'
$pluginDir = (Join-Path $PSScriptRoot 'plugins\zanyra-telegram').Replace('\', '/')

if (!(Test-Path -LiteralPath $configFile)) {
    throw 'This project has no OpenClaw configuration yet. Run initialize.ps1 (and configure-telegram.ps1) first.'
}
if (!(Test-Path -LiteralPath (Join-Path $pluginDir 'openclaw.plugin.json'))) {
    throw "The plugin folder is missing: $pluginDir"
}

# 1. The shared bridge secret (64 random hex characters).
$secretFile = Join-Path $stateDir 'zanyra-bridge-secret.txt'
if (Test-Path -LiteralPath $secretFile) {
    Write-Output 'Bridge secret: already exists (kept).'
} elseif ($DryRun) {
    Write-Output 'Bridge secret: would be created.'
} else {
    $bytes = New-Object byte[] 32
    $generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $generator.GetBytes($bytes) } finally { $generator.Dispose() }
    $secret = [BitConverter]::ToString($bytes).Replace('-', '').ToLowerInvariant()
    [IO.File]::WriteAllText($secretFile, $secret, (New-Object Text.UTF8Encoding($false)))
    $secret = $null
    Write-Output "Bridge secret: created in $stateDir (never share or commit it)."
}

# 2. Keep any other plugin paths; drop older copies of this plugin's folder.
$config = [IO.File]::ReadAllText($configFile) | ConvertFrom-Json
$paths = @()
if ($config.PSObject.Properties['plugins'] -and $config.plugins.PSObject.Properties['load'] -and
    $config.plugins.load.PSObject.Properties['paths']) {
    $paths = @($config.plugins.load.paths | Where-Object { $_ -and ($_ -notmatch 'plugins/zanyra-telegram$') })
}
$paths = @($paths) + @($pluginDir)

$patch = @{
    # Each Telegram sender gets their OWN agent conversation. The default
    # ("main") puts every private chat into one shared session, so one
    # student's chat history would be visible to the model in another's.
    session = @{ dmScope = 'per-channel-peer' }
    plugins = @{
        load = @{ paths = $paths }
        entries = @{
            'zanyra-telegram' = @{
                enabled = $true
                config = @{ backendUrl = 'http://127.0.0.1:8041' }
            }
        }
    }
}
$patchFile = Join-Path $machineRoot 'tmp\week11-plugin.patch.json'
New-Item -ItemType Directory -Force -Path (Split-Path $patchFile) | Out-Null
[IO.File]::WriteAllText($patchFile, (ConvertTo-Json -InputObject $patch -Depth 10), (New-Object Text.UTF8Encoding($false)))

if ($DryRun) {
    & $wrapper config patch --file $patchFile --dry-run
    Write-Output 'Dry run only: nothing was changed.'
    return
}

$backup = "$configFile.before-week11"
if (!(Test-Path -LiteralPath $backup)) { Copy-Item -LiteralPath $configFile -Destination $backup }
& $wrapper config patch --file $patchFile
Remove-Item -LiteralPath $patchFile -ErrorAction SilentlyContinue

Write-Output ''
Write-Output "Plugin zanyra-telegram added from $pluginDir"
Write-Output "Previous configuration kept as $backup"
Write-Output 'A running gateway applies this by itself ("Plugin replacement applied: zanyra-telegram" in its log).'
Write-Output 'If the gateway is not running, start it:  .\integrations\openclaw\openclaw.ps1 gateway run --port 19789'
Write-Output 'Check:  .\integrations\openclaw\openclaw.ps1 plugins inspect zanyra-telegram --runtime'
