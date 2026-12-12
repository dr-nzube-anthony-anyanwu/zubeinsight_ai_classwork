$ErrorActionPreference = 'Stop'
# State lives on the computer's local disk; see openclaw.ps1 for why.
$machineRoot = & (Join-Path $PSScriptRoot 'machine-root.ps1')
$stateDir = Join-Path $machineRoot 'state'
$configFile = Join-Path $stateDir 'openclaw.json'
# Forward slashes, as OpenClaw expects. Computed from this script's location, so it
# follows the project if the folder is moved (e.g. from a USB stick to another drive).
$skillsDir = (Join-Path $PSScriptRoot 'skills').Replace('\', '/')
if (Test-Path -LiteralPath $configFile) {
    # Keep everything else, but repoint the project skills folder if the project moved.
    $existing = [IO.File]::ReadAllText($configFile) | ConvertFrom-Json
    $load = if ($existing.PSObject.Properties['skills'] -and $existing.skills.PSObject.Properties['load']) { $existing.skills.load } else { $null }
    if ($load -and $load.PSObject.Properties['extraDirs'] -and @($load.extraDirs) -notcontains $skillsDir) {
        Copy-Item -LiteralPath $configFile -Destination "$configFile.bak" -Force
        $load.extraDirs = @($skillsDir)
        [IO.File]::WriteAllText($configFile, ($existing | ConvertTo-Json -Depth 50), (New-Object Text.UTF8Encoding($false)))
        Write-Output "Project skills folder updated to $skillsDir (previous config saved as openclaw.json.bak)."
    }
    Write-Output 'Existing project configuration preserved.'
    return
}
New-Item -ItemType Directory -Force -Path $stateDir | Out-Null
$randomBytes = New-Object byte[] 32
$generator = [System.Security.Cryptography.RandomNumberGenerator]::Create()
try { $generator.GetBytes($randomBytes) } finally { $generator.Dispose() }
$gatewayToken = [BitConverter]::ToString($randomBytes).Replace('-', '').ToLowerInvariant()
$config = @{
    gateway = @{
        mode = 'local'
        port = 19789
        bind = 'loopback'
        auth = @{ mode = 'token'; token = $gatewayToken }
    }
    agents = @{ defaults = @{ workspace = (Join-Path $machineRoot 'workspace') } }
    # Project skills (e.g. the backend bridge) load only into this instance.
    skills = @{ load = @{ extraDirs = @($skillsDir) } }
    logging = @{ file = (Join-Path $stateDir 'logs/openclaw.log') }
}
$json = $config | ConvertTo-Json -Depth 8
[System.IO.File]::WriteAllText($configFile, $json, (New-Object System.Text.UTF8Encoding($false)))
Write-Output 'Created isolated project configuration on port 19789. No Telegram account or model credentials were imported.'
