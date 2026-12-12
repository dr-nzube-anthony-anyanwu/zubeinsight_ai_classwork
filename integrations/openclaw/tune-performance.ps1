# Makes the OpenClaw gateway start faster and answer Telegram sooner on this
# (busy, 2-core) teaching laptop. Run it ONCE, then restart the gateway:
#   .\integrations\openclaw\tune-performance.ps1            # apply
#   .\integrations\openclaw\tune-performance.ps1 -DryRun    # only check the change
#
# What it changes (found in the gateway log on 29 Nov 2026), using OpenClaw's
# own "config patch" command, after backing up openclaw.json:
#   1. Telegram over IPv4 only. This computer cannot reach Telegram over IPv6
#      (every IPv6 attempt timed out), so every poll first waited for a timeout
#      ("UND_ERR_CONNECT_TIMEOUT ... trying alternative Telegram API IP").
#   2. Thinking "low" instead of "high": the model answered so slowly that a
#      simple "hi" hit "worker task timed out" after 139 seconds.
#   3. No background AI turns: the 30-minute heartbeat and memory "dreaming"
#      started extra model runs that competed with real messages.
#   4. Twelve bundled plugins the class never uses are switched off (browser,
#      canvas, computer use, other AI providers...). The gateway loaded 17
#      plugins; it needs telegram, openrouter, zanyra-telegram (+ memory-core,
#      device-pair, which stay on).
# Undo: copy openclaw.json.before-tuning back over openclaw.json (same folder).
param([switch]$DryRun)
$ErrorActionPreference = 'Stop'
$machineRoot = & (Join-Path $PSScriptRoot 'machine-root.ps1')
$configFile = Join-Path $machineRoot 'state\openclaw.json'
$wrapper = Join-Path $PSScriptRoot 'openclaw.ps1'
if (!(Test-Path -LiteralPath $configFile)) { throw "No OpenClaw config at $configFile. Set up OpenClaw first (install.ps1, initialize.ps1)." }

$unused = @('browser', 'canvas', 'cua-computer', 'ollama', 'xai', 'anthropic', 'openai',
            'github', 'linux-node', 'geolocation', 'file-transfer', 'talk-voice')
$entries = @{ 'memory-core' = @{ config = @{ dreaming = @{ enabled = $false } } } }
foreach ($id in $unused) { $entries[$id] = @{ enabled = $false } }

$patch = @{
    channels = @{ telegram = @{ network = @{ autoSelectFamily = $false; dnsResultOrder = 'ipv4first' } } }
    agents = @{ defaults = @{ thinkingDefault = 'low'; heartbeat = @{ every = '0m' } } }
    plugins = @{ entries = $entries }
    # 5 Dec 2026: memory search used the "openai" provider without an OpenAI key,
    # so every turn tried (and failed) to search memory first.
    memory = @{ search = @{ enabled = $false } }
}
$patchFile = Join-Path $machineRoot 'tmp\tune-performance.patch.json'
New-Item -ItemType Directory -Force -Path (Split-Path $patchFile) | Out-Null
[IO.File]::WriteAllText($patchFile, (ConvertTo-Json -InputObject $patch -Depth 10), (New-Object Text.UTF8Encoding($false)))

Write-Output 'Checking the change (OpenClaw is slow to start; this can take a minute or two)...'
if ($DryRun) {
    & $wrapper config patch --file $patchFile --dry-run
    Remove-Item -LiteralPath $patchFile -ErrorAction SilentlyContinue
    exit 0
}
$backup = "$configFile.before-tuning"
if (!(Test-Path -LiteralPath $backup)) { Copy-Item -LiteralPath $configFile -Destination $backup }
& $wrapper config patch --file $patchFile
Remove-Item -LiteralPath $patchFile -ErrorAction SilentlyContinue
Write-Output ''
Write-Output "Done. Backup of the old settings: $backup"
Write-Output 'Now stop the gateway window (Ctrl+C) and start it again:'
Write-Output '  .\integrations\openclaw\openclaw.ps1 gateway run --port 19789'
